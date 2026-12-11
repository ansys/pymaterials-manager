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

from ansys.grantami.integrationcore_openapi.material_models.models import Error, ErrorResponse
from ansys.openapi.common import Unset
import pytest

from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials
from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi.granta_mms_client import GrantaMmsClient

from .common import minimal_export

BASE_URL = "https://grantamaterials.ansys.com"
DATABASE_KEY = "MI_JAHM"
RECORD_GUID = "4de6160b-5026-4076-81b7-98edf44c68de"

_CONNECT_PATH = (
    "ansys.materials.manager.integrations.granta_mi.granta_mms_client."
    "GrantaMmsClient._connect_via_connection"
)


@pytest.fixture
def mock_mms_api():
    mock_api = MagicMock()
    mock_client = MagicMock()
    mock_client.rest_client.close = MagicMock()
    with patch(_CONNECT_PATH, return_value=(mock_api, mock_client)) as mock_connect:
        yield mock_api, mock_client, mock_connect


def test_export_models_posts_with_database_key_and_guid(mock_mms_api):
    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = minimal_export()

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    client.export_models(
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
        package_name="Workbench",
        unit_system="SI (Consistent)",
    )

    call = mock_api.v1_models_export_post.call_args
    assert call.kwargs["mms_package"] == "Workbench"
    body = call.kwargs["body"]
    assert body.database_key == DATABASE_KEY
    assert body.record_history_guids == [RECORD_GUID]
    assert body.unit_system == "SI (Consistent)"


def test_export_models_accepts_multiple_guids(mock_mms_api):
    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = minimal_export()
    guids = [RECORD_GUID, "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"]

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    client.export_models(database_key=DATABASE_KEY, record_history_guids=guids)

    body = mock_api.v1_models_export_post.call_args.kwargs["body"]
    assert body.record_history_guids == guids
    assert mock_api.v1_models_export_post.call_args.kwargs["mms_package"] == "ALL"


def test_export_models_can_request_unrestricted_models(mock_mms_api):
    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = minimal_export()

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    client.export_models(
        database_key=DATABASE_KEY, record_history_guids=RECORD_GUID, package_name=None
    )

    assert mock_api.v1_models_export_post.call_args.kwargs["mms_package"] is None


def test_export_models_raises_when_no_guids(mock_mms_api):
    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    with pytest.raises(ValueError, match="record_history_guid"):
        client.export_models(database_key=DATABASE_KEY, record_history_guids=[])


def test_export_models_raises_granta_mi_error_on_error_response(mock_mms_api):
    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = ErrorResponse(
        error=Error(code="export_failed", message="Export failed"),
    )

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    with pytest.raises(GrantaMIError, match="export failed"):
        client.export_models(database_key=DATABASE_KEY, record_history_guids=RECORD_GUID)


def test_export_models_omits_unset_optional_fields(mock_mms_api):
    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = minimal_export()

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    client.export_models(database_key=DATABASE_KEY, record_history_guids=RECORD_GUID)

    body = mock_api.v1_models_export_post.call_args.kwargs["body"]
    assert body.unit_system is Unset
    assert body.mmd_ids is Unset


def test_context_manager_closes_client(mock_mms_api):
    mock_api, mock_client, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = minimal_export()
    with GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com")) as client:
        client.export_models(database_key=DATABASE_KEY, record_history_guids=RECORD_GUID)
    mock_client.rest_client.close.assert_called_once()


def test_export_models_forwards_optional_filters(mock_mms_api):
    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = minimal_export()

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    client.export_models(
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_GUID,
        mmd_ids=["density"],
        use_absolute_units=True,
    )

    body = mock_api.v1_models_export_post.call_args.kwargs["body"]
    assert body.mmd_ids == ["density"]
    assert body.use_absolute_units is True


def test_export_models_api_exception_raises_granta_mi_error(mock_mms_api):
    from ansys.openapi.common import ApiException

    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.side_effect = ApiException(status_code=500, reason_phrase="fail")

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    with pytest.raises(GrantaMIError):
        client.export_models(database_key=DATABASE_KEY, record_history_guids=RECORD_GUID)


def test_export_models_unexpected_response_raises_granta_mi_error(mock_mms_api):
    mock_api, _, _ = mock_mms_api
    mock_api.v1_models_export_post.return_value = object()

    client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
    with pytest.raises(GrantaMIError, match="unexpected export response"):
        client.export_models(database_key=DATABASE_KEY, record_history_guids=RECORD_GUID)


def test_connect_passes_on_premises_connection():
    connection = ConnectedMaterials.on_premises("https://mi.example.com")
    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_mms_client.connect_service_api",
        return_value=(MagicMock(), MagicMock()),
    ) as mock_connect:
        client = GrantaMmsClient(connection)
        client._ensure_connected()

    assert mock_connect.call_args.args[0] is connection


def test_connect_failure_raises_granta_mi_error():
    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_mms_client.connect_service_api",
        side_effect=GrantaMIError("Authentication failed: no token"),
    ):
        client = GrantaMmsClient(ConnectedMaterials.on_premises("https://mi.example.com"))
        with pytest.raises(GrantaMIError, match="Authentication failed"):
            client.export_models(database_key=DATABASE_KEY, record_history_guids=RECORD_GUID)


def test_custom_mms_api_url_is_passed_to_connect():
    custom_url = "https://proxy.example.com/custom/mms"
    mock_api = MagicMock()
    mock_api.v1_models_export_post.return_value = minimal_export()
    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_mms_client.connect_service_api",
        return_value=(mock_api, MagicMock()),
    ) as mock_connect:
        client = GrantaMmsClient(
            ConnectedMaterials.on_premises("https://mi.example.com"), mms_api_url=custom_url
        )
        client.export_models(database_key=DATABASE_KEY, record_history_guids=RECORD_GUID)

    assert mock_connect.call_args.args[1] == custom_url
