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
from ansys.materials.manager.models import Density, IndependentParameter, TabularQuantity
from ansys.materials.manager.models.material import Material

GRANTA_MI_URL = "https://grantamaterials.ansys.com"

_RAW_EXPORT = MagicMock()
_MATERIAL_DICT = {"Steel": Material(name="Steel", material_id="mat-1")}

_READER_PATH = (
    "ansys.materials.manager.integrations.granta_mi.granta_material_reader.GrantaMaterialReader"
)
_SESSION_CLIENT_PATH = (
    "ansys.materials.manager.integrations.granta_mi.granta_session_client.GrantaPickerClient"
)


@pytest.fixture
def mock_reader():
    """Stub GrantaMaterialReader so no real JSON parsing occurs."""
    mock_cls = MagicMock()
    mock_instance = MagicMock()
    mock_cls.return_value = mock_instance
    mock_instance.convert_materials.return_value = _MATERIAL_DICT
    with patch(_READER_PATH, mock_cls):
        yield mock_instance


@pytest.fixture
def mock_session_client():
    """Stub GrantaPickerClient so no real OIDC or HTTP calls are made."""
    mock_instance = MagicMock()
    mock_instance.selection_url = (
        f"{GRANTA_MI_URL}/grantami/#/granta-material-picker?sessionId=test"
    )
    mock_instance.fetch_data.return_value = _RAW_EXPORT
    with patch(_SESSION_CLIENT_PATH) as mock_cls:
        mock_cls.return_value.__enter__.return_value = mock_instance
        mock_cls.return_value.__exit__.return_value = None
        yield mock_instance


def test_from_granta_material_picker_returns_material_manager(mock_session_client, mock_reader):
    """from_granta_material_picker should return a MaterialManager instance."""
    with patch("webbrowser.open"):
        manager = MaterialManager.from_granta_material_picker(
            connection=ConnectedMaterials.production()
        )

    assert isinstance(manager, MaterialManager)
    mock_session_client.fetch_data.assert_called_once_with()


@pytest.mark.parametrize("create_manager", [True, False])
def test_on_premises_picker_selection_timeout(mock_session_client, mock_reader, create_manager):
    connection = ConnectedMaterials.on_premises("https://mi.example.com")
    with patch("webbrowser.open"):
        if create_manager:
            manager = MaterialManager.from_granta_material_picker(
                connection=connection, selection_timeout=600
            )
        else:
            manager = MaterialManager()
            manager.read_from_granta_material_picker(connection=connection, selection_timeout=600)

    mock_session_client.fetch_data.assert_called_once_with(timeout=600)
    assert "Steel" in manager.materials


def test_on_premises_picker_default_selection_timeout(mock_session_client, mock_reader):
    with patch("webbrowser.open"):
        MaterialManager.from_granta_material_picker(
            connection=ConnectedMaterials.on_premises("https://mi.example.com")
        )
    mock_session_client.fetch_data.assert_called_once_with()


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_on_premises_picker_rejects_invalid_selection_timeout(mock_session_client, timeout):
    with pytest.raises(ValueError, match="selection_timeout must be positive and finite"):
        MaterialManager.from_granta_material_picker(
            connection=ConnectedMaterials.on_premises("https://mi.example.com"),
            selection_timeout=timeout,
        )
    mock_session_client.fetch_data.assert_not_called()


def test_cloud_picker_rejects_custom_selection_timeout(mock_session_client):
    with pytest.raises(ValueError, match="selection_timeout is only supported for on-premises"):
        MaterialManager.from_granta_material_picker(
            connection=ConnectedMaterials.production(), selection_timeout=600
        )
    mock_session_client.fetch_data.assert_not_called()


def test_from_granta_material_picker_populates_materials(mock_session_client, mock_reader):
    """from_granta_material_picker should populate the manager's material library."""
    with patch("webbrowser.open"):
        manager = MaterialManager.from_granta_material_picker(
            connection=ConnectedMaterials.production()
        )

    assert "Steel" in manager.materials


def test_from_granta_material_picker_opens_browser(mock_session_client, mock_reader):
    """from_granta_material_picker should open the browser with the base server URL."""
    with patch("webbrowser.open") as mock_browser:
        MaterialManager.from_granta_material_picker(connection=ConnectedMaterials.production())

    mock_browser.assert_called_once()
    url = mock_browser.call_args.args[0]
    assert url == mock_session_client.selection_url
    assert GRANTA_MI_URL in url


def test_read_from_granta_material_picker_adds_to_existing_library(
    mock_session_client, mock_reader
):
    """read_from_granta_material_picker should merge materials into an existing library."""
    existing = Material(name="Aluminium", material_id="al-1")
    manager = MaterialManager()
    manager._materials = {"Aluminium": existing}

    with patch("webbrowser.open"):
        manager.read_from_granta_material_picker(connection=ConnectedMaterials.production())

    assert "Aluminium" in manager.materials
    assert "Steel" in manager.materials


def test_read_from_granta_material_picker_assigns_unused_id(mock_session_client, mock_reader):
    manager = MaterialManager()
    manager._materials = {"Aluminium": Material(name="Aluminium", material_id=7)}
    mock_reader.convert_materials.return_value = {
        "Steel": Material(name="Steel", material_id=1, guid="guid-1")
    }

    with patch("webbrowser.open"):
        manager.read_from_granta_material_picker(connection=ConnectedMaterials.production())

    assert manager.materials["Steel"].mat_id == 8
    assert manager.materials["Steel"].guid == "guid-1"


def test_read_from_granta_material_picker_converts_to_manager_unit_system(
    mock_session_client, mock_reader
):
    manager = MaterialManager(unit_system=UnitSystem(system="SI"))
    mock_reader.convert_materials.return_value = {
        "guid-1": Material(
            name="Steel", models=[Density(density=Quantity(value=[7.85], units="g cm^-3"))]
        )
    }

    with patch("webbrowser.open"):
        manager.read_from_granta_material_picker(connection=ConnectedMaterials.production())

    density = manager.materials["Steel"].get_model_by_name("Density").density
    assert density.value[0] == pytest.approx(7850.0)
    assert str(density.unit) == "kg m^-3"


def test_read_from_granta_material_picker_converts_tabular_data(mock_session_client, mock_reader):
    manager = MaterialManager(unit_system=UnitSystem(system="SI"))
    mock_reader.convert_materials.return_value = {
        "guid-1": Material(
            name="Steel",
            models=[
                Density(
                    density=TabularQuantity(
                        values=Quantity(value=[7.85, 7.8], units="g cm^-3"),
                        independent_parameters=[
                            IndependentParameter(
                                name="Temperature", values=Quantity(value=[0, 100], units="C")
                            )
                        ],
                    )
                )
            ],
        )
    }

    with patch("webbrowser.open"):
        manager.read_from_granta_material_picker(connection=ConnectedMaterials.production())

    density = manager.materials["Steel"].get_model_by_name("Density").density
    assert density.values.value == pytest.approx([7850, 7800])
    assert density.independent_parameters[0].values.value == pytest.approx([273.15, 373.15])


def test_read_from_granta_material_picker_disambiguates_name(
    mock_session_client, mock_reader, caplog
):
    manager = MaterialManager()
    existing = Material(name="Steel", material_id=7)
    manager._materials = {"Steel": existing}
    mock_reader.convert_materials.return_value = {
        "guid-1": Material(name="Steel", material_id=1, guid="guid-1")
    }

    with patch("webbrowser.open"):
        manager.read_from_granta_material_picker(connection=ConnectedMaterials.production())

    assert manager.materials["Steel"] is existing
    imported = manager.materials["Steel (guid-1)"]
    assert imported.name == "Steel (guid-1)"
    assert imported.guid == "guid-1"
    assert imported.mat_id == 8
    assert "Steel (guid-1)" in caplog.text


def test_read_from_granta_material_picker_returns_none(mock_session_client, mock_reader):
    """read_from_granta_material_picker should return None (adds to library in place)."""
    manager = MaterialManager()
    with patch("webbrowser.open"):
        result = manager.read_from_granta_material_picker(
            connection=ConnectedMaterials.production()
        )

    assert result is None


def test_read_from_granta_material_picker_propagates_fetch_error(mock_session_client, mock_reader):
    from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError

    mock_session_client.fetch_data.side_effect = GrantaMIError("fetch failed")

    manager = MaterialManager()
    with patch("webbrowser.open"):
        with pytest.raises(GrantaMIError, match="fetch failed"):
            manager.read_from_granta_material_picker(connection=ConnectedMaterials.production())


def test_from_granta_material_picker_accepts_connected_materials_factory(
    mock_session_client, mock_reader
):
    from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials

    with patch("webbrowser.open"):
        manager = MaterialManager.from_granta_material_picker(
            connection=ConnectedMaterials.production(),
            package_name="Workbench",
        )

    assert "Steel" in manager.materials
