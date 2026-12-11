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

"""Provides the ``MaterialManager`` class."""

from __future__ import annotations

from collections.abc import Sequence
import logging
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ansys.units import PreferredUnits, UnitSystem

from .integrations import (
    FluentWriter,
    LsDynaWriter,
    MapdlWriter,
    MatmlReader,
    MatmlWriter,
    read_mapdl,
)
from .models import Material, MaterialModel
from .models._common import _DynaDeck, _DynaKeywordBase, _FluentCore, _MapdlCore

if TYPE_CHECKING:
    from ansys.materials.manager.integrations.granta_mi._connection import (
        CloudConnection,
        OnPremisesConnection,
    )


class MaterialManager:
    """
    Manage material creation, assignment, and other management tasks.

    This class is the main entry point for the Pythonic material management interface.
    """

    _materials: dict[str, Material]
    _logger = logging.getLogger(__name__)

    def __init__(
        self,
        unit_system: UnitSystem | None = None,
        preferred_units: PreferredUnits | None = None,
    ):
        """Initialize the material manager instance."""
        self._materials = {}
        self._unit_system = unit_system
        self._preferred_units = preferred_units

    @property
    def materials(self) -> dict[str, Material]:
        """The material models."""
        return self._materials

    @property
    def client(self) -> Any:
        """The provided client."""
        return self._client

    @client.setter
    def client(self, value: Any) -> None:
        self._client = value

    @property
    def unit_system(self) -> UnitSystem | None:
        """The unit system used by the material manager."""
        return self._unit_system

    def set_unit_system(self, unit_system: UnitSystem) -> None:
        """Set the unit system used by the material manager."""
        self._unit_system = unit_system
        for material in self._materials.values():
            material.convert_to_unit_system(unit_system, self._preferred_units)

    @property
    def preferred_units(self) -> PreferredUnits | None:
        """The preferred units used when converting material quantities."""
        return self._preferred_units

    def set_preferred_units(self, preferred_units: PreferredUnits | None) -> None:
        """Set the preferred units used by the material manager.

        Parameters
        ----------
        preferred_units : PreferredUnits | None
            Preferred units to apply when converting material quantities.

        Raises
        ------
        Exception
            If the unit system of the material manager is not set.
        """
        self._preferred_units = preferred_units
        if self._unit_system is None:
            raise Exception("Unit system is not set.")
        for material in self._materials.values():
            material.convert_to_unit_system(self._unit_system, preferred_units)

    def add_material(self, material: Material) -> None:
        """Add a material into the library.

        Parameters
        ----------
        material : Material
            Material to add.

        Raises
        ------
        Exception
            If a material with the same name is already present in the library.
        """
        material_found = self.materials.get(material.name, None)
        if material_found is None:
            if self.unit_system is not None:
                material.convert_to_unit_system(self.unit_system, self._preferred_units)
            self.materials[material.name] = material
            print(f"The material with name {material.name} was added to the library.")
            # TODO: we might need to consider taking care of the ids and uids probably
        else:
            raise Exception(
                f"The material with name {material.name} is already present in the library."
            )

    def extend_material(self, material_name: str, material_models: list[MaterialModel]) -> None:
        """Extend the models defined within a specific material."""
        material = self.materials.get(material_name, None)
        if material is not None:
            if self.unit_system is not None:
                for model in material_models:
                    model.convert_to_unit_system(self.unit_system, self._preferred_units)
            material.append_models(material_models)
        else:
            print(f"The material with name {material_name} was not found.")

    def delete_material(self, material_name: str):
        """Delete a material from the library."""
        material = self.materials.pop(material_name, None)
        if material is None:
            print(f"The material with name {material_name} was not found.")

    def _get_materials_to_write(self, material_names: Sequence[str] | None) -> Sequence[Material]:
        """Return the materials to be written.

        Parameters
        ----------
        material_names : Sequence[str] | None
            Names of the materials to write. If empty or ``None``, all materials are returned.

        Returns
        -------
        Sequence[Material]
            Materials selected for writing.

        Raises
        ------
        Exception
            If the library contains no materials.
        """
        if self.materials is None or len(self.materials) == 0:
            raise Exception("No materials found in the library.")
        if not material_names:
            return list(self.materials.values())
        return [
            material for name in material_names if (material := self.get_material(name)) is not None
        ]

    def get_material(self, material_name) -> Material | None:
        """Return a material from the library.

        Parameters
        ----------
        material_name : str
            Name of the material to retrieve.

        Returns
        -------
        Material | None
            The material, or ``None`` if it is not found in the library.
        """
        material = self.materials.get(material_name, None)
        if material is None:
            print(f"The material with name {material_name} was not found in the library.")
        return material

    def _add_library(self, material_dic: dict[str, Material], *, assign_new_ids: bool = False):
        """Add a material dictionary to the library.

        Parameters
        ----------
        material_dic : dict[str, Material]
            Materials to add.
        assign_new_ids : bool
            Assign new numeric material IDs after those already in use.
        """
        used_names = set(self.materials)
        original_names = {material.name for material in material_dic.values()}
        for material in material_dic.values():
            if material.name in used_names:
                original_name = material.name
                base_name = f"{original_name} ({material.guid})"
                name = base_name
                suffix = 2
                while name in used_names or name in original_names:
                    name = f"{base_name} ({suffix})"
                    suffix += 1
                material.name = name
                self._logger.warning(
                    "Material name %r already exists; imported as %r.",
                    original_name,
                    name,
                )
            used_names.add(material.name)
        if assign_new_ids:
            used_ids = []
            for material in self.materials.values():
                mat_id = material.mat_id
                if isinstance(mat_id, bool):
                    continue
                if isinstance(mat_id, int):
                    used_ids.append(mat_id)
                elif isinstance(mat_id, str):
                    try:
                        used_ids.append(int(mat_id))
                    except ValueError:
                        pass
            next_id = max([0, *used_ids]) + 1
            for material in material_dic.values():
                material.mat_id = next_id
                next_id += 1
        self._materials.update((material.name, material) for material in material_dic.values())

    def write_to_matml(
        self,
        path: str | Path,
        material_names: list[str] | None = None,
        unit_system: UnitSystem | None = None,
        preferred_units: PreferredUnits | None = None,
    ) -> None:
        """Write the materials in the library to a MatML file.

        Preferred units are applied when converting quantities to ``unit_system``.
        """
        if unit_system is None:
            unit_system = self._unit_system
        if preferred_units is None:
            preferred_units = self._preferred_units
        materials = self._get_materials_to_write(material_names)
        writer = MatmlWriter(materials, unit_system=unit_system, preferred_units=preferred_units)
        writer.write(path, indent=True)

    def read_from_matml(
        self,
        path: str | Path,
        unit_system: UnitSystem | None = None,
        preferred_units: PreferredUnits | None = None,
    ) -> None:
        """Read materials from a MatML file and add them to the library."""
        if unit_system is None:
            unit_system = self._unit_system
        if preferred_units is None:
            preferred_units = self._preferred_units
        matml_reader = MatmlReader(path, unit_system=unit_system, preferred_units=preferred_units)
        material_dic = matml_reader.convert_matml_materials()
        self._add_library(material_dic)
        print("The materials were correctly read from the provided xml file.")

    def write_to_mapdl(
        self,
        mapdl_client: _MapdlCore | None = None,
        material_names: list[str] | None = None,
        material_ids: list[int] | None = None,
        reference_temperatures: list[float] | None = None,
    ) -> list[str] | None:
        """Write a material to the connected MAPDL session.

        Returns
        -------
        list[str] | None
            The MAPDL commands generated by the writer, or ``None`` if the writer returns none.
        """
        materials = self._get_materials_to_write(material_names)
        writer = MapdlWriter(materials)
        return writer.write(mapdl_client, material_names, material_ids, reference_temperatures)

    def read_from_mapdl_session(self, mapdl_client: _MapdlCore) -> None:
        """Read material from the pyansys client session."""
        materials = read_mapdl(mapdl_client)
        self._add_library(materials)

    def write_to_ls_dyna(
        self, deck: _DynaDeck | None = None, material_names: list[str] | None = None
    ) -> list[_DynaKeywordBase] | None:
        """Write the materials in the library to a LS-DYNA keyword file.

        Returns
        -------
        list[DynaKeywordBase] | None
            The LS-DYNA keywords generated by the writer, or ``None`` if the writer returns none.
        """
        materials = self._get_materials_to_write(material_names)
        writer = LsDynaWriter(materials)
        return writer.write(deck)

    def write_to_fluent(
        self, fluent_client: _FluentCore, material_names: list[str] | None = None
    ) -> list[dict]:
        """Write a material to the connected Fluent session.

        Returns
        -------
        list[dict]
            The Fluent material definitions generated by the writer.
        """
        materials = self._get_materials_to_write(material_names)
        writer = FluentWriter(materials)
        return writer.write(material_names)

    @classmethod
    def from_granta_material_picker(
        cls,
        connection: CloudConnection | OnPremisesConnection,
        package_name: str | None = None,
        *,
        selection_timeout: float | None = None,
    ) -> MaterialManager:
        """
        Create a :class:`MaterialManager` pre-populated from a Granta MI Material Picker session.

        Opens the Granta Material Picker in the default browser, waits for the user
        to select a material, then converts the response into ``Material`` objects.

        Requires the ``grantami`` extra::

            pip install ansys-materials-manager[grantami]

        Configure the deployment with a
        connection
        from :meth:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials.production`,
        :meth:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials.preview`, or
        :meth:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials.on_premises`. See
        :ref:`ref_grantami`.

        Parameters
        ----------
        package_name : str, optional
            The package name used to define which material models are exported from
            Granta MI.
        connection : CloudConnection | OnPremisesConnection
            Connection builder from
            :class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials`.
            Use this to configure authentication, HTTP session settings, login timeout,
            and API routes before calling this method.
        selection_timeout : float | None, optional
            For on-premises deployments, maximum time in seconds to wait for a material
            selection. Defaults to 300 seconds. This does not change the server's session expiry,
            and network retries can extend the actual wait.

        Returns
        -------
        MaterialManager
            A new ``MaterialManager`` instance populated with the selected materials.

        Raises
        ------
        ImportError
            If the required Granta MI client dependencies are not installed.
        ValueError
            If ``selection_timeout`` is not positive and finite or is used with a cloud connection.
        """
        manager = cls()
        manager.read_from_granta_material_picker(
            connection=connection,
            package_name=package_name,
            selection_timeout=selection_timeout,
        )
        return manager

    def read_from_granta_material_picker(
        self,
        connection: CloudConnection | OnPremisesConnection,
        package_name: str | None = None,
        *,
        selection_timeout: float | None = None,
    ) -> None:
        """
        Fetch materials from Granta MI and add them to the library.

        Opens the Granta Material Picker in the default browser, waits for a selection, then merges
        the returned materials into this manager's library.

        Requires the ``grantami`` extra::

            pip install ansys-materials-manager[grantami]

        Parameters
        ----------
        package_name : str, optional
            The package name used to define which material models are exported from
            Granta MI.
        connection : CloudConnection | OnPremisesConnection
            Connection builder from
            :class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials`.
        selection_timeout : float | None, optional
            For on-premises deployments, maximum time in seconds to wait for a material
            selection. Defaults to 300 seconds. This does not change the server's session expiry,
            and network retries can extend the actual wait.

        Raises
        ------
        ImportError
            If the required Granta MI client dependencies are not installed.
        ValueError
            If ``selection_timeout`` is not positive and finite or is used with a cloud connection.
        """
        import webbrowser

        from ansys.materials.manager.integrations.granta_mi._connection import (
            OnPremisesConnection,
            configure_picker_builder,
        )
        from ansys.materials.manager.integrations.granta_mi.granta_material_reader import (
            GrantaMaterialReader,
        )

        if selection_timeout is not None:
            if not isinstance(connection, OnPremisesConnection):
                raise ValueError("selection_timeout is only supported for on-premises connections.")
            if not math.isfinite(selection_timeout) or selection_timeout <= 0:
                raise ValueError("selection_timeout must be positive and finite.")

        picker = configure_picker_builder(connection, package_name=package_name)

        with picker.connect() as client:
            picker_url = client.selection_url
            self._logger.info("Opening Granta selection page in browser: %s", picker_url)
            webbrowser.open(picker_url)
            if selection_timeout is None:
                raw_data = client.fetch_data()
            else:
                raw_data = client.fetch_data(timeout=selection_timeout)

        material_dict = GrantaMaterialReader(raw_data).convert_materials()
        if self.unit_system is not None:
            for material in material_dict.values():
                material.convert_to_unit_system(self.unit_system, self._preferred_units)
        self._add_library(material_dict, assign_new_ids=True)
        self._logger.info("Added %d material(s) from Granta MI.", len(material_dict))

    @classmethod
    def from_granta_mms(
        cls,
        *,
        database_key: str,
        record_history_guids: str | Sequence[str],
        connection: OnPremisesConnection,
        package_name: str | None = "ALL",
        unit_system: str | None = None,
        mmd_ids: list[str] | None = None,
        use_absolute_units: bool | None = None,
    ) -> MaterialManager:
        """
        Create a :class:`MaterialManager` populated from a direct MMS export.

        Calls the Material Model Service ``POST /v1/models/export`` endpoint using
        ``database_key`` and one or more record **history** GUIDs.

        Requires the ``grantami`` extra::

            pip install ansys-materials-manager[grantami]

        Parameters
        ----------
        database_key : str
            MI database key, e.g. ``"MI_JAHM"``.
        record_history_guids : str | Sequence[str]
            Record history GUID(s) to export.
        package_name : str, optional
            Analysis package filter (``MMS-Package`` header), e.g. ``"Workbench"``.
            Defaults to ``"ALL"``. Pass ``None`` for unrestricted models only.
        unit_system : str, optional
            Target unit system, e.g. ``"SI (Consistent)"``.
        mmd_ids : list[str], optional
            Restrict export to specific material model definition IDs.
        use_absolute_units : bool, optional
            Request absolute unit values where supported.
        connection : OnPremisesConnection
            Connection builder from
            :class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials`.
            Use this to configure authentication, HTTP session settings, login timeout,
            and API routes before calling this method.

        Returns
        -------
        MaterialManager
            A new manager instance populated with the exported materials.

        Raises
        ------
        TypeError
            If the connection is not an on-premises connection.
        """
        manager = cls()
        manager.read_from_granta_mms(
            connection=connection,
            database_key=database_key,
            record_history_guids=record_history_guids,
            package_name=package_name,
            unit_system=unit_system,
            mmd_ids=mmd_ids,
            use_absolute_units=use_absolute_units,
        )
        return manager

    def read_from_granta_mms(
        self,
        database_key: str,
        record_history_guids: str | Sequence[str],
        *,
        connection: OnPremisesConnection,
        package_name: str | None = "ALL",
        unit_system: str | None = None,
        mmd_ids: list[str] | None = None,
        use_absolute_units: bool | None = None,
    ) -> None:
        """
        Export materials from the Material Model Service and add them to the library.

        Requires the ``grantami`` extra::

            pip install ansys-materials-manager[grantami]

        Parameters
        ----------
        database_key : str
            MI database key, e.g. ``"MI_JAHM"``.
        record_history_guids : str | Sequence[str]
            Record history GUID(s) to export.
        package_name : str, optional
            Analysis package filter (``MMS-Package`` header). Defaults to ``"ALL"``.
            Pass ``None`` for unrestricted models only.
        unit_system : str, optional
            Target unit system name.
        mmd_ids : list[str], optional
            Restrict export to specific material model definition IDs.
        use_absolute_units : bool, optional
            Request absolute unit values where supported.
        connection : OnPremisesConnection
            Connection builder from
            :class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials`.

        Raises
        ------
        TypeError
            If the connection is not an on-premises connection.
        """
        from ansys.materials.manager.integrations.granta_mi._connection import (
            configure_mms_builder,
        )
        from ansys.materials.manager.integrations.granta_mi.granta_material_reader import (
            GrantaMaterialReader,
        )

        mms = configure_mms_builder(connection)

        with mms.connect() as client:
            raw_data = client.export_models(
                database_key=database_key,
                record_history_guids=record_history_guids,
                package_name=package_name,
                unit_system=unit_system,
                mmd_ids=mmd_ids,
                use_absolute_units=use_absolute_units,
            )

        material_dict = GrantaMaterialReader(raw_data).convert_materials()
        if self.unit_system is not None:
            for material in material_dict.values():
                material.convert_to_unit_system(self.unit_system, self._preferred_units)
        self._add_library(material_dict, assign_new_ids=True)
        self._logger.info("Added %d material(s) from Granta MI MMS.", len(material_dict))
