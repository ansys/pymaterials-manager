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

from unittest.mock import MagicMock, patch

from ansys.units import Quantity, UnitSystem
import pytest

from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials
from ansys.materials.manager.material_manager import MaterialManager
from ansys.materials.manager.models import Density
from ansys.materials.manager.models.material import Material

from .common import minimal_export, tabular_density_section

GRANTA_MI_URL = "https://grantamaterials.ansys.com"
DATABASE_KEY = "MI_JAHM"
RECORD_GUID = "4de6160b-5026-4076-81b7-98edf44c68de"

_RAW_EXPORT = MagicMock()
_MATERIAL_DICT = {"Steel": Material(name="Steel", material_id="mat-1")}

_READER_PATH = (
    "ansys.materials.manager.integrations.granta_mi.granta_material_reader.GrantaMaterialReader"
)
_MMS_CLIENT_PATH = (
    "ansys.materials.manager.integrations.granta_mi.granta_mms_client.GrantaMmsClient"
)


@pytest.fixture
def mock_reader():
    mock_cls = MagicMock()
    mock_instance = MagicMock()
    mock_cls.return_value = mock_instance
    mock_instance.convert_materials.return_value = _MATERIAL_DICT
    with patch(_READER_PATH, mock_cls):
        yield mock_instance


@pytest.fixture
def mock_mms_client():
    mock_instance = MagicMock()
    mock_instance.export_models.return_value = _RAW_EXPORT
    with patch(_MMS_CLIENT_PATH) as mock_cls:
        mock_cls.return_value.__enter__.return_value = mock_instance
        mock_cls.return_value.__exit__.return_value = None
        yield mock_instance


def test_from_granta_mms_returns_material_manager(mock_mms_client, mock_reader):
    manager = MaterialManager.from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
        package_name="Workbench",
    )

    assert isinstance(manager, MaterialManager)
    assert "Steel" in manager.materials


def test_read_from_granta_mms_forwards_export_parameters(mock_mms_client, mock_reader):
    manager = MaterialManager()
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=[RECORD_GUID],
        package_name="Workbench",
        unit_system="SI (Consistent)",
    )

    mock_mms_client.export_models.assert_called_once_with(
        database_key=DATABASE_KEY,
        record_history_guids=[RECORD_GUID],
        package_name="Workbench",
        unit_system="SI (Consistent)",
        mmd_ids=None,
        use_absolute_units=None,
    )
    assert "Steel" in manager.materials


def test_read_from_granta_mms_converts_to_manager_unit_system(mock_mms_client, mock_reader):
    manager = MaterialManager(unit_system=UnitSystem(system="SI"))
    mock_reader.convert_materials.return_value = {
        "guid-1": Material(
            name="Steel", models=[Density(density=Quantity(value=[7.85], units="g cm^-3"))]
        )
    }

    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )

    density = manager.materials["Steel"].get_model_by_name("Density").density
    assert density.value[0] == pytest.approx(7850.0)
    assert str(density.unit) == "kg m^-3"


def test_read_from_granta_mms_converts_tabular_data(mock_mms_client):
    section = tabular_density_section([0.0, 100.0], [7.85, 7.8])
    section["properties"][0]["columns"][0]["unit"] = "Mg/m^3"
    mock_mms_client.export_models.return_value = minimal_export(models=[section])
    manager = MaterialManager(unit_system=UnitSystem(system="SI"))

    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )

    density = manager.materials["Steel"].get_model_by_name("Density").density
    assert density.values.value == pytest.approx([7850, 7800])
    assert density.independent_parameters[0].values.value == pytest.approx([273.15, 373.15])


@pytest.mark.parametrize("package_name", ["ALL", None, "Workbench"])
def test_read_from_granta_mms_forwards_package_selection(
    mock_mms_client, mock_reader, package_name
):
    manager = MaterialManager()
    kwargs = {} if package_name == "ALL" else {"package_name": package_name}
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
        **kwargs,
    )
    assert mock_mms_client.export_models.call_args.kwargs["package_name"] == package_name


def test_from_granta_mms_defaults_to_all_packages(mock_mms_client, mock_reader):
    MaterialManager.from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert mock_mms_client.export_models.call_args.kwargs["package_name"] == "ALL"


def test_read_from_granta_mms_assigns_unused_ids(mock_mms_client, mock_reader):
    manager = MaterialManager()
    manager._materials = {
        "Existing": Material(name="Existing", material_id=4),
        "Legacy": Material(name="Legacy", material_id="legacy"),
    }
    mock_reader.convert_materials.return_value = {
        "Steel": Material(name="Steel", material_id=1, guid="guid-1"),
        "Copper": Material(name="Copper", material_id=2, guid="guid-2"),
    }

    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )

    assert (manager.materials["Existing"].mat_id, manager.materials["Legacy"].mat_id) == (
        4,
        "legacy",
    )
    assert (manager.materials["Steel"].mat_id, manager.materials["Steel"].guid) == (5, "guid-1")
    assert (manager.materials["Copper"].mat_id, manager.materials["Copper"].guid) == (6, "guid-2")

    mock_reader.convert_materials.return_value = {
        "Titanium": Material(name="Titanium", material_id=1, guid="guid-3")
    }
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert (manager.materials["Titanium"].mat_id, manager.materials["Titanium"].guid) == (
        7,
        "guid-3",
    )


def test_read_from_granta_mms_disambiguates_existing_name(mock_mms_client, mock_reader, caplog):
    manager = MaterialManager()
    existing = Material(name="Steel", material_id=4)
    incoming = Material(name="Steel", material_id=1, guid="guid-1")
    manager._materials = {"Steel": existing}
    mock_reader.convert_materials.return_value = {"Steel": incoming}

    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert manager.materials == {"Steel": existing, "Steel (guid-1)": incoming}
    assert existing.mat_id == 4
    assert incoming.mat_id == 5
    assert incoming.name == "Steel (guid-1)"
    assert incoming.guid == "guid-1"
    assert "Steel (guid-1)" in caplog.text


def test_read_from_granta_mms_disambiguates_duplicate_names_in_export(mock_mms_client, caplog):
    from .common import export_response_from_dict

    mock_mms_client.export_models.return_value = export_response_from_dict(
        {
            "materials": [
                {"materialName": "Steel", "materialId": "guid-1", "models": []},
                {"materialName": "Steel", "materialId": "guid-2", "models": []},
            ]
        }
    )
    manager = MaterialManager()
    existing = Material(name="Existing", material_id=4)
    manager._materials = {"Existing": existing}
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert set(manager.materials) == {"Existing", "Steel", "Steel (guid-2)"}
    assert existing.mat_id == 4
    assert manager.materials["Steel"].guid == "guid-1"
    assert manager.materials["Steel"].mat_id == 5
    assert manager.materials["Steel (guid-2)"].guid == "guid-2"
    assert manager.materials["Steel (guid-2)"].mat_id == 6
    assert "Steel (guid-2)" in caplog.text


def test_read_from_granta_mms_preserves_other_original_names(mock_mms_client):
    from .common import export_response_from_dict

    mock_mms_client.export_models.return_value = export_response_from_dict(
        {
            "materials": [
                {"materialName": "Steel", "materialId": "guid-1", "models": []},
                {"materialName": "Steel", "materialId": "guid-2", "models": []},
                {"materialName": "Steel (guid-2)", "materialId": "guid-3", "models": []},
            ]
        }
    )
    manager = MaterialManager()
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert manager.materials["Steel"].guid == "guid-1"
    assert manager.materials["Steel (guid-2) (2)"].guid == "guid-2"
    assert manager.materials["Steel (guid-2)"].guid == "guid-3"


def test_read_from_granta_mms_suffixes_preexisting_guid_name(mock_mms_client, mock_reader):
    manager = MaterialManager()
    manager._materials = {
        "Steel": Material(name="Steel", material_id=1),
        "Steel (guid-1)": Material(name="Steel (guid-1)", material_id=2),
    }
    mock_reader.convert_materials.return_value = {
        "guid-1": Material(name="Steel", material_id=1, guid="guid-1")
    }
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert manager.materials["Steel (guid-1) (2)"].guid == "guid-1"
    assert manager.materials["Steel (guid-1) (2)"].mat_id == 3


def test_read_from_granta_mms_warns_about_partial_export(mock_mms_client, caplog):
    from .common import export_response_from_dict

    mock_mms_client.export_models.return_value = export_response_from_dict(
        {
            "issues": {"missingRecordHistoryGuids": ["missing-guid"]},
            "materials": [{"materialName": "Steel", "materialId": "guid-1", "models": []}],
        }
    )
    manager = MaterialManager()
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert manager.materials["Steel"].guid == "guid-1"
    assert "missing-guid" in caplog.text


@pytest.mark.parametrize("existing_id", ["1", "001", " +1 ", "-1"])
def test_read_from_granta_mms_reserves_numeric_string_ids(
    mock_mms_client, mock_reader, existing_id
):
    manager = MaterialManager()
    manager._materials = {"Existing": Material(name="Existing", material_id=existing_id)}
    mock_reader.convert_materials.return_value = {
        "guid-1": Material(name="Steel", material_id=1, guid="guid-1")
    }
    manager.read_from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )
    assert manager.materials["Steel"].mat_id == max(0, int(existing_id)) + 1


def test_read_from_granta_mms_propagates_export_error(mock_mms_client, mock_reader):
    from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError

    mock_mms_client.export_models.side_effect = GrantaMIError("export failed")

    manager = MaterialManager()
    with pytest.raises(GrantaMIError, match="export failed"):
        manager.read_from_granta_mms(
            connection=ConnectedMaterials.on_premises("https://mi.example.com"),
            database_key=DATABASE_KEY,
            record_history_guids=RECORD_GUID,
        )


def test_from_granta_mms_accepts_connected_materials_factory(mock_mms_client, mock_reader):
    from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials

    manager = MaterialManager.from_granta_mms(
        connection=ConnectedMaterials.on_premises("https://mi.example.com"),
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
    )

    assert "Steel" in manager.materials


def test_from_granta_mms_rejects_cloud_connection_before_connect(mock_mms_client):
    with pytest.raises(TypeError, match="on-premises connection"):
        MaterialManager.from_granta_mms(
            connection=ConnectedMaterials.production(),
            database_key=DATABASE_KEY,
            record_history_guids=RECORD_GUID,
        )
    mock_mms_client.export_models.assert_not_called()
