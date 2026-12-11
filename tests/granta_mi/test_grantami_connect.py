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

from ansys.openapi.common import ApiClientFactory, ApiException, SessionConfiguration
import pytest

from ansys.materials.manager.integrations.granta_mi import GrantaMmsClient, GrantaPickerClient
from ansys.materials.manager.integrations.granta_mi._connection import ConnectedMaterials
from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi._grantami_auth import AnsysIDProduction
from ansys.materials.manager.integrations.granta_mi._grantami_connect import (
    connect_grantami_api,
    prepare_session_configuration,
)


def test_prepare_session_configuration_sets_user_agent():
    session = prepare_session_configuration()
    assert "ansys-materials-manager" in session.headers["User-Agent"]


@pytest.mark.parametrize("service", ["picker", "mms", "cloud"])
def test_connection_settings_configure_service_transport(service):
    session = SessionConfiguration(
        verify_ssl=False,
        request_timeout=45,
        headers={"X-Test": "configured"},
        proxies={"https": "http://proxy.example.com"},
    )
    if service == "cloud":
        connection = ConnectedMaterials.production(session_configuration=session)
    else:
        connection = ConnectedMaterials.on_premises(
            "https://mi.example.com", session_configuration=session
        )
        connection._configured = True
    client = connection.mms().connect() if service == "mms" else GrantaPickerClient(connection)

    with (
        patch.object(ApiClientFactory, "with_oidc", return_value=MagicMock()),
        patch(
            "ansys.materials.manager.integrations.granta_mi._grantami_connect._verify_api_reachable"
        ),
    ):
        _, api_client = client._connect_via_connection()

    assert api_client.rest_client is connection._factory._session
    assert api_client.configuration is connection.session_configuration
    assert api_client.rest_client.verify is False
    assert api_client.rest_client.headers["X-Test"] == "configured"
    assert api_client.rest_client.proxies["https"] == "http://proxy.example.com"
    assert api_client.rest_client.get_adapter("https://").timeout == 45
    assert api_client.configuration.request_timeout == 45


@pytest.mark.parametrize("client_class", [GrantaPickerClient, GrantaMmsClient])
def test_service_clients_reject_per_client_session_settings(client_class):
    connection = ConnectedMaterials.on_premises("https://mi.example.com")
    with pytest.raises(TypeError, match="session_configuration"):
        client_class(connection, session_configuration=SessionConfiguration())


def test_connect_grantami_api_returns_api_and_client():
    mock_api_client = MagicMock()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_api_client.rest_client.head.return_value = mock_response
    with (
        patch.object(ApiClientFactory, "__init__", return_value=None),
        patch.object(ApiClientFactory, "with_oidc", return_value=MagicMock()) as mock_with_oidc,
    ):
        mock_with_oidc.return_value.authorize.return_value.connect.return_value = mock_api_client

        api, client = connect_grantami_api(
            "https://example.com/api",
            MagicMock(),
            AnsysIDProduction,
            lambda c: "api-wrapper",
        )

    assert api == "api-wrapper"
    assert client is mock_api_client
    mock_api_client.setup_client.assert_called_once()
    mock_api_client.rest_client.head.assert_called_once_with(
        "https://example.com/api",
        timeout=mock_api_client.configuration.request_timeout,
        allow_redirects=True,
    )


def test_connect_grantami_api_auth_failure_raises_granta_mi_error():
    with (
        patch.object(ApiClientFactory, "__init__", return_value=None),
        patch.object(ApiClientFactory, "with_oidc", side_effect=ValueError("bad config")),
    ):
        with pytest.raises(GrantaMIError, match="Authentication failed"):
            connect_grantami_api(
                "https://example.com/api",
                MagicMock(),
                AnsysIDProduction,
                lambda c: c,
            )


def test_connect_grantami_api_unreachable_raises_granta_mi_error():
    mock_api_client = MagicMock()
    mock_api_client.rest_client.head.side_effect = ConnectionError("connection refused")
    with (
        patch.object(ApiClientFactory, "__init__", return_value=None),
        patch.object(ApiClientFactory, "with_oidc", return_value=MagicMock()) as mock_with_oidc,
    ):
        mock_with_oidc.return_value.authorize.return_value.connect.return_value = mock_api_client

        with pytest.raises(GrantaMIError, match="Could not reach Granta MI API"):
            connect_grantami_api(
                "https://example.com/api",
                MagicMock(),
                AnsysIDProduction,
                lambda c: c,
            )

    mock_api_client.rest_client.close.assert_called_once()


def test_connect_grantami_api_server_error_raises_granta_mi_error_with_status_code():
    mock_api_client = MagicMock()
    mock_response = MagicMock()
    mock_response.status_code = 503
    mock_api_client.rest_client.head.return_value = mock_response
    with (
        patch.object(ApiClientFactory, "__init__", return_value=None),
        patch.object(ApiClientFactory, "with_oidc", return_value=MagicMock()) as mock_with_oidc,
    ):
        mock_with_oidc.return_value.authorize.return_value.connect.return_value = mock_api_client

        with pytest.raises(GrantaMIError, match="returned HTTP 503") as exc_info:
            connect_grantami_api(
                "https://example.com/api",
                MagicMock(),
                AnsysIDProduction,
                lambda c: c,
            )

    assert exc_info.value.status_code == 503
    mock_api_client.rest_client.close.assert_called_once()


def test_granta_mi_error_from_api_exception_preserves_status_code():
    exc = GrantaMIError.from_api_exception(ApiException(status_code=404, reason_phrase="not found"))
    assert exc.status_code == 404
