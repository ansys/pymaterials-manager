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

"""Granta MI REST API session client.

Manages the full session lifecycle used by the Granta Material Picker:

1. Create a session (POST).
2. Return the browser URL so the caller can open the material picker.
3. Fetch selected material data (GET – blocks until a material is selected or the session times
   out, depending on server-side configuration).
4. Delete the session (DELETE).

Authentication uses :class:`~ansys.openapi.common.OIDCConfiguration` via
``ansys-openapi-common``.

Example
-------
::

    import webbrowser
    from ansys.materials.manager.integrations.granta_mi import (
        GrantaMaterialReader, GrantaPickerClient,
    )

    with GrantaPickerClient(base_url="https://cloudserver.com") as client:
        webbrowser.open(client.selection_url)
        export_data = client.fetch_data()

    materials = GrantaMaterialReader(export_data).convert_materials()
"""

from __future__ import annotations

from copy import copy
import logging
import time
from typing import TYPE_CHECKING

from ansys.grantami.integrationcore_openapi.integration import DefaultApi
import ansys.grantami.integrationcore_openapi.integration.models as integration_models
from ansys.grantami.integrationcore_openapi.integration.models import (
    HttpError,
    Session,
    SessionRequest,
    SessionSettings,
)
from ansys.grantami.integrationcore_openapi.material_models.models import ModelExportResponse
from ansys.openapi.common import ApiException, OIDCConfiguration, SessionConfiguration, Unset

from ._exceptions import GrantaMIError
from ._grantami_auth import resolve_oidc_configuration
from ._grantami_connect import (
    connect_grantami_api,
    connect_service_api,
    prepare_session_configuration,
)
from ._grantami_deserializer import deserialize_session_data
from ._grantami_urls import (
    DEFAULT_INTEGRATION_API_PATH,
    DEFAULT_MATERIAL_PICKER_PATH,
    resolve_service_api_url,
)

if TYPE_CHECKING:
    from ._connection import Connection

_logger = logging.getLogger(__name__)

_POLL_SECONDS: int = 50
"""
Server-side long-poll duration in seconds.

Advertised to the server via ``pollSeconds`` in the session creation payload. The server holds
the GET ``/data`` connection open for up to this many seconds, then returns ``204 No Content`` if
no material has been selected yet. The client re-issues the request on each ``204`` response.
"""

_POLL_REQUEST_TIMEOUT: float = _POLL_SECONDS + 10.0
"""
Per-request HTTP timeout for the polling GET.

Slightly above ``_POLL_SECONDS`` to allow for connection overheads.
"""

_TIMEOUT_ERROR_MSG = (
    "Timed out after {timeout:.0f}s waiting for a material selection. The material picker may "
    "have been closed without making a selection, or the session timed out."
)


class GrantaPickerClient:
    """
    Client for the Granta MI Material Picker (Integration Service session lifecycle).

    Parameters
    ----------
    base_url : str
        Base URL for the REST API, e.g. ``"https://cloudserver.com"``. For hosted
        Ansys cloud deployments prefer
        :meth:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials.production`
        or :meth:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials.test`.
    package_name : str, optional
        The package name used to define which material models are exported from
        Granta MI.
    session_configuration : SessionConfiguration | None
        Optional HTTP session settings for the underlying ``requests`` session.
        When ``None``, defaults from :class:`~ansys.openapi.common.SessionConfiguration`
        are used.
    login_timeout : int
        Seconds to wait for interactive OIDC login. Defaults to ``120``.
    oidc_config : OIDCConfiguration | None
        OIDC configuration used to authenticate with the identity provider.
        When ``None`` (default), a hosted preset is resolved from ``base_url`` the first time
        the client connects. A :class:`ValueError` is raised at that point if ``base_url`` is
        not a recognized Granta MI deployment and no explicit config is supplied.
    integration_api_path : str | None
        Path to the Integration Service API root relative to ``base_url``.
        Defaults to :data:`~._grantami_urls.DEFAULT_INTEGRATION_API_PATH`.
        Ignored when ``integration_api_url`` is set.
    integration_api_url : str | None
        Full Integration Service API URL. When set, overrides ``integration_api_path``.
    selection_path : str | None
        Browser selection path relative to ``base_url``.
        Defaults to :data:`~._grantami_urls.DEFAULT_MATERIAL_PICKER_PATH`.
    connection : Connection | None
        Optional authenticated connection builder from :class:`~._connection.ConnectedMaterials`.
        When set, authentication is performed through the connection instead of ``oidc_config``.
    """

    def __init__(
        self,
        base_url: str,
        package_name: str | None = None,
        session_configuration: SessionConfiguration | None = None,
        login_timeout: int = 120,
        oidc_config: OIDCConfiguration | None = None,
        integration_api_path: str | None = None,
        integration_api_url: str | None = None,
        selection_path: str | None = None,
        connection: Connection | None = None,
    ) -> None:
        """Initialize the REST session client."""
        self._base_url = base_url.strip().rstrip("/")
        self._connection = connection
        self._oidc_config = oidc_config
        self._integration_api_url = resolve_service_api_url(
            self._base_url,
            api_path=integration_api_path,
            api_url=integration_api_url,
            default_path=DEFAULT_INTEGRATION_API_PATH,
        )
        self._selection_path = selection_path or DEFAULT_MATERIAL_PICKER_PATH
        self._session_id: str | None = None
        self._package_name = package_name
        self._session_configuration = session_configuration
        self._login_timeout = login_timeout
        self._api: DefaultApi | None = None
        self._api_client = None

    def _resolve_oidc(self) -> OIDCConfiguration:
        return resolve_oidc_configuration(self._base_url, self._oidc_config)

    def _ensure_connected(self) -> None:
        if self._api is not None:
            return
        if self._connection is not None:
            self._api, self._api_client = self._connect_via_connection()
            return
        self._api, self._api_client = self._connect(self._resolve_oidc())

    def _connect_via_connection(self) -> tuple[DefaultApi, object]:
        _logger.info(
            "Authenticating with Granta MI Integration Service at %s…", self._integration_api_url
        )
        session_configuration = (
            copy(self._session_configuration) if self._session_configuration is not None else None
        )
        if session_configuration is not None:
            session_configuration = prepare_session_configuration(session_configuration)
            if session_configuration.request_timeout < _POLL_REQUEST_TIMEOUT:
                session_configuration.request_timeout = int(_POLL_REQUEST_TIMEOUT)
        return connect_service_api(
            self._connection,
            self._integration_api_url,
            integration_models,
            DefaultApi,
            session_configuration=session_configuration,
            login_timeout=self._connection._login_timeout,
            minimum_request_timeout=int(_POLL_REQUEST_TIMEOUT),
        )

    def _connect(self, oidc_config: OIDCConfiguration) -> tuple[DefaultApi, object]:
        _logger.info(
            "Authenticating with Granta MI Integration Service at %s…", self._integration_api_url
        )
        session_configuration = prepare_session_configuration(
            copy(self._session_configuration) if self._session_configuration is not None else None
        )
        if session_configuration.request_timeout < _POLL_REQUEST_TIMEOUT:
            session_configuration.request_timeout = int(_POLL_REQUEST_TIMEOUT)
        return connect_grantami_api(
            self._integration_api_url,
            integration_models,
            oidc_config,
            DefaultApi,
            session_configuration=session_configuration,
            login_timeout=self._login_timeout,
        )

    def _set_request_timeout(self, timeout: float) -> None:
        """Update the session-level HTTP timeout used by generated API calls."""
        self._api_client.configuration.request_timeout = max(1, int(timeout))

    @staticmethod
    def _raise_on_http_error(result: Session | HttpError) -> Session:
        if isinstance(result, HttpError):
            raise GrantaMIError(
                f"The Granta MI Integration Service returned an error response: {result}"
            )
        return result

    def create_session(self, name: str = "PyMaterials Manager") -> None:
        """
        Create a new Granta MI material-picker session.

        Parameters
        ----------
        name : str, optional
            Human-readable session name displayed in the material picker. Defaults to
            "PyMaterials Manager".

        Raises
        ------
        ValueError
            If a session has already been created on this client instance.
        GrantaMIError
            If the server returns an error response.
        """
        if self._session_id is not None:
            raise ValueError(
                "A session already exists on this client. "
                "Call delete_session() first or use a new GrantaPickerClient instance."
            )
        self._ensure_connected()
        settings_kwargs: dict = {"title": name, "poll_seconds": _POLL_SECONDS}
        if self._package_name is not None:
            settings_kwargs["package_name"] = self._package_name
        else:
            settings_kwargs["package_name"] = Unset
        payload = SessionRequest(name=name, settings=SessionSettings(**settings_kwargs))
        _logger.info("Creating Granta MI session '%s'.", name)
        try:
            session = self._raise_on_http_error(self._api.sessions_post(body=payload))
        except ApiException as exc:
            raise GrantaMIError(str(exc), status_code=exc.status_code) from exc
        if not session.id:
            raise GrantaMIError(
                "Response from Granta MI Integration Service did not contain session id."
            )
        self._session_id = session.id
        _logger.info("Session created with ID: %s", self._session_id)

    @property
    def selection_url(self) -> str:
        """
        Return the URL that should be opened in the user's browser.

        Returns
        -------
        str
            Full URL for the Granta Material Picker web interface.

        Raises
        ------
        ValueError
            If the session has not been initialized.
        """
        if self._session_id is None:
            raise ValueError("Session has not been initialized.")
        return f"{self._base_url}{self._selection_path}?sessionId={self._session_id}"

    def fetch_data(self, timeout: float = 300.0) -> ModelExportResponse:
        """
        Retrieve material data for the session, polling until a selection is made.

        The server returns a 204 response while the user is browsing the material picker
        (up to ``_POLL_SECONDS`` seconds per request). This method re-issues the GET on each
        204 response until either a 200 response is received or the client-side ``timeout``
        is reached.

        Parameters
        ----------
        timeout : float
            Total time in seconds to wait for a material selection before raising
            :class:`~ansys.materials.manager.integrations.granta_mi._exceptions.GrantaMIError`.
            Defaults to 300 seconds (5 minutes).

        Returns
        -------
        ModelExportResponse
            Typed material export payload from the Material Model Service schema.

        Raises
        ------
        GrantaMIError
            If the polling loop times out without receiving a material selection, or if
            the response cannot be parsed.
        ValueError
            If the session has not been initialized.
        """
        if self._session_id is None:
            raise ValueError("Session has not been initialized.")
        _logger.info(
            "Waiting for material selection in session %s (timeout=%.0fs)...",
            self._session_id,
            timeout,
        )
        sequenced_data = self._poll_for_data(timeout)
        return deserialize_session_data(sequenced_data)

    def _poll_for_data(self, timeout: float):
        from ansys.grantami.integrationcore_openapi.integration.models import SequencedData

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise GrantaMIError(_TIMEOUT_ERROR_MSG.format(timeout=timeout))
            request_timeout = min(_POLL_REQUEST_TIMEOUT, remaining)
            self._set_request_timeout(request_timeout)
            try:
                result = self._api.sessions_uid_data_get(uid=self._session_id)
            except ApiException as exc:
                if exc.status_code == 408 or "timed out" in str(exc).lower():
                    raise GrantaMIError(_TIMEOUT_ERROR_MSG.format(timeout=timeout)) from exc
                raise GrantaMIError(str(exc), status_code=exc.status_code) from exc
            if isinstance(result, HttpError):
                raise GrantaMIError(
                    f"The Granta MI Integration Service returned an error response: {result}"
                )
            if result is not None:
                if not isinstance(result, SequencedData):
                    raise GrantaMIError(
                        "The server returned a 200 response that could not be interpreted "
                        "as session data."
                    )
                _logger.info("Received material data response for session %s.", self._session_id)
                return result
            _logger.debug("No material selected yet (HTTP 204), re-polling...")

    def delete_session(self) -> None:
        """
        Delete a session on the server.

        Raises
        ------
        GrantaMIError
            If the server returns an error response.
        ValueError
            If the session has not been initialized.
        """
        if self._session_id is None:
            raise ValueError("Session has not been initialized.")
        session_id = self._session_id
        _logger.info("Deleting Granta MI session %s.", session_id)
        try:
            result = self._api.sessions_uid_delete(uid=session_id)
        except ApiException as exc:
            raise GrantaMIError(str(exc), status_code=exc.status_code) from exc
        if isinstance(result, HttpError):
            raise GrantaMIError(
                f"The Granta MI Integration Service returned an error response: {result}"
            )
        self._session_id = None
        _logger.debug("Session %s deleted successfully.", session_id)

    def close(self) -> None:
        """Close the underlying HTTP session."""
        if self._api_client is not None:
            self._api_client.rest_client.close()
            self._api_client = None
            self._api = None

    def __enter__(self) -> GrantaPickerClient:
        """
        Enter the context manager.

        Returns
        -------
        GrantaPickerClient
            This client with an active session.
        """
        try:
            if self._session_id is None:
                self.create_session()
            return self
        except Exception:
            self.close()
            raise

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Exit the context manager, cleaning up any active session and closing the HTTP client."""
        try:
            if self._session_id is not None:
                self.delete_session()
        finally:
            self.close()
