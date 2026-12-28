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

"""Connection helpers for Granta MI Connected Materials deployments."""

from __future__ import annotations

from typing import TYPE_CHECKING, Self

from ansys.openapi.common import ApiClientFactory, OIDCConfiguration, SessionConfiguration

from ._grantami_auth import GrantaMIEnvironment, get_oidc_config_for_url
from ._grantami_connect import prepare_session_configuration
from ._grantami_urls import DEFAULT_MMS_API_PATH

if TYPE_CHECKING:
    from .granta_mms_client import GrantaMmsClient
    from .granta_session_client import GrantaPickerClient

AUTH_PATH = "/Health/v2.svc"
_ON_PREMISES_SERVICE_LAYER_PATH = "/mi_servicelayer"
_ON_PREMISES_INTEGRATION_API_PATH = "/mi_servicelayer/Proxy/v1.svc/integration-service/api/v1"
_ON_PREMISES_SELECTION_PATH = "/grantami/#/explore"


class _Connection:
    """Share authentication and picker configuration between deployment types."""

    def __init__(
        self,
        base_url: str,
        session_configuration: SessionConfiguration | None = None,
        *,
        auth_base_url: str | None = None,
    ) -> None:
        """Initialize a connection builder for the given Granta MI base URL."""
        self._base_url = base_url.strip().rstrip("/")
        self._login_timeout = 120
        self._oidc_preset: OIDCConfiguration | None = None
        self._integration_api_path: str | None = None
        self._mms_api_path: str | None = None
        self._selection_path: str | None = None
        auth_url = f"{(auth_base_url or self._base_url).strip().rstrip('/')}{AUTH_PATH}"
        settings = prepare_session_configuration(session_configuration)
        if isinstance(self, ApiClientFactory):
            ApiClientFactory.__init__(self, auth_url, settings)
            self._factory = self
        else:
            self._factory = ApiClientFactory(auth_url, settings)

    @property
    def base_url(self) -> str:
        """
        Granta MI base URL for this connection.

        Returns
        -------
        str
            Base URL.
        """
        return self._base_url

    @property
    def session_configuration(self) -> SessionConfiguration:
        """
        HTTP session settings used by connected service clients.

        Returns
        -------
        SessionConfiguration
            Session settings.
        """
        return self._factory._session_configuration

    def with_login_timeout(self, login_timeout: int) -> Self:
        """
        Set the interactive OIDC login timeout in seconds.

        Returns
        -------
        Self
            This connection builder.
        """
        self._login_timeout = login_timeout
        return self

    def picker(self, package_name: str | None = None) -> GrantaPickerClientBuilder:
        """
        Return a builder for the Material Picker (Integration Service).

        Returns
        -------
        GrantaPickerClientBuilder
            Picker client builder.
        """
        return GrantaPickerClientBuilder(self, package_name=package_name)


class CloudConnection(_Connection):
    """Connection to a hosted Granta MI deployment, supporting the Material Picker."""

    def __init__(
        self,
        environment: GrantaMIEnvironment,
        session_configuration: SessionConfiguration | None = None,
    ) -> None:
        """Configure the hosted URL and its OIDC preset."""
        super().__init__(environment.value, session_configuration)
        self._oidc_preset = get_oidc_config_for_url(self.base_url)


class OnPremisesConnection(_Connection, ApiClientFactory):
    """Connection to an on-premises deployment, supporting the picker and MMS."""

    def __init__(
        self,
        base_url: str,
        *,
        auth_base_url: str | None = None,
        session_configuration: SessionConfiguration | None = None,
    ) -> None:
        """
        Configure the on-premises Service Layer routes.

        Raises
        ------
        ValueError
            If the server root is a known hosted cloud deployment.
        """
        base_url = base_url.strip().rstrip("/")
        cloud_urls = {environment.value.casefold() for environment in GrantaMIEnvironment}
        if base_url.casefold() in cloud_urls:
            raise ValueError("A hosted cloud URL cannot be used as an on-premises server.")
        super().__init__(
            base_url,
            session_configuration,
            auth_base_url=auth_base_url or f"{base_url}{_ON_PREMISES_SERVICE_LAYER_PATH}",
        )
        self._integration_api_path = _ON_PREMISES_INTEGRATION_API_PATH
        self._mms_api_path = DEFAULT_MMS_API_PATH
        self._selection_path = _ON_PREMISES_SELECTION_PATH

    def mms(self) -> GrantaMmsClientBuilder:
        """
        Return a builder for the Material Model Service export API.

        Returns
        -------
        GrantaMmsClientBuilder
            MMS client builder.
        """
        return GrantaMmsClientBuilder(self)


class ConnectedMaterials:
    """
    Entry point for connecting to Granta MI Connected Materials deployments.

    Use :meth:`production` or :meth:`preview` for hosted Ansys cloud instances,
    or :meth:`on_premises` for an on-premises server.
    """

    @staticmethod
    def production(*, session_configuration: SessionConfiguration | None = None) -> CloudConnection:
        """
        Configure a connection to the Ansys cloud production Granta MI instance.

        Parameters
        ----------
        session_configuration : SessionConfiguration | None
            HTTP session settings applied when creating the connection.

        Returns
        -------
        CloudConnection
            Connection builder.
        """
        return CloudConnection(GrantaMIEnvironment.PRODUCTION, session_configuration)

    @staticmethod
    def preview(*, session_configuration: SessionConfiguration | None = None) -> CloudConnection:
        """
        Configure a connection to the Ansys cloud preview Granta MI instance.

        Parameters
        ----------
        session_configuration : SessionConfiguration | None
            HTTP session settings applied when creating the connection.

        Returns
        -------
        CloudConnection
            Connection builder.
        """
        return CloudConnection(GrantaMIEnvironment.PREVIEW, session_configuration)

    @staticmethod
    def on_premises(
        base_url: str,
        *,
        auth_base_url: str | None = None,
        session_configuration: SessionConfiguration | None = None,
    ) -> OnPremisesConnection:
        """
        Configure an on-premises Granta MI deployment.

        ``base_url`` is the server root. The optional ``auth_base_url`` overrides
        the Service Layer URL used for authentication. ``session_configuration``
        supplies HTTP session settings.

        Returns
        -------
        OnPremisesConnection
            Connection builder configured for on-premises routes.
        """
        return OnPremisesConnection(
            base_url,
            session_configuration=session_configuration,
            auth_base_url=auth_base_url,
        )


def configure_picker_builder(
    connection: CloudConnection | OnPremisesConnection,
    *,
    package_name: str | None = None,
    integration_api_path: str | None = None,
    integration_api_url: str | None = None,
    selection_path: str | None = None,
) -> GrantaPickerClientBuilder:
    """
    Apply Material Picker settings to a deployment connection.

    Returns
    -------
    GrantaPickerClientBuilder
        Configured picker builder.
    """
    picker = connection.picker(package_name=package_name)
    if integration_api_path is not None:
        picker = picker.with_integration_api_path(integration_api_path)
    if integration_api_url is not None:
        picker = picker.with_integration_api_url(integration_api_url)
    if selection_path is not None:
        picker = picker.with_selection_path(selection_path)
    return picker


def configure_mms_builder(
    connection: OnPremisesConnection,
    *,
    mms_api_path: str | None = None,
    mms_api_url: str | None = None,
) -> GrantaMmsClientBuilder:
    """
    Apply MMS route settings to a deployment connection.

    Returns
    -------
    GrantaMmsClientBuilder
        Configured MMS builder.

    Raises
    ------
    TypeError
        If the connection is not an on-premises connection.
    """
    if not isinstance(connection, OnPremisesConnection):
        raise TypeError(
            "Direct MMS access requires an on-premises connection; use the picker for cloud."
        )
    mms = connection.mms()
    if mms_api_path is not None:
        mms = mms.with_mms_api_path(mms_api_path)
    if mms_api_url is not None:
        mms = mms.with_mms_api_url(mms_api_url)
    return mms


class GrantaPickerClientBuilder:
    """Configure and create a :class:`~.granta_session_client.GrantaPickerClient`."""

    def __init__(self, parent: _Connection, package_name: str | None = None) -> None:
        """Initialize a Material Picker client builder for the given connection."""
        self._parent = parent
        self._package_name = package_name
        self._integration_api_path: str | None = parent._integration_api_path
        self._integration_api_url: str | None = None
        self._selection_path: str | None = parent._selection_path

    def with_package_name(self, package_name: str) -> Self:
        """
        Filter exported models to a target Ansys product package.

        Returns
        -------
        Self
            This picker builder.
        """
        self._package_name = package_name
        return self

    def with_integration_api_path(self, integration_api_path: str) -> Self:
        """
        Override the Integration Service API path relative to the base URL.

        Returns
        -------
        Self
            This picker builder.
        """
        self._integration_api_path = integration_api_path
        return self

    def with_integration_api_url(self, integration_api_url: str) -> Self:
        """
        Override the full Integration Service API URL.

        Returns
        -------
        Self
            This picker builder.
        """
        self._integration_api_url = integration_api_url
        return self

    def with_selection_path(self, selection_path: str) -> Self:
        """
        Override the browser selection path relative to the base URL.

        Returns
        -------
        Self
            This picker builder.
        """
        self._selection_path = selection_path
        return self

    def connect(self) -> GrantaPickerClient:
        """
        Create an authenticated Material Picker client with an active picker session.

        Returns
        -------
        GrantaPickerClient
            Connected client with a server session ready for the Material Picker UI.

        Raises
        ------
        TypeError
            If the builder has an invalid deployment connection.
        """
        from .granta_session_client import GrantaPickerClient

        parent = self._parent
        if not isinstance(parent, (CloudConnection, OnPremisesConnection)):
            raise TypeError("A cloud or on-premises connection is required.")
        client = GrantaPickerClient(
            package_name=self._package_name,
            connection=parent,
            integration_api_path=self._integration_api_path,
            integration_api_url=self._integration_api_url,
            selection_path=self._selection_path,
        )
        client.create_session()
        return client


class GrantaMmsClientBuilder:
    """Configure and create a :class:`~.granta_mms_client.GrantaMmsClient`."""

    def __init__(self, parent: OnPremisesConnection) -> None:
        """Initialize an MMS client builder for the given connection."""
        self._parent = parent
        self._mms_api_path: str | None = parent._mms_api_path
        self._mms_api_url: str | None = None

    def with_mms_api_path(self, mms_api_path: str) -> Self:
        """
        Override the MMS API path relative to the base URL.

        Returns
        -------
        Self
            This MMS builder.
        """
        self._mms_api_path = mms_api_path
        return self

    def with_mms_api_url(self, mms_api_url: str) -> Self:
        """
        Override the full MMS API URL.

        Returns
        -------
        Self
            This MMS builder.
        """
        self._mms_api_url = mms_api_url
        return self

    def connect(self) -> GrantaMmsClient:
        """
        Create an MMS client. Authentication occurs on the first export.

        Returns
        -------
        GrantaMmsClient
            Client ready to export material models.
        """
        from .granta_mms_client import GrantaMmsClient

        parent = self._parent
        return GrantaMmsClient(
            connection=parent,
            mms_api_path=self._mms_api_path,
            mms_api_url=self._mms_api_url,
        )
