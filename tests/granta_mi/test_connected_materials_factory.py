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

from datetime import UTC
from unittest.mock import MagicMock, patch

import pytest

from ansys.materials.manager.integrations.granta_mi._connection import (
    ConnectedMaterials,
    resolve_connected_materials,
)
from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi._grantami_auth import (
    AnsysIDDevelopment,
    AnsysIDProduction,
)
from ansys.materials.manager.integrations.granta_mi.granta_session_client import GrantaPickerClient

_CONNECT_PICKER = (
    "ansys.materials.manager.integrations.granta_mi.granta_session_client."
    "GrantaPickerClient._connect"
)
_CONNECT_SERVICE_PICKER = (
    "ansys.materials.manager.integrations.granta_mi.granta_session_client.connect_service_api"
)
_CONNECT_SERVICE_MMS = (
    "ansys.materials.manager.integrations.granta_mi.granta_mms_client.connect_service_api"
)


@pytest.fixture
def mock_picker_connect():
    mock_api = MagicMock()
    mock_client = MagicMock()
    with (
        patch(_CONNECT_SERVICE_PICKER, return_value=(mock_api, mock_client)),
        patch(_CONNECT_PICKER, return_value=(mock_api, mock_client)),
    ):
        yield mock_api, mock_client


@pytest.fixture
def mock_mms_connect():
    mock_api = MagicMock()
    mock_client = MagicMock()
    with patch(_CONNECT_SERVICE_MMS, return_value=(mock_api, mock_client)):
        yield mock_api, mock_client


def test_production_factory_sets_base_url():
    assert ConnectedMaterials.production().base_url == "https://grantamaterials.ansys.com"


def test_test_factory_sets_base_url():
    assert ConnectedMaterials.test().base_url == "https://test-grantami.awsansys7np.onscale.com"


def test_at_normalises_trailing_slash():
    assert (
        ConnectedMaterials.at("https://grantami.example.com/").base_url
        == "https://grantami.example.com"
    )


def test_on_premises_uses_service_layer_and_explore_routes(mock_picker_connect, mock_mms_connect):
    from datetime import datetime

    from ansys.grantami.integrationcore_openapi.integration.models import Session

    mock_api, _ = mock_picker_connect
    mock_api.sessions_post.return_value = Session(
        id="session-123",
        name="test",
        expires_at=datetime(2099, 1, 1, tzinfo=UTC),
    )
    connection = ConnectedMaterials.on_premises("https://mi.example.com/")
    assert connection._api_url == "https://mi.example.com/mi_servicelayer/Health/v2.svc"

    picker = connection.picker().connect()
    mms = connection.mms().connect()

    assert picker.selection_url == "https://mi.example.com/grantami/#/explore?sessionId=session-123"
    assert picker._integration_api_url == (
        "https://mi.example.com/mi_servicelayer/Proxy/v1.svc/integration-service/api/v1"
    )
    assert mms._mms_api_url == "https://mi.example.com/mi_servicelayer/Proxy/v1.svc/mms"


def test_on_premises_auth_and_service_routes_are_overridable(mock_picker_connect, mock_mms_connect):
    connection = ConnectedMaterials.on_premises(
        "https://mi.example.com", auth_base_url="https://auth.example.com/service/"
    )
    assert connection._api_url == "https://auth.example.com/service/Health/v2.svc"
    picker = (
        connection.picker()
        .with_integration_api_path("/custom/integration")
        .with_selection_path("/custom/explore")
        .connect()
    )
    mms = connection.mms().with_mms_api_path("/custom/mms").connect()
    assert picker._integration_api_url == "https://mi.example.com/custom/integration"
    assert picker._selection_path == "/custom/explore"
    assert mms._mms_api_url == "https://mi.example.com/custom/mms"


def test_production_picker_connect_uses_production_oidc(mock_picker_connect):
    client = ConnectedMaterials.production().picker(package_name="Workbench").connect()
    assert client._connection._oidc_preset is AnsysIDProduction


def test_test_mms_connect_uses_development_oidc(mock_mms_connect):
    client = ConnectedMaterials.test().mms().connect()
    assert client._connection._oidc_preset is AnsysIDDevelopment


def test_custom_deployment_requires_auth_before_connect():
    builder = ConnectedMaterials.at("https://grantami.example.com").picker()
    with pytest.raises(GrantaMIError, match="Authentication is not configured"):
        builder.connect()


def test_custom_deployment_with_oidc_connects(mock_mms_connect):
    connection = ConnectedMaterials.at("https://grantami.example.com")
    connection.with_oidc(oidc_configuration=AnsysIDProduction)
    connection._configured = True
    client = connection.mms().with_mms_api_path("/custom/mms").connect()
    assert client._base_url == "https://grantami.example.com"
    assert client._mms_api_url == "https://grantami.example.com/custom/mms"


def test_picker_builder_forwards_route_overrides(mock_picker_connect):
    client = (
        ConnectedMaterials.production()
        .picker()
        .with_integration_api_url("https://proxy.example.com/integration-service/api/v1")
        .with_selection_path("/custom/picker")
        .connect()
    )
    assert client._integration_api_url == "https://proxy.example.com/integration-service/api/v1"
    assert client._selection_path == "/custom/picker"


def test_picker_connect_creates_session(mock_picker_connect):
    session_client = "ansys.materials.manager.integrations.granta_mi.granta_session_client"
    with patch(f"{session_client}.GrantaPickerClient.create_session") as mock_create_session:
        mock_create_session.return_value = None
        ConnectedMaterials.production().picker().connect()
        mock_create_session.assert_called_once()


def test_picker_connect_context_manager_does_not_create_session_twice(mock_picker_connect):
    """Factory connect() plus context manager should not call create_session twice."""
    from datetime import datetime

    from ansys.grantami.integrationcore_openapi.integration.models import Session

    mock_api, _ = mock_picker_connect
    mock_api.sessions_post.return_value = Session(
        id="session-ctx",
        name="PyMaterials Manager",
        expires_at=datetime(2099, 1, 1, tzinfo=UTC),
    )

    with ConnectedMaterials.production().picker().connect() as client:
        assert client._session_id == "session-ctx"

    mock_api.sessions_post.assert_called_once()


def test_custom_url_client_defers_auth_until_connect():
    builder = ConnectedMaterials.at("https://grantami.example.com").picker()
    with pytest.raises(GrantaMIError, match="Authentication is not configured"):
        builder.connect()


def test_direct_picker_client_defers_oidc_until_create_session():
    client = GrantaPickerClient("https://grantami.example.com")
    with pytest.raises(ValueError, match="Configure authentication"):
        client.create_session()


def test_session_configuration_is_forwarded_to_service_connect():
    from ansys.openapi.common import SessionConfiguration

    from ansys.materials.manager.integrations.granta_mi._connection import Connection
    from ansys.materials.manager.integrations.granta_mi.granta_session_client import (
        GrantaPickerClient,
    )

    session = SessionConfiguration(request_timeout=45, verify_ssl=False)
    connection = Connection("https://grantami.example.com", session)
    connection._configured = True
    client = GrantaPickerClient("https://grantami.example.com", connection=connection)
    with patch(_CONNECT_SERVICE_PICKER) as mock_connect:
        mock_connect.return_value = (MagicMock(), MagicMock())
        client._ensure_connected()
    assert mock_connect.call_args.kwargs["session_configuration"] is None
    assert mock_connect.call_args.args[0].session_configuration.request_timeout == 45
    assert mock_connect.call_args.args[0].session_configuration.verify_ssl is False


def test_resolve_connected_materials_does_not_mutate_connection():
    connection = ConnectedMaterials.production()
    resolved = resolve_connected_materials(connection=connection)

    assert resolved is connection
    assert connection._oidc_preset is AnsysIDProduction
    assert connection._login_timeout == 120


def test_resolve_connected_materials_rejects_both_url_and_connection():
    with pytest.raises(ValueError, match="not both"):
        resolve_connected_materials(
            connection=ConnectedMaterials.production(),
            granta_mi_url="https://grantami.example.com",
        )
