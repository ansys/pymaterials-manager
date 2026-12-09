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

"""Shared connection helpers for Granta MI REST clients."""

from __future__ import annotations

from collections.abc import Callable
from copy import copy
import logging
from types import ModuleType
from typing import TYPE_CHECKING, TypeVar

from ansys.openapi.common import (
    ApiClient,
    ApiClientFactory,
    ApiException,
    OIDCConfiguration,
    SessionConfiguration,
    generate_user_agent,
)
import requests

from ._exceptions import GrantaMIError

if TYPE_CHECKING:
    from ._connection import CloudConnection, OnPremisesConnection

_logger = logging.getLogger(__name__)

ApiClientT = TypeVar("ApiClientT")


def prepare_session_configuration(
    session_configuration: SessionConfiguration | None = None,
) -> SessionConfiguration:
    """
    Return a :class:`~ansys.openapi.common.SessionConfiguration` ready for Granta MI APIs.

    When ``session_configuration`` is ``None``, a default instance is created. A package
    ``User-Agent`` header is always applied before the configuration is passed to
    :class:`~ansys.openapi.common.ApiClientFactory`.

    Returns
    -------
    SessionConfiguration
        Session configuration with the package user agent.
    """
    from ansys.materials.manager import __version__

    if session_configuration is None:
        session_configuration = SessionConfiguration()
    session_configuration.headers["User-Agent"] = generate_user_agent(
        "ansys-materials-manager",
        __version__,
    )
    return session_configuration


def _verify_api_reachable(api_client: ApiClient, api_url: str) -> None:
    """
    Confirm the configured API base URL responds after authentication.

    Raises
    ------
    GrantaMIError
        If the API cannot be reached or returns a server error.
    """
    try:
        response = api_client.rest_client.head(
            api_url,
            timeout=api_client.configuration.request_timeout,
            allow_redirects=True,
        )
    except (requests.RequestException, OSError) as exc:
        raise GrantaMIError(f"Could not reach Granta MI API at {api_url}: {exc}") from exc

    if response.status_code >= 500:
        raise GrantaMIError(
            f"Granta MI API at {api_url} returned HTTP {response.status_code}.",
            status_code=response.status_code,
        )


def _ensure_connection_authenticated(
    connection: CloudConnection | OnPremisesConnection,
    service_api_url: str,
    session_configuration: SessionConfiguration,
    login_timeout: int,
) -> None:
    if connection._factory._configured:
        return
    if connection._oidc_preset is not None:
        factory = ApiClientFactory(service_api_url, session_configuration)
        factory.with_oidc(oidc_configuration=connection._oidc_preset).authorize(
            login_timeout=login_timeout
        )
        connection._factory._session = factory._session
        connection._factory._configured = True
        return
    raise GrantaMIError(
        "Authentication is not configured. Call with_autologon(), with_credentials(), "
        "with_anonymous(), or with_oidc() on the connection before connecting."
    )


def connect_service_api(
    connection: CloudConnection | OnPremisesConnection,
    service_api_url: str,
    models_module: ModuleType,
    api_factory: Callable[[ApiClient], ApiClientT],
    *,
    session_configuration: SessionConfiguration | None = None,
    login_timeout: int = 120,
    minimum_request_timeout: int | None = None,
) -> tuple[ApiClientT, ApiClient]:
    """
    Authenticate using a deployment connection and return a service API client.

    Parameters
    ----------
    connection : CloudConnection | OnPremisesConnection
        Configured Granta MI connection builder.
    service_api_url : str
        Service API base URL.
    models_module : ModuleType
        Generated models module passed to ``ApiClient.setup_client``.
    api_factory : Callable
        Callable that wraps the connected :class:`ApiClient` in a generated API class.
    session_configuration : SessionConfiguration | None
        Optional HTTP session settings override for the service client.
    login_timeout : int
        Seconds to wait for interactive OIDC login when a hosted OIDC preset applies.
    minimum_request_timeout : int | None
        When set, ensure the service client uses at least this request timeout in seconds.

    Returns
    -------
    tuple
        ``(api, api_client)`` where ``api`` is the generated service API instance.

    Raises
    ------
    GrantaMIError
        If authentication or client setup fails.
    """
    session_configuration = prepare_session_configuration(
        copy(session_configuration)
        if session_configuration is not None
        else copy(connection.session_configuration)
    )
    if minimum_request_timeout is not None and session_configuration.request_timeout < (
        minimum_request_timeout
    ):
        session_configuration.request_timeout = minimum_request_timeout

    try:
        _ensure_connection_authenticated(
            connection,
            service_api_url,
            session_configuration,
            login_timeout,
        )
        api_client = ApiClient(
            connection._factory._session,
            service_api_url,
            session_configuration,
        )
    except (ImportError, ValueError) as exc:
        raise GrantaMIError(f"Authentication failed: {exc}") from exc
    except ApiException as exc:
        raise GrantaMIError(str(exc), status_code=exc.status_code) from exc

    api_client.setup_client(models_module)
    try:
        _verify_api_reachable(api_client, service_api_url)
    except GrantaMIError:
        api_client.rest_client.close()
        raise
    _logger.debug("Connected to Granta MI service at %s.", service_api_url)
    return api_factory(api_client), api_client


def connect_grantami_api(
    api_url: str,
    models_module: ModuleType,
    oidc_config: OIDCConfiguration,
    api_factory: Callable[[ApiClient], ApiClientT],
    *,
    session_configuration: SessionConfiguration | None = None,
    login_timeout: int = 120,
    minimum_request_timeout: int | None = None,
) -> tuple[ApiClientT, ApiClient]:
    """
    Authenticate with OIDC and return a configured OpenAPI client pair.

    This helper creates a standalone client authenticated with explicit OIDC settings.

    Returns
    -------
    tuple
        Generated service API instance and underlying API client.

    Raises
    ------
    GrantaMIError
        If authentication or client setup fails.
    """
    session_configuration = prepare_session_configuration(session_configuration)
    if minimum_request_timeout is not None and session_configuration.request_timeout < (
        minimum_request_timeout
    ):
        session_configuration.request_timeout = minimum_request_timeout
    try:
        api_client = (
            ApiClientFactory(api_url, session_configuration)
            .with_oidc(oidc_configuration=oidc_config)
            .authorize(login_timeout=login_timeout)
            .connect()
        )
    except (ImportError, ValueError) as exc:
        raise GrantaMIError(f"Authentication failed: {exc}") from exc
    except ApiException as exc:
        raise GrantaMIError(str(exc), status_code=exc.status_code) from exc
    api_client.setup_client(models_module)
    try:
        _verify_api_reachable(api_client, api_url)
    except GrantaMIError:
        api_client.rest_client.close()
        raise
    _logger.debug("Access token acquired for %s.", api_url)
    return api_factory(api_client), api_client
