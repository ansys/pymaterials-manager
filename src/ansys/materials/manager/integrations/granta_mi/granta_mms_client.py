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

"""Granta MI Material Model Service (MMS) client.

Exports material models directly via ``POST /v1/models/export`` without using the
Integration Service material picker.

Example
-------
::

    from ansys.materials.manager.integrations.granta_mi import GrantaMaterialReader, GrantaMmsClient

    with GrantaMmsClient(base_url="https://grantamaterials.ansys.com") as client:
        export_data = client.export_models(
            database_key="MI_JAHM",
            record_history_guids="4de6160b-5026-4076-81b7-98edf44c68de",
            package_name="Workbench",
            unit_system="SI (Consistent)",
        )

    materials = GrantaMaterialReader(export_data).convert_materials()
"""

from __future__ import annotations

from collections.abc import Sequence
import logging
from typing import TYPE_CHECKING

from ansys.grantami.integrationcore_openapi.material_models.api import ModelsApi
import ansys.grantami.integrationcore_openapi.material_models.models as mms_models
from ansys.grantami.integrationcore_openapi.material_models.models import (
    ErrorResponse,
    ModelExportRequest,
    ModelExportResponse,
)
from ansys.openapi.common import ApiException, OIDCConfiguration, SessionConfiguration

from ._exceptions import GrantaMIError
from ._grantami_auth import resolve_oidc_configuration
from ._grantami_connect import connect_grantami_api, connect_service_api
from ._grantami_urls import DEFAULT_MMS_API_PATH, resolve_service_api_url

if TYPE_CHECKING:
    from ._connection import Connection

_logger = logging.getLogger(__name__)


class GrantaMmsClient:
    """
    Client for the Granta MI Material Model Service export API.

    Parameters
    ----------
    base_url : str
        Base URL of the Granta MI instance, e.g. ``"https://grantamaterials.ansys.com"``.
        For hosted Ansys cloud deployments prefer
        :meth:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials.production` or
        :meth:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials.test`.
    session_configuration : SessionConfiguration | None
        Optional HTTP session settings passed to :class:`~ansys.openapi.common.ApiClientFactory`.
    login_timeout : int
        Seconds to wait for interactive OIDC login. Defaults to ``120``.
    oidc_config : OIDCConfiguration | None
        OIDC configuration used to authenticate with the identity provider.
        When ``None`` (default), a hosted preset is resolved from ``base_url`` the first time
        the client connects.
    mms_api_path : str | None
        Path to the MMS API root relative to ``base_url``.
        Defaults to :data:`~ansys.materials.manager.integrations.granta_mi.DEFAULT_MMS_API_PATH`.
        Ignored when ``mms_api_url`` is set.
    mms_api_url : str | None
        Full MMS API URL. When set, overrides ``mms_api_path``.
    connection : Connection | None
        Optional authenticated connection builder from :class:`~._connection.ConnectedMaterials`.
        When set, authentication is performed through the connection instead of ``oidc_config``.
    """

    def __init__(
        self,
        base_url: str,
        session_configuration: SessionConfiguration | None = None,
        login_timeout: int = 120,
        oidc_config: OIDCConfiguration | None = None,
        mms_api_path: str | None = None,
        mms_api_url: str | None = None,
        connection: Connection | None = None,
    ) -> None:
        """Initialize the MMS client."""
        self._base_url = base_url.strip().rstrip("/")
        self._connection = connection
        self._oidc_config = oidc_config
        self._mms_api_url = resolve_service_api_url(
            self._base_url,
            api_path=mms_api_path,
            api_url=mms_api_url,
            default_path=DEFAULT_MMS_API_PATH,
        )
        self._session_configuration = session_configuration
        self._login_timeout = login_timeout
        self._api: ModelsApi | None = None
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

    def _connect_via_connection(self) -> tuple[ModelsApi, object]:
        api_url = self._mms_api_url
        _logger.info("Authenticating with Granta MI MMS at %s…", api_url)
        return connect_service_api(
            self._connection,
            api_url,
            mms_models,
            ModelsApi,
            session_configuration=self._session_configuration,
            login_timeout=self._connection._login_timeout,
        )

    def _connect(self, oidc_config: OIDCConfiguration) -> tuple[ModelsApi, object]:
        api_url = self._mms_api_url
        _logger.info("Authenticating with Granta MI MMS at %s…", api_url)
        return connect_grantami_api(
            api_url,
            mms_models,
            oidc_config,
            ModelsApi,
            session_configuration=self._session_configuration,
            login_timeout=self._login_timeout,
        )

    @staticmethod
    def _normalize_record_history_guids(
        record_history_guids: str | Sequence[str],
    ) -> list[str]:
        if isinstance(record_history_guids, str):
            guids = [record_history_guids]
        else:
            guids = list(record_history_guids)
        if not guids:
            raise ValueError("At least one record_history_guid is required.")
        return guids

    def export_models(
        self,
        database_key: str,
        record_history_guids: str | Sequence[str],
        *,
        package_name: str | None = "ALL",
        unit_system: str | None = None,
        mmd_ids: list[str] | None = None,
        use_absolute_units: bool | None = None,
    ) -> ModelExportResponse:
        """
        Export material models for one or more MI record history GUIDs.

        This calls ``POST /v1/models/export`` on the Material Model Service.

        Parameters
        ----------
        database_key : str
            MI database key, e.g. ``"MI_JAHM"``.
        record_history_guids : str | Sequence[str]
            One or more record **history** GUIDs to export.
        package_name : str, optional
            Analysis package filter sent as the ``MMS-Package`` request header
            (for example ``"Workbench"``). Defaults to ``"ALL"`` to include all packages.
            Pass ``None`` to include only unrestricted models.
        unit_system : str, optional
            Target unit system name, e.g. ``"SI (Consistent)"``.
        mmd_ids : list[str], optional
            Restrict export to specific material model definition IDs.
        use_absolute_units : bool, optional
            When ``True``, request absolute unit values where supported.

        Returns
        -------
        ModelExportResponse
            Typed export payload from the Material Model Service schema.

        Raises
        ------
        GrantaMIError
            If authentication or export fails.
        ValueError
            If no record history GUIDs are supplied.
        """
        guids = self._normalize_record_history_guids(record_history_guids)
        self._ensure_connected()
        request_kwargs: dict = {
            "database_key": database_key,
            "record_history_guids": guids,
        }
        if unit_system is not None:
            request_kwargs["unit_system"] = unit_system
        if mmd_ids is not None:
            request_kwargs["mmd_ids"] = mmd_ids
        if use_absolute_units is not None:
            request_kwargs["use_absolute_units"] = use_absolute_units

        payload = ModelExportRequest(**request_kwargs)
        _logger.info(
            "Exporting %d record(s) from database %r via MMS.",
            len(guids),
            database_key,
        )
        try:
            result = self._api.v1_models_export_post(body=payload, mms_package=package_name)
        except ApiException as exc:
            raise GrantaMIError(str(exc), status_code=exc.status_code) from exc

        if isinstance(result, ErrorResponse):
            raise GrantaMIError(f"Material Model Service export failed: {result}")
        if not isinstance(result, ModelExportResponse):
            raise GrantaMIError(
                "The Material Model Service returned an unexpected export response."
            )
        return result

    def close(self) -> None:
        """Close the underlying HTTP session."""
        if self._api_client is not None:
            self._api_client.rest_client.close()
            self._api_client = None
            self._api = None

    def __enter__(self) -> GrantaMmsClient:
        """
        Enter the context manager.

        Returns
        -------
        GrantaMmsClient
            This client.
        """
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Exit the context manager and close the HTTP client."""
        self.close()
