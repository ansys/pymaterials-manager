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

from datetime import UTC, datetime
import json
from unittest.mock import MagicMock, patch

from ansys.grantami.integrationcore_openapi.integration import DefaultApi
import ansys.grantami.integrationcore_openapi.integration.models as integration_models
from ansys.grantami.integrationcore_openapi.integration.models import (
    HttpError,
    HttpErrorError,
    SequencedData,
    Session,
)
from ansys.openapi.common import ApiClient, ApiException, SessionConfiguration, Unset
import pytest
import requests

from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials
from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi.granta_session_client import GrantaPickerClient

from .common import minimal_json

BASE_URL = "https://grantamaterials.ansys.com"


def _session(session_id: str = "session-001") -> Session:
    return Session(
        id=session_id,
        name="PyMaterials Manager",
        expires_at=datetime(2099, 1, 1, tzinfo=UTC),
    )


def test_create_session_posts_and_stores_id(mock_api_client):
    """create_session should call the API and store the returned session ID."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-001")

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    assert client._session_id == "session-001"
    mock_api.sessions_post.assert_called_once()


def test_create_session_raises_on_missing_id(mock_api_client):
    """create_session should raise GrantaMIError when the response lacks 'id'."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = Session(
        id="",
        name="test",
        expires_at=datetime(2099, 1, 1, tzinfo=UTC),
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    with pytest.raises(GrantaMIError):
        client.create_session()


def test_create_session_raises_if_session_already_exists(mock_api_client):
    """create_session should raise ValueError if called twice on the same client."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-dup")

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    with pytest.raises(ValueError, match="session already exists"):
        client.create_session()


def test_selection_url_contains_session_id(mock_api_client):
    """selection_url should embed the session ID and the base URL."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("my-session-xyz")

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    url = client.selection_url
    assert url == f"{BASE_URL}/grantami/#/connected-materials?sessionId=my-session-xyz"


def test_selection_url_raises_without_session(mock_api_client):
    """selection_url should raise ValueError before create_session is called."""
    client = GrantaPickerClient(ConnectedMaterials.production())
    with pytest.raises(ValueError, match="Session has not been initialized"):
        _ = client.selection_url


def test_custom_selection_path(mock_api_client):
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-abc")

    client = GrantaPickerClient(ConnectedMaterials.production(), selection_path="/custom/picker")
    client.create_session()

    assert client.selection_url == f"{BASE_URL}/custom/picker?sessionId=session-abc"


def test_custom_integration_api_url():
    custom_url = "https://proxy.example.com/integration-service/api/v1"
    mock_api = MagicMock()
    mock_client = MagicMock()
    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_session_client.connect_service_api",
        return_value=(mock_api, mock_client),
    ) as mock_connect:
        client = GrantaPickerClient(ConnectedMaterials.production(), integration_api_url=custom_url)
        client.create_session()

    assert mock_connect.call_args.args[1] == custom_url


def test_fetch_data_returns_model_export_response(mock_api_client):
    """fetch_data should return a ModelExportResponse when the server responds with data."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-003")
    inner = minimal_json(name="Steel", models=[])
    mock_api._sessions_uid_data_get_with_http_info.return_value = SequencedData(
        id=1, value=json.dumps(inner)
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()
    result = client.fetch_data()

    assert result.materials is not Unset
    assert len(result.materials) == 1
    assert result.materials[0].material_name == "Steel"


def test_fetch_data_raises_without_session(mock_api_client):
    """fetch_data should raise ValueError when no session has been created."""
    client = GrantaPickerClient(ConnectedMaterials.production())
    with pytest.raises(ValueError, match="Session has not been initialized"):
        client.fetch_data()


def test_fetch_data_polls_on_204_then_returns_data(mock_api_client):
    """fetch_data should re-issue the GET on 204 and return data when 200 arrives."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-poll")
    inner = minimal_json(models=[])
    mock_api._sessions_uid_data_get_with_http_info.side_effect = [
        None,
        SequencedData(id=1, value=json.dumps(inner)),
    ]

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()
    result = client.fetch_data(timeout=300.0)

    assert result.materials is not Unset
    assert mock_api._sessions_uid_data_get_with_http_info.call_count == 2
    for call in mock_api._sessions_uid_data_get_with_http_info.call_args_list:
        assert 0 < call.kwargs["_request_timeout"] <= 60.0
        assert call.kwargs["_return_http_data_only"] is True


def test_fetch_data_raises_granta_mi_error_on_timeout(mock_api_client):
    """fetch_data should raise GrantaMIError immediately when timeout is already expired."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-timeout")

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    with pytest.raises(GrantaMIError, match="Timed out"):
        client.fetch_data(timeout=0.0)


def test_fetch_data_polls_then_times_out(mock_api_client):
    """fetch_data should raise GrantaMIError after exhausting all polls within the timeout."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-poll-to")
    mock_api._sessions_uid_data_get_with_http_info.return_value = None

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    _times = iter([0.0, 0.0, 999.0])
    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_session_client.time.monotonic",
        side_effect=_times,
    ):
        with pytest.raises(GrantaMIError, match="Timed out"):
            client.fetch_data(timeout=1.0)


@pytest.mark.parametrize(("timeout", "expected"), [(300.0, 60.0), (0.25, 0.25)])
def test_poll_timeout_reaches_http_transport(timeout, expected):
    connection = ConnectedMaterials.on_premises("https://mi.example.com")
    session = connection._factory._session
    config = SessionConfiguration(request_timeout=31)
    api_client = ApiClient(session, "https://mi.example.com/api", config)
    api_client.setup_client(integration_models)
    client = GrantaPickerClient(connection)
    client._api_client = api_client
    client._api = DefaultApi(api_client)
    client._session_id = "session-001"

    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps({"id": 1, "value": json.dumps(minimal_json())}).encode()
    with (
        patch.object(session, "get", return_value=response) as get,
        patch(
            "ansys.materials.manager.integrations.granta_mi.granta_session_client.time.monotonic",
            return_value=0.0,
        ),
    ):
        client.fetch_data(timeout=timeout)

    assert get.call_args.kwargs["timeout"] == expected
    assert config.request_timeout == 31


@pytest.mark.parametrize(
    ("now", "message"), [(0.5, "polling request timed out"), (1.0, "Timed out after")]
)
def test_poll_timeout_reports_network_or_selection_deadline(mock_api_client, now, message):
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session()
    mock_api._sessions_uid_data_get_with_http_info.side_effect = requests.Timeout("read timed out")
    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_session_client.time.monotonic",
        side_effect=[0.0, 0.0, now],
    ):
        with pytest.raises(GrantaMIError, match=message):
            client.fetch_data(timeout=1.0)


def test_fetch_data_api_exception_on_read_timeout_raises_granta_mi_error(mock_api_client):
    """fetch_data should convert read-timeout ApiException into GrantaMIError."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-rt")
    mock_api._sessions_uid_data_get_with_http_info.side_effect = ApiException(
        status_code=408, reason_phrase="timed out"
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    with pytest.raises(GrantaMIError, match="Timed out"):
        client.fetch_data(timeout=60.0)


def test_fetch_data_malformed_json_raises_granta_mi_error(mock_api_client):
    """fetch_data should convert invalid JSON in the value field into GrantaMIError."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-json")
    mock_api._sessions_uid_data_get_with_http_info.return_value = SequencedData(
        id=1, value="not valid json {{{{"
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    with pytest.raises(GrantaMIError, match="could not be parsed as JSON"):
        client.fetch_data(timeout=60.0)


def test_delete_session_calls_delete_and_clears_id(mock_api_client):
    """delete_session should call DELETE and clear the stored session ID."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-004")
    mock_api.sessions_uid_delete.return_value = None

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()
    client.delete_session()

    assert client._session_id is None
    mock_api.sessions_uid_delete.assert_called_once_with(uid="session-004")


def test_context_manager_creates_and_deletes_session(mock_api_client):
    """__enter__ should call create_session; __exit__ should call delete_session."""
    mock_api, mock_client, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-005")
    mock_api.sessions_uid_delete.return_value = None

    with GrantaPickerClient(ConnectedMaterials.production()) as client:
        assert client._session_id == "session-005"

    assert client._session_id is None
    mock_client.rest_client.close.assert_called()


def test_context_manager_raises_when_session_creation_fails(mock_api_client):
    """Context manager should propagate exceptions raised during session creation."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.side_effect = ApiException(
        status_code=500, reason_phrase="network error"
    )

    with pytest.raises(GrantaMIError):
        with GrantaPickerClient(ConnectedMaterials.production()):
            pass  # pragma: no cover


def test_context_manager_closes_client_when_enter_raises(mock_api_client):
    """__enter__ should close the HTTP client even when create_session raises."""
    mock_api, mock_client, mock_connect = mock_api_client
    mock_api.sessions_post.side_effect = ApiException(
        status_code=500, reason_phrase="create failed"
    )

    client = GrantaPickerClient.__new__(GrantaPickerClient)
    client._base_url = BASE_URL
    client._session_id = None
    client._package_name = None
    client._oidc_config = MagicMock()
    client._connect = mock_connect
    client._api = mock_api
    client._api_client = mock_client

    with pytest.raises(GrantaMIError):
        client.__enter__()

    mock_client.rest_client.close.assert_called()


def test_context_manager_closes_client_when_delete_raises(mock_api_client):
    """__exit__ should close the HTTP client even if delete_session raises."""
    mock_api, mock_client, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-err")
    mock_api.sessions_uid_delete.side_effect = ApiException(
        status_code=500, reason_phrase="delete failed"
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    with pytest.raises(GrantaMIError):
        client.__exit__(None, None, None)

    mock_client.rest_client.close.assert_called()
    assert client._session_id == "session-err"


def test_delete_session_retains_id_when_server_returns_error(mock_api_client):
    """delete_session should keep _session_id when the server request fails."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-del-err")
    mock_api.sessions_uid_delete.side_effect = ApiException(
        status_code=500, reason_phrase="server error"
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    with pytest.raises(GrantaMIError) as exc_info:
        client.delete_session()

    assert exc_info.value.status_code == 500
    assert client._session_id == "session-del-err"


def test_create_session_without_package_omits_package_name(mock_api_client):
    """GrantaPickerClient with no package_name should not set packageName in session settings."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-no-pkg")

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()

    body = mock_api.sessions_post.call_args.kwargs["body"]
    assert body.settings.package_name is Unset


def test_create_session_with_package_includes_package_name(mock_api_client):
    """GrantaPickerClient with package_name should include packageName in the payload."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-pkg")

    client = GrantaPickerClient(ConnectedMaterials.production(), package_name="Workbench")
    client.create_session()

    body = mock_api.sessions_post.call_args.kwargs["body"]
    assert body.settings.package_name == "Workbench"


def test_context_manager_uses_instance_package_name(mock_api_client):
    """The context manager should forward the instance package_name in the session payload."""
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-cm-pkg")
    mock_api.sessions_uid_delete.return_value = None

    with GrantaPickerClient(ConnectedMaterials.production(), package_name="Workbench"):
        pass

    body = mock_api.sessions_post.call_args.kwargs["body"]
    assert body.settings.package_name == "Workbench"


def test_connect_passes_cloud_connection():
    """The service receives the connection carrying the cloud OIDC preset."""
    from ansys.materials.manager.integrations.granta_mi._grantami_auth import AnsysIDProduction

    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_session_client.connect_service_api",
        return_value=(MagicMock(), MagicMock()),
    ) as mock_connect:
        client = GrantaPickerClient(ConnectedMaterials.production())
        client.create_session()
    assert mock_connect.call_args.args[0]._oidc_preset is AnsysIDProduction


def test_connect_failure_raises_granta_mi_error():
    """_connect should raise GrantaMIError when OIDC authorization fails."""
    with patch(
        "ansys.materials.manager.integrations.granta_mi.granta_session_client.connect_service_api",
        side_effect=GrantaMIError("Authentication failed: no token"),
    ):
        client = GrantaPickerClient(ConnectedMaterials.production())
        with pytest.raises(GrantaMIError, match="Authentication failed"):
            client.create_session()


def test_create_session_http_error_raises_granta_mi_error(mock_api_client):
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = HttpError(
        error=HttpErrorError(code="500", message="create failed")
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    with pytest.raises(GrantaMIError, match="Integration Service returned an error"):
        client.create_session()


def test_fetch_data_http_error_raises_granta_mi_error(mock_api_client):
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-http")
    mock_api._sessions_uid_data_get_with_http_info.return_value = HttpError(
        error=HttpErrorError(code="500", message="poll failed")
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()
    with pytest.raises(GrantaMIError, match="Integration Service returned an error"):
        client.fetch_data(timeout=60.0)


def test_fetch_data_non_sequenced_data_raises_granta_mi_error(mock_api_client):
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-bad-type")
    mock_api._sessions_uid_data_get_with_http_info.return_value = Session(
        id="ignored",
        name="bad",
        expires_at=datetime(2099, 1, 1, tzinfo=UTC),
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()
    with pytest.raises(GrantaMIError, match="could not be interpreted as session data"):
        client.fetch_data(timeout=60.0)


def test_delete_session_without_session_raises_value_error(mock_api_client):
    client = GrantaPickerClient(ConnectedMaterials.production())
    with pytest.raises(ValueError, match="Session has not been initialized"):
        client.delete_session()


def test_delete_session_http_error_raises_granta_mi_error(mock_api_client):
    mock_api, _, _ = mock_api_client
    mock_api.sessions_post.return_value = _session("session-del-http")
    mock_api.sessions_uid_delete.return_value = HttpError(
        error=HttpErrorError(code="500", message="delete failed")
    )

    client = GrantaPickerClient(ConnectedMaterials.production())
    client.create_session()
    with pytest.raises(GrantaMIError, match="Integration Service returned an error"):
        client.delete_session()

    assert client._session_id == "session-del-http"
