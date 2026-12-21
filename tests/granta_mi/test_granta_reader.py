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

import json
import logging
import warnings

from ansys.grantami.integrationcore_openapi.integration.models import SequencedData
from ansys.grantami.integrationcore_openapi.material_models.models import (
    MaterialModel as GrantaMaterialModel,
)
import pytest

from ansys.materials.manager.integrations._common import ModelInfo
from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi._granta_model_map import (
    MATERIAL_MODEL_MAP,
    MODEL_ID_MAP,
)
from ansys.materials.manager.integrations.granta_mi._granta_reader import (
    _make_quantity,
    get_property_with_unit,
)
from ansys.materials.manager.integrations.granta_mi.granta_material_reader import (
    GrantaMaterialReader,
)
from ansys.materials.manager.models._material_models.density import Density
from ansys.materials.manager.models._material_models.specific_heat import SpecificHeat
from ansys.materials.manager.models._material_models.thermal_conductivity_isotropic import (
    ThermalConductivityIsotropic,
)

from .common import (
    density_model_section,
    export_response_from_dict,
    minimal_export,
    sequenced_export,
)
from .static_test_data import SYNTHETIC_VALUE_SECTION


class TestConvertMaterials:
    pytestmark = pytest.mark.usefixtures("_clean_model_maps")

    def test_convert_materials_empty_response(self):
        """convert_materials should return an empty dict when there are no materials."""
        reader = GrantaMaterialReader(export_response_from_dict({"materials": []}))
        assert reader.convert_materials() == {}

    def test_convert_materials_reads_material_name(self):
        """convert_materials should read 'materialName' from the Granta MI schema."""
        raw = minimal_export(name="Aluminium")
        result = GrantaMaterialReader(raw).convert_materials()
        assert result["mat-1"].name == "Aluminium"

    def test_convert_materials_reads_material_id(self):
        """convert_materials should read 'materialId' from the Granta MI schema."""
        raw = minimal_export(name="Copper", material_id="cu-42")
        result = GrantaMaterialReader(raw).convert_materials()
        assert result["cu-42"].mat_id == 1
        assert result["cu-42"].guid == "cu-42"

    def test_convert_materials_multiple_materials(self):
        """All materials in the response should be deserialized."""
        raw = export_response_from_dict(
            {
                "materials": [
                    {"materialName": "Mat A", "materialId": "mat-a", "models": []},
                    {"materialName": "Mat B", "materialId": "mat-b", "models": []},
                ]
            }
        )
        result = GrantaMaterialReader(raw).convert_materials()
        assert set(result.keys()) == {"mat-a", "mat-b"}
        assert [(result[name].mat_id, result[name].guid) for name in ("mat-a", "mat-b")] == [
            (1, "mat-a"),
            (2, "mat-b"),
        ]

    def test_duplicate_names_are_retained_by_guid(self):
        raw = {
            "materials": [
                {"materialName": "Steel", "materialId": "guid-1", "models": []},
                {"materialName": "Steel", "materialId": "guid-2", "models": []},
            ]
        }
        result = GrantaMaterialReader(raw).convert_materials()
        assert set(result) == {"guid-1", "guid-2"}
        assert [material.name for material in result.values()] == ["Steel", "Steel"]

    def test_duplicate_guid_is_rejected(self):
        raw = {
            "materials": [
                {"materialName": "Steel", "materialId": "guid-1", "models": []},
                {"materialName": "Copper", "materialId": "guid-1", "models": []},
            ]
        }
        with pytest.raises(GrantaMIError, match="Duplicate Granta MI material GUID"):
            GrantaMaterialReader(raw).convert_materials()

    def test_export_issues_warn_without_discarding_successes(self, caplog):
        raw = {
            "issues": {
                "missingRecordHistoryGuids": ["missing-guid"],
                "unresolvedMmds": {"guid-1": ["missing-model"]},
                "otherMessages": [],
            },
            "materials": [{"materialName": "Steel", "materialId": "guid-1", "models": []}],
        }
        with caplog.at_level(logging.WARNING):
            result = GrantaMaterialReader(raw).convert_materials()
        assert result["guid-1"].name == "Steel"
        assert "missing_record_history_guids" in caplog.text
        assert "missing-guid" in caplog.text
        assert "unresolved_mmds" in caplog.text
        assert "missing-model" in caplog.text
        assert "other_messages" not in caplog.text

    def test_visit_material_model_dispatches_on_model_id(self):
        """_iter_model_sections should dispatch on 'modelId' via MODEL_ID_MAP."""
        MODEL_ID_MAP["density"] = Density
        MATERIAL_MODEL_MAP[Density] = ModelInfo(
            labels=["Density"],
            attributes=["density"],
        )
        raw = minimal_export(models=[density_model_section(7850.0)])
        result = GrantaMaterialReader(raw).convert_materials()

        density_model = result["mat-1"].get_model_by_name("Density")
        assert density_model is not None
        assert density_model.density.value[0] == pytest.approx(7850.0)
        assert density_model.density.unit == "kg m^-3"

    def test_visit_material_model_reads_properties_array(self):
        """Labels should be matched against the 'name' field in the 'properties' array."""
        MODEL_ID_MAP["density"] = Density
        MATERIAL_MODEL_MAP[Density] = ModelInfo(
            labels=["Density"],
            attributes=["density"],
        )
        raw = minimal_export(models=[density_model_section(2700.0)])
        result = GrantaMaterialReader(raw).convert_materials()
        assert result["mat-1"].get_model_by_name("Density").density.value[0] == pytest.approx(
            2700.0
        )

    def test_visit_material_model_with_method_read(self):
        """visit_material_model should call method_read when provided."""

        def _read_density(data: dict):
            value, _unit = get_property_with_unit(data, "Density")
            return ["density"], [value * 2]

        MODEL_ID_MAP["density"] = Density
        MATERIAL_MODEL_MAP[Density] = ModelInfo(method_read=_read_density)
        raw = minimal_export(models=[density_model_section(1000.0)])
        result = GrantaMaterialReader(raw).convert_materials()

        density_model = result["mat-1"].get_model_by_name("Density")
        assert density_model is not None
        assert density_model.density == pytest.approx(2000.0)

    def test_metadata_only_model_ids_are_skipped_silently(self):
        raw = minimal_export(
            models=[
                {"modelId": "classification", "modelName": "Classification", "properties": []},
                {"modelId": "description", "modelName": "Description", "properties": []},
                {"modelId": "rendering", "modelName": "Rendering", "properties": []},
            ]
        )
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = GrantaMaterialReader(raw).convert_materials()

        assert len(result["mat-1"].models) == 0
        assert len(caught) == 0, f"Unexpected warnings: {[str(w.message) for w in caught]}"

    def test_unknown_model_id_emits_logger_warning(self, caplog):
        raw = minimal_export(
            models=[{"modelId": "b.h.curve", "modelName": "B-H curve", "properties": []}]
        )
        with caplog.at_level(
            logging.WARNING,
            logger="ansys.materials.manager.integrations.granta_mi.granta_material_reader",
        ):
            GrantaMaterialReader(raw).convert_materials()

        assert any("b.h.curve" in record.message for record in caplog.records)
        warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_records) == 1

    def test_unknown_model_id_does_not_raise(self):
        raw = minimal_export(
            models=[{"modelId": "some.future.model", "modelName": "Future Model", "properties": []}]
        )
        result = GrantaMaterialReader(raw).convert_materials()
        assert "mat-1" in result
        assert len(result["mat-1"].models) == 0

    def test_visit_material_model_warns_when_class_not_in_material_model_map(self):
        """visit_material_model should warn when the class has no entry in MATERIAL_MODEL_MAP."""
        reader = GrantaMaterialReader(export_response_from_dict({"materials": []}))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = reader.visit_material_model(
                Density, GrantaMaterialModel(model_id="density", properties=[])
            )

        assert result is None
        assert any("Density" in str(w.message) for w in caught)

    def test_iter_materials_missing_key_yields_nothing(self):
        """If 'materials' is absent, iteration should yield nothing."""
        result = GrantaMaterialReader(export_response_from_dict({})).convert_materials()
        assert result == {}

    def test_value_wrapped_response_is_unwrapped(self):
        """The reader should unwrap the Granta MI 'value' envelope before iterating."""
        wrapped = sequenced_export(name="Steel", material_id="s-1")

        result = GrantaMaterialReader(wrapped).convert_materials()

        assert "s-1" in result
        assert result["s-1"].mat_id == 1
        assert result["s-1"].guid == "s-1"


class TestSyntheticPayload:
    pytestmark = pytest.mark.usefixtures("_clean_model_maps")

    def test_real_payload_parses_material_name_and_id(self):
        """The reader should extract material name and ID from the Granta MI payload."""
        result = GrantaMaterialReader(
            export_response_from_dict(SYNTHETIC_VALUE_SECTION)
        ).convert_materials()

        assert "c0ffee00-0000-4242-beef-123456789abc" in result
        assert result["c0ffee00-0000-4242-beef-123456789abc"].mat_id == 1
        assert (
            result["c0ffee00-0000-4242-beef-123456789abc"].guid
            == "c0ffee00-0000-4242-beef-123456789abc"
        )

    def test_real_payload_skips_unregistered_models_with_warning(self, caplog):
        with caplog.at_level(
            logging.WARNING,
            logger="ansys.materials.manager.integrations.granta_mi.granta_material_reader",
        ):
            result = GrantaMaterialReader(
                export_response_from_dict(SYNTHETIC_VALUE_SECTION)
            ).convert_materials()

        assert "c0ffee00-0000-4242-beef-123456789abc" in result
        assert result["c0ffee00-0000-4242-beef-123456789abc"].models == []

        warned_ids = {
            r.message.split("'")[1] for r in caplog.records if r.levelno == logging.WARNING
        }
        assert "density" in warned_ids
        assert "classification" not in warned_ids
        assert "description" not in warned_ids
        assert "rendering" not in warned_ids

    def test_real_payload_density_model(self):
        """Density should be parsed from the payload when the mapping is registered."""
        MODEL_ID_MAP["density"] = Density
        MATERIAL_MODEL_MAP[Density] = ModelInfo(labels=["Density"], attributes=["density"])

        result = GrantaMaterialReader(
            export_response_from_dict(SYNTHETIC_VALUE_SECTION)
        ).convert_materials()
        density_model = result["c0ffee00-0000-4242-beef-123456789abc"].get_model_by_name("Density")

        assert density_model is not None
        assert density_model.density.value[0] == pytest.approx(3210.5)
        assert density_model.density.unit == "kg m^-3"

    def test_density_model_accepts_megagrams_per_cubic_meter(self):
        """Density in Mg/m^3 should retain its magnitude and convert to an ansys.units quantity."""
        MODEL_ID_MAP["density"] = Density
        MATERIAL_MODEL_MAP[Density] = ModelInfo(labels=["Density"], attributes=["density"])
        density = density_model_section(7.9163510550063405)
        density["properties"][0]["unit"] = "Mg/m^3"

        result = GrantaMaterialReader(minimal_export(models=[density])).convert_materials()
        density_model = result["mat-1"].get_model_by_name("Density")

        assert density_model is not None
        assert density_model.density.value[0] == pytest.approx(7.9163510550063405)
        assert density_model.density.unit == "Mg m^-3"

    def test_real_payload_specific_heat_model(self):
        """SpecificHeat should be parsed from the payload when the mapping is registered."""
        MODEL_ID_MAP["specific.heat.capacity"] = SpecificHeat
        MATERIAL_MODEL_MAP[SpecificHeat] = ModelInfo(
            labels=["Specific heat capacity"], attributes=["specific_heat"]
        )

        result = GrantaMaterialReader(
            export_response_from_dict(SYNTHETIC_VALUE_SECTION)
        ).convert_materials()
        sh_model = result["c0ffee00-0000-4242-beef-123456789abc"].get_model_by_name("Specific Heat")

        assert sh_model is not None
        assert sh_model.specific_heat.value[0] == pytest.approx(875.0)
        assert sh_model.specific_heat.unit == "J kg^-1 K^-1"

    def test_real_payload_thermal_conductivity_model(self):
        """ThermalConductivityIsotropic should be parsed from the payload when registered."""
        MODEL_ID_MAP["thermal.conductivity"] = ThermalConductivityIsotropic
        MATERIAL_MODEL_MAP[ThermalConductivityIsotropic] = ModelInfo(
            labels=["Thermal conductivity"], attributes=["thermal_conductivity"]
        )

        result = GrantaMaterialReader(
            export_response_from_dict(SYNTHETIC_VALUE_SECTION)
        ).convert_materials()
        tc_model = result["c0ffee00-0000-4242-beef-123456789abc"].get_model_by_name(
            "Thermal Conductivity"
        )

        assert tc_model is not None
        assert tc_model.thermal_conductivity.value[0] == pytest.approx(42.0)
        assert tc_model.thermal_conductivity.unit == "W m^-1 K^-1"

    def test_real_payload_multiple_models_registered(self):
        """All registered models should be populated in a single convert_materials call."""
        MODEL_ID_MAP["density"] = Density
        MATERIAL_MODEL_MAP[Density] = ModelInfo(labels=["Density"], attributes=["density"])
        MODEL_ID_MAP["specific.heat.capacity"] = SpecificHeat
        MATERIAL_MODEL_MAP[SpecificHeat] = ModelInfo(
            labels=["Specific heat capacity"], attributes=["specific_heat"]
        )
        MODEL_ID_MAP["thermal.conductivity"] = ThermalConductivityIsotropic
        MATERIAL_MODEL_MAP[ThermalConductivityIsotropic] = ModelInfo(
            labels=["Thermal conductivity"], attributes=["thermal_conductivity"]
        )

        result = GrantaMaterialReader(
            export_response_from_dict(SYNTHETIC_VALUE_SECTION)
        ).convert_materials()
        mat = result["c0ffee00-0000-4242-beef-123456789abc"]

        assert mat.get_model_by_name("Density") is not None
        assert mat.get_model_by_name("Specific Heat") is not None
        assert mat.get_model_by_name("Thermal Conductivity") is not None
        assert len(mat.models) == 3

    def test_unknown_unit_skips_property_and_warns(self, caplog):
        """A property whose unit is not in _GRANTA_MI_UNIT_MAP should be skipped with a warning."""
        MODEL_ID_MAP["density"] = Density
        MATERIAL_MODEL_MAP[Density] = ModelInfo(labels=["Density"], attributes=["density"])

        raw = minimal_export(
            models=[
                {
                    "modelName": "Density",
                    "modelId": "density",
                    "properties": [
                        {
                            "name": "Density",
                            "symbol": "rho",
                            "unit": "furlong/fortnight^3",
                            "numericValue": 1234.0,
                        }
                    ],
                }
            ]
        )

        with caplog.at_level(logging.WARNING):
            result = GrantaMaterialReader(raw).convert_materials()

        assert "mat-1" in result
        density_model = result["mat-1"].get_model_by_name("Density")
        assert density_model is not None
        assert density_model.density is None
        assert any("furlong/fortnight^3" in r.message for r in caplog.records)

    def test_malformed_value_envelope_raises_granta_mi_error(self):
        """A value field containing invalid JSON should raise GrantaMIError with a clear message."""
        malformed = SequencedData(id=1, value="not valid json {[}")

        with pytest.raises(GrantaMIError, match="could not be parsed as JSON"):
            GrantaMaterialReader(malformed).convert_materials()

    def test_missing_material_name_raises_granta_mi_error(self):
        """A material record missing 'materialName' should raise GrantaMIError."""
        raw = SequencedData(id=1, value=json.dumps({"materials": [{"models": []}]}))

        with pytest.raises(GrantaMIError, match="missing required field"):
            GrantaMaterialReader(raw).convert_materials()

    def test_missing_material_id_raises_granta_mi_error(self):
        """A material record missing 'materialId' should raise GrantaMIError."""
        raw = SequencedData(
            id=1,
            value=json.dumps({"materials": [{"materialName": "Steel", "models": []}]}),
        )

        with pytest.raises(GrantaMIError, match="missing required field"):
            GrantaMaterialReader(raw).convert_materials()


@pytest.mark.parametrize(
    ("granta_unit", "target_unit", "expected"),
    [
        ("lb/in^3", "kg m^-3", 27679.9047102),
        ("psi", "Pa", 6894.75729317),
        ("MPa", "Pa", 1e6),
        ("GPa", "Pa", 1e9),
        ("ohm.ft", "ohm m", 0.3048),
        ("\u00b5ohm.cm", "ohm m", 1e-8),
        ("BTU/lb.\u00b0F", "J kg^-1 K^-1", 4186.80058485),
        ("BTU/hr.ft.\u00b0F", "W m^-1 K^-1", 1.73073491),
        ("strain/\u00b0F", "K^-1", 1.8),
        ("\u00b5strain/\u00b0C", "K^-1", 1e-6),
        ("\u00b5strain/\u00b0F", "K^-1", 1.8e-6),
        ("% strain", "", 0.01),
        ("\u00b0F", "C", -17.22222222),
    ],
)
def test_granta_units_convert_to_expected_values(granta_unit, target_unit, expected):
    quantity = _make_quantity(1.0, granta_unit)
    assert quantity.to(target_unit).value[0] == pytest.approx(expected)
