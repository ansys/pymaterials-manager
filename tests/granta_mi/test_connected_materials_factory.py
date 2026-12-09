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
    CloudConnection,
    ConnectedMaterials,
    OnPremisesConnection,
)
from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi._grantami_auth import (
    AnsysIDPreview,
    AnsysIDProduction,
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


def test_preview_factory_sets_base_url():
    assert ConnectedMaterials.preview().base_url == "https://test-grantami.awsansys7np.onscale.com"


def test_dev_factory_is_not_available():
    assert not hasattr(ConnectedMaterials, "dev")


def test_on_premises_normalises_trailing_slash():
    assert (
        ConnectedMaterials.on_premises("https://grantami.example.com/").base_url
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


@pytest.mark.parametrize("cloud", [ConnectedMaterials.production, ConnectedMaterials.preview])
def test_cloud_picker_uses_cloud_routes(cloud, mock_picker_connect):
    from datetime import datetime

    from ansys.grantami.integrationcore_openapi.integration.models import Session

    api, _ = mock_picker_connect
    api.sessions_post.return_value = Session(
        id="session-123", name="test", expires_at=datetime(2099, 1, 1, tzinfo=UTC)
    )
    connection = cloud()
    with connection.picker().connect() as client:
        assert client._integration_api_url == f"{connection.base_url}/is/api/v1"
        assert client.selection_url == (
            f"{connection.base_url}/grantami/#/connected-materials?sessionId=session-123"
        )
    api.sessions_uid_delete.assert_called_once_with(uid="session-123")


def test_cloud_connections_only_offer_picker():
    for connection in (ConnectedMaterials.production(), ConnectedMaterials.preview()):
        assert isinstance(connection, CloudConnection)
        assert not hasattr(connection, "mms")
        assert not hasattr(connection, "with_credentials")
    assert ConnectedMaterials.preview()._oidc_preset is AnsysIDPreview
    assert not hasattr(ConnectedMaterials, "test")
    assert not hasattr(ConnectedMaterials, "at")


def test_custom_deployment_requires_auth_before_connect():
    builder = ConnectedMaterials.on_premises("https://grantami.example.com").picker()
    with pytest.raises(GrantaMIError, match="Authentication is not configured"):
        builder.connect()


def test_custom_deployment_with_oidc_connects(mock_mms_connect):
    connection = ConnectedMaterials.on_premises("https://grantami.example.com")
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


def test_session_configuration_is_forwarded_to_service_connect():
    from ansys.openapi.common import SessionConfiguration

    from ansys.materials.manager.integrations.granta_mi.granta_session_client import (
        GrantaPickerClient,
    )

    session = SessionConfiguration(request_timeout=45, verify_ssl=False)
    connection = OnPremisesConnection("https://grantami.example.com", session_configuration=session)
    connection._configured = True
    client = GrantaPickerClient(connection)
    with patch(_CONNECT_SERVICE_PICKER) as mock_connect:
        mock_connect.return_value = (MagicMock(), MagicMock())
        client._ensure_connected()
    assert mock_connect.call_args.kwargs["session_configuration"] is None
    assert mock_connect.call_args.args[0].session_configuration.request_timeout == 45
    assert mock_connect.call_args.args[0].session_configuration.verify_ssl is False


def test_direct_mms_rejects_cloud_connection():
    from ansys.materials.manager.integrations.granta_mi import GrantaMmsClient

    with pytest.raises(TypeError, match="on-premises connection"):
        GrantaMmsClient(ConnectedMaterials.production())


@pytest.mark.parametrize("cloud", [ConnectedMaterials.production, ConnectedMaterials.preview])
def test_cloud_url_cannot_be_used_as_on_premises(cloud):
    with pytest.raises(ValueError, match="hosted cloud URL"):
        ConnectedMaterials.on_premises(cloud().base_url.upper() + "/")


@pytest.mark.parametrize(
    ("cloud", "oidc"),
    [
        (ConnectedMaterials.production, AnsysIDProduction),
        (ConnectedMaterials.preview, AnsysIDPreview),
    ],
)
def test_cloud_authentication_uses_and_reuses_preset(cloud, oidc):
    from ansys.materials.manager.integrations.granta_mi._grantami_connect import (
        _ensure_connection_authenticated,
    )

    connection = cloud()
    session = MagicMock()
    with patch(
        "ansys.materials.manager.integrations.granta_mi._grantami_connect.ApiClientFactory"
    ) as factory_class:
        factory = factory_class.return_value
        factory._session = session
        for _ in range(2):
            _ensure_connection_authenticated(
                connection, "https://example.com/is/api/v1", connection.session_configuration, 30
            )
    factory.with_oidc.assert_called_once_with(oidc_configuration=oidc)
    factory.with_oidc.return_value.authorize.assert_called_once_with(login_timeout=30)
    assert connection._factory._session is session
