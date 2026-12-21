# Copyright (C) 2022 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Convert Granta MI material exports into manager materials."""

import logging
import warnings

from ansys.grantami.integrationcore_openapi.integration.models import SequencedData
from ansys.grantami.integrationcore_openapi.material_models.models import (
    ExportMaterial,
    ModelExportResponse,
)
from ansys.grantami.integrationcore_openapi.material_models.models import (
    MaterialModel as GrantaMaterialModel,
)

from ansys.materials.manager.integrations._common import ModelInfo
from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi._granta_model_map import (
    MATERIAL_MODEL_MAP,
    MODEL_ID_INFO_MAP,
    MODEL_ID_MAP,
)
from ansys.materials.manager.integrations.granta_mi._granta_reader import (
    _is_set,
    get_dimensionality,
    map_json_to_model_attributes,
)
from ansys.materials.manager.integrations.granta_mi._grantami_deserializer import (
    deserialize_export_payload,
    deserialize_session_data,
)
from ansys.materials.manager.models._common.material_model import MaterialModel
from ansys.materials.manager.models.material import Material

_logger = logging.getLogger(__name__)

"""
Granta MI model IDs used to represent metadata.

These have no MaterialModel counterpart and are intentionally skipped without a warning.
"""
_METADATA_ONLY_MODEL_IDS: frozenset[str] = frozenset(
    {
        "classification",
        "description",
        "rendering",
    }
)


def _pick_by_dimensionality(
    model_class: type,
    entries: list[tuple[str, GrantaMaterialModel, "ModelInfo | None"]],
) -> tuple[str, GrantaMaterialModel, "ModelInfo | None"] | None:
    """
    Select the highest-dimensionality entry from a group of candidates for the same model class.

    When only one entry is present it is returned directly.  When multiple entries exist, the one
    with the most independent (free-parameter) columns wins.  If two entries tie on dimensionality
    a warning is logged and ``None`` is returned (no model is populated to avoid ambiguity).

    Parameters
    ----------
    model_class : type
        The :class:`~.MaterialModel` subclass shared by all entries (used for log messages).
    entries : list[tuple[str, GrantaMaterialModel, ModelInfo | None]]
        Each item is ``(model_id, model_data, model_info)`` for a candidate section.

    Returns
    -------
    tuple[str, GrantaMaterialModel, ModelInfo | None] | None
        The selected entry, or ``None`` when there is a tie or no entries.
    """
    if not entries:
        return None
    if len(entries) == 1:
        return entries[0]

    scored = [(get_dimensionality(data), model_id, data, info) for model_id, data, info in entries]
    max_dim = max(s[0] for s in scored)
    winners = [s for s in scored if s[0] == max_dim]

    if len(winners) > 1:
        tied_ids = [s[1] for s in winners]
        _logger.warning(
            "Multiple model sections for %s have equal dimensionality (%d): %s. "
            "Skipping all to avoid ambiguity.",
            model_class.__name__,
            max_dim,
            tied_ids,
        )
        return None

    winning_dim, winning_id, winning_data, winning_info = winners[0]
    losers = [s[1] for s in scored if s[0] < winning_dim]
    _logger.debug(
        "Selected modelId='%s' (dimensionality=%d) over %s for %s.",
        winning_id,
        winning_dim,
        losers,
        model_class.__name__,
    )
    return winning_id, winning_data, winning_info


class GrantaMaterialReader:
    """
    Convert a Granta MI material export response into a collection of Material objects.

    Accepts a :class:`ModelExportResponse`, or a :class:`SequencedData` envelope from the
    Integration Service (which is deserialized automatically).

    Parameters
    ----------
    raw_data : ModelExportResponse | SequencedData
        Typed export payload, or a sequenced session-data wrapper from the REST API.
    """

    def __init__(self, raw_data: ModelExportResponse | SequencedData | dict) -> None:
        """Initialize the reader with typed export data."""
        if isinstance(raw_data, dict):
            if "value" in raw_data and isinstance(raw_data.get("value"), str):
                raw_data = deserialize_session_data(
                    SequencedData(id=int(raw_data.get("id", 0)), value=raw_data["value"])
                )
            else:
                raw_data = deserialize_export_payload(raw_data)
        elif isinstance(raw_data, SequencedData):
            raw_data = deserialize_session_data(raw_data)
        self._export_response = raw_data

    def convert_materials(self) -> dict[str, Material]:
        """
        Convert the export response into :class:`~.Material` objects.

        Iterates over each material record in the response and delegates to
        :meth:`visit_material`.

        Returns
        -------
        dict[str, Material]
            Mapping of Granta material GUID to the populated
            :class:`~ansys.materials.manager.models.material.Material` object.

        Raises
        ------
        GrantaMIError
            If the export contains duplicate material GUIDs or malformed records.
        """
        materials: dict[str, Material] = {}
        material_index = 1

        _logger.debug("Beginning material conversion from REST response.")
        issues = self._export_response.issues
        if _is_set(issues) and issues is not None:
            for field in issues.swagger_types:
                details = getattr(issues, field)
                if _is_set(details) and details:
                    _logger.warning("Granta MI export issue %s: %s", field, details)
        for material_data in self._iter_materials(self._export_response):
            material = self.visit_material(material_data, material_index)
            if material.guid in materials:
                raise GrantaMIError(f"Duplicate Granta MI material GUID: {material.guid}")
            materials[material.guid] = material
            material_index += 1

        _logger.info("Converted %d material(s) from REST response.", len(materials))
        return materials

    def visit_material(self, material_data: ExportMaterial, material_index: int) -> Material:
        """
        Create an individual :class:`~ansys.materials.manager.models.material.Material`.

        Parameters
        ----------
        material_data : ExportMaterial
            A single exported material record.
        material_index : int
            1-based position of this material in the response, used as its initial material ID.

        Returns
        -------
        Material
            A populated ``Material`` object.

        Raises
        ------
        GrantaMIError
            If the material name or GUID is missing.
        """
        if not _is_set(material_data.material_name):
            raise GrantaMIError(
                "Material record is missing required field 'materialName'. "
                "The server response may be malformed."
            )
        if not _is_set(material_data.material_id):
            raise GrantaMIError(
                "Material record is missing required field 'materialId'. "
                "The server response may be malformed."
            )
        name = material_data.material_name
        material_id = material_data.material_id
        _logger.debug("Processing material #%d: '%s' (id=%s).", material_index, name, material_id)

        candidates: dict[type, list[tuple[str, GrantaMaterialModel, ModelInfo | None]]] = {}
        for model_class, model_id, model_section, model_info in self._iter_model_sections(
            material_data
        ):
            candidates.setdefault(model_class, []).append((model_id, model_section, model_info))

        models: list[MaterialModel] = []
        for model_class, entries in candidates.items():
            remaining = entries.copy()
            while remaining:
                selected = _pick_by_dimensionality(model_class, remaining)
                if selected is None:
                    break
                model_id, section_data, model_info = selected
                model, has_values = self._convert_material_model(
                    model_class, section_data, model_info
                )
                if has_values or len(remaining) == 1:
                    if model is not None:
                        models.append(model)
                    break
                _logger.warning(
                    "Model section '%s' for %s has no usable values; trying a lower-dimensional "
                    "section.",
                    model_id,
                    model_class.__name__,
                )
                remaining.remove(selected)

        _logger.debug("Material '%s': populated %d model(s).", name, len(models))
        return Material(name=name, material_id=material_index, guid=material_id, models=models)

    @staticmethod
    def visit_material_model(
        model_class: type,
        model_data: GrantaMaterialModel | dict,
        model_info: ModelInfo | None = None,
    ) -> MaterialModel | None:
        """
        Instantiate and populate a single :class:`~.MaterialModel`.

        Looks up *model_class* in :data:`~.MATERIAL_MODEL_MAP` unless a *model_info* override
        is supplied directly (used when the caller has already resolved the per-ID mapping).
        If no mapping is found, a warning is emitted and ``None`` is returned.

        Parameters
        ----------
        model_class : type
            The :class:`~.MaterialModel` subclass to instantiate.
        model_data : GrantaMaterialModel
            The model section from the Granta MI export response.
        model_info : ModelInfo | None
            Optional pre-resolved :class:`~.ModelInfo`.  When ``None``, the mapping is
            looked up from :data:`~.MATERIAL_MODEL_MAP`.

        Returns
        -------
        MaterialModel | None
            A populated model instance, or ``None`` if *model_class* has no registered mapping.
        """
        model, _ = GrantaMaterialReader._convert_material_model(model_class, model_data, model_info)
        return model

    @staticmethod
    def _convert_material_model(
        model_class: type,
        model_data: GrantaMaterialModel | dict,
        model_info: ModelInfo | None,
    ) -> tuple[MaterialModel | None, bool]:
        if model_info is None:
            model_info = MATERIAL_MODEL_MAP.get(model_class)
        if model_info is None:
            warnings.warn(
                f"No REST mapping registered for material model "
                f"'{model_class.__name__}'. Skipping. "
                f"Add an entry to MATERIAL_MODEL_MAP in "
                f"ansys.materials.manager.integrations.granta_mi._granta_model_map.",
                stacklevel=2,
            )
            return None, False

        attribute_map = map_json_to_model_attributes(model_data, model_info)
        _logger.debug(
            "Populating %s with attributes: %s.", model_class.__name__, list(attribute_map.keys())
        )
        instance = model_class()
        for attr, value in attribute_map.items():
            setattr(instance, attr, value)
        has_values = any(
            value is not None and not (isinstance(value, (list, tuple)) and not value)
            for value in attribute_map.values()
        )
        return instance, has_values

    @staticmethod
    def _iter_materials(export_response: ModelExportResponse):
        """
        Yield individual :class:`ExportMaterial` records from the export response.

        Parameters
        ----------
        export_response : ModelExportResponse
            Typed export payload from the Material Model Service schema.

        Yields
        ------
        ExportMaterial
            One material record per iteration.
        """
        materials = export_response.materials
        if not _is_set(materials):
            return
        _logger.debug("Found %d material record(s) in response.", len(materials))
        yield from materials

    @staticmethod
    def _iter_model_sections(material_data: ExportMaterial):
        """
        Yield ``(model_class, model_id, model_data, model_info)`` tuples for a material record.

        Dispatches on the ``modelId`` field of each model using
        :data:`~ansys.materials.manager.integrations.granta_mi._granta_model_map.MODEL_ID_MAP`.
        The :class:`~ansys.materials.manager.integrations._common.ModelInfo` is resolved by
        checking :data:`~.MODEL_ID_INFO_MAP` first (per-ID override, e.g. for tabular variants)
        and falling back to :data:`~.MATERIAL_MODEL_MAP` (class-level default).

        Model sections whose ``modelId`` is not registered are silently skipped or warned
        depending on whether they appear in :data:`~._METADATA_ONLY_MODEL_IDS`.

        Parameters
        ----------
        material_data : ExportMaterial
            A single exported material record.

        Yields
        ------
        tuple[type, str, GrantaMaterialModel, ModelInfo | None]
            The resolved model class, its Granta MI model ID, its model section, and
            the resolved :class:`~.ModelInfo` (may be ``None`` if no mapping is registered).
        """
        models = material_data.models
        if not _is_set(models):
            return
        for model_section in models:
            model_id = model_section.model_id if _is_set(model_section.model_id) else None
            model_class = MODEL_ID_MAP.get(model_id)
            if model_class is not None:
                model_info = MODEL_ID_INFO_MAP.get(model_id) or MATERIAL_MODEL_MAP.get(model_class)
                _logger.debug("Dispatching modelId='%s' → %s.", model_id, model_class.__name__)
                yield model_class, model_id, model_section, model_info
            elif model_id in _METADATA_ONLY_MODEL_IDS:
                _logger.debug("Skipping metadata-only Granta MI modelId='%s'.", model_id)
            else:
                _logger.warning("No mapping registered for Granta MI modelId='%s'. ", model_id)


def export_response_from_dict(payload: dict) -> ModelExportResponse:
    """
    Deserialize a raw export JSON dict into a :class:`ModelExportResponse` (mainly for tests).

    Returns
    -------
    ModelExportResponse
        Typed export response.
    """
    return deserialize_export_payload(payload)
