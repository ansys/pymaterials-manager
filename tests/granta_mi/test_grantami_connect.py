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

from ansys.openapi.common import ApiClientFactory, ApiException
import pytest

from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi._grantami_auth import AnsysIDProduction
from ansys.materials.manager.integrations.granta_mi._grantami_connect import (
    connect_grantami_api,
    prepare_session_configuration,
)


def test_prepare_session_configuration_sets_user_agent():
    session = prepare_session_configuration()
    assert "ansys-materials-manager" in session.headers["User-Agent"]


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
