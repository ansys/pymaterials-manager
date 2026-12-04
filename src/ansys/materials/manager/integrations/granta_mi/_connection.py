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

if TYPE_CHECKING:
    from .granta_mms_client import GrantaMmsClient
    from .granta_session_client import GrantaPickerClient

AUTH_PATH = "/Health/v2.svc"
_ON_PREMISES_SERVICE_LAYER_PATH = "/mi_servicelayer"
_ON_PREMISES_INTEGRATION_API_PATH = "/mi_servicelayer/Proxy/v1.svc/integration-service/api/v1"
_ON_PREMISES_MMS_API_PATH = "/mi_servicelayer/Proxy/v1.svc/mms"
_ON_PREMISES_SELECTION_PATH = "/grantami/#/explore"


class Connection(ApiClientFactory):
    """
    Configure authentication for a Granta MI Connected Materials deployment.

    This class subclasses :class:`~ansys.openapi.common.ApiClientFactory` and follows the same
    pattern as other PyGranta libraries such as ``grantami-recordlists``. Chain an authentication
    method, then call :meth:`picker` or :meth:`mms` to obtain a service client.

    Examples
    --------
    On-premises Service Layer with Windows integrated authentication::

        connection = (
            ConnectedMaterials.on_premises("http://my_mi_server")
            .with_autologon()
        )
        with connection.picker(package_name="Workbench").connect() as client:
            ...

    On-premises with explicit credentials::

        connection = (
            ConnectedMaterials.on_premises("http://my_mi_server")
            .with_credentials("username", "password")
        )

    Hosted Ansys cloud deployments use :meth:`ConnectedMaterials.production` or
    :meth:`ConnectedMaterials.test`, which apply the built-in OIDC presets automatically.
    """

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
        super().__init__(auth_url, prepare_session_configuration(session_configuration))

    @classmethod
    def _for_hosted_environment(cls, environment: GrantaMIEnvironment) -> Connection:
        base_url = environment.value.rstrip("/")
        connection = cls(base_url)
        connection._oidc_preset = get_oidc_config_for_url(base_url)
        return connection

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
        return self._session_configuration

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

    Use :meth:`production` or :meth:`test` for hosted Ansys cloud instances,
    :meth:`on_premises` for an on-premises server, or :meth:`at` for a custom
    base URL. Chain service-specific builders to obtain a client.
    """

    @staticmethod
    def production() -> Connection:
        """
        Configure a connection to the Ansys cloud production Granta MI instance.

        Returns
        -------
        Connection
            Connection builder.
        """
        return Connection._for_hosted_environment(GrantaMIEnvironment.PRODUCTION)

    @staticmethod
    def test() -> Connection:
        """
        Configure a connection to the Ansys cloud test Granta MI instance.

        Returns
        -------
        Connection
            Connection builder.
        """
        return Connection._for_hosted_environment(GrantaMIEnvironment.TEST)

    @staticmethod
    def dev() -> Connection:
        """
        Configure a connection to the Ansys cloud dev Granta MI instance.

        Returns
        -------
        Connection
            Connection builder.
        """
        return Connection._for_hosted_environment(GrantaMIEnvironment.DEV)

    @staticmethod
    def at(base_url: str) -> Connection:
        """
        Configure a connection to a custom Granta MI base URL.

        Parameters
        ----------
        base_url : str
            Granta MI instance base URL (for example ``"http://my_mi_server"``).
            Uses the cloud-style service and selection paths unless overridden.
            For an on-premises server, use :meth:`on_premises` instead. Configure authentication
            with the inherited :class:`~ansys.openapi.common.ApiClientFactory` methods such as
            :meth:`~ansys.openapi.common.ApiClientFactory.with_autologon`,
            :meth:`~ansys.openapi.common.ApiClientFactory.with_credentials`, or
            :meth:`~ansys.openapi.common.ApiClientFactory.with_oidc`.

        Returns
        -------
        Connection
            Connection builder.
        """
        return Connection(base_url)

    @staticmethod
    def on_premises(
        base_url: str,
        *,
        auth_base_url: str | None = None,
        session_configuration: SessionConfiguration | None = None,
    ) -> Connection:
        """
        Configure an on-premises Granta MI deployment.

        ``base_url`` is the server root. The optional ``auth_base_url`` overrides
        the Service Layer URL used for authentication. ``session_configuration``
        supplies HTTP session settings.

        Returns
        -------
        Connection
            Connection builder configured for on-premises routes.
        """
        base_url = base_url.strip().rstrip("/")
        connection = Connection(
            base_url,
            session_configuration,
            auth_base_url=auth_base_url or f"{base_url}{_ON_PREMISES_SERVICE_LAYER_PATH}",
        )
        connection._integration_api_path = _ON_PREMISES_INTEGRATION_API_PATH
        connection._mms_api_path = _ON_PREMISES_MMS_API_PATH
        connection._selection_path = _ON_PREMISES_SELECTION_PATH
        return connection


def resolve_connected_materials(
    *,
    connection: Connection | None = None,
    granta_mi_url: str | None = None,
) -> Connection:
    """
    Resolve a :class:`Connection` from a factory instance or base URL.

    Parameters
    ----------
    connection : Connection | None
        builder returned from :meth:`ConnectedMaterials.production`,
        :meth:`ConnectedMaterials.test`, :meth:`ConnectedMaterials.on_premises`,
        or :meth:`ConnectedMaterials.at`.
    granta_mi_url : str | None
        Alternative to ``connection`` when only the base URL is known. Equivalent to
        :meth:`ConnectedMaterials.at`.

    Returns
    -------
    Connection
        Builder ready for :meth:`Connection.picker` or :meth:`Connection.mms`.

    Raises
    ------
    ValueError
        If both or neither of ``connection`` and ``granta_mi_url`` are supplied.
    """
    if connection is not None and granta_mi_url is not None:
        raise ValueError("Pass either connection or granta_mi_url, not both.")
    if connection is None:
        if granta_mi_url is None:
            raise ValueError("Either connection or granta_mi_url is required.")
        connection = ConnectedMaterials.at(granta_mi_url)
    return connection


def configure_picker_builder(
    connection: Connection,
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
    connection: Connection,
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
    """
    mms = connection.mms()
    if mms_api_path is not None:
        mms = mms.with_mms_api_path(mms_api_path)
    if mms_api_url is not None:
        mms = mms.with_mms_api_url(mms_api_url)
    return mms


class GrantaPickerClientBuilder:
    """Configure and create a :class:`~.granta_session_client.GrantaPickerClient`."""

    def __init__(self, parent: Connection, package_name: str | None = None) -> None:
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
        """
        from .granta_session_client import GrantaPickerClient

        parent = self._parent
        client = GrantaPickerClient(
            base_url=parent.base_url,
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

    def __init__(self, parent: Connection) -> None:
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
        Create an authenticated MMS client.

        Returns
        -------
        GrantaMmsClient
            Connected client ready to export material models.
        """
        from .granta_mms_client import GrantaMmsClient

        parent = self._parent
        return GrantaMmsClient(
            base_url=parent.base_url,
            connection=parent,
            mms_api_path=self._mms_api_path,
            mms_api_url=self._mms_api_url,
        )
