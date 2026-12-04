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

"""URL helpers for Granta MI Connected Materials API services."""

DEFAULT_MMS_API_PATH = "/material-model-service"
"""Default Material Model Service API path on Ansys cloud Granta MI deployments."""

DEFAULT_INTEGRATION_API_PATH = "/integration-service/api/v1"
"""Default Integration Service API path on Ansys cloud Granta MI deployments."""

DEFAULT_MATERIAL_PICKER_PATH = "/grantami/#/granta-material-picker"
"""Default browser Material Picker path relative to the Granta MI base URL."""


def resolve_service_api_url(
    base_url: str,
    *,
    api_path: str | None = None,
    api_url: str | None = None,
    default_path: str,
) -> str:
    """
    Resolve the full service API URL from optional path or URL overrides.

    When ``api_url`` is supplied it takes precedence over ``api_path`` and
    ``default_path``. Otherwise ``api_path`` is used when set, falling back to
    ``default_path``.

    Returns
    -------
    str
        Resolved service API URL.
    """
    if api_url is not None:
        return api_url.rstrip("/")
    path = default_path if api_path is None else api_path
    return build_service_api_url(base_url, path)


def build_service_api_url(base_url: str, api_path: str) -> str:
    """
    Combine a Granta MI base URL with a service API path segment.

    Parameters
    ----------
    base_url : str
        Granta MI instance base URL.
    api_path : str
        Path to the service API root (must start with ``/``).

    Returns
    -------
    str
        Full service API URL passed to the OpenAPI client factory.
    """
    return f"{base_url.rstrip('/')}{api_path}"


def get_mms_api_url(base_url: str, *, mms_api_path: str = DEFAULT_MMS_API_PATH) -> str:
    """
    Return the Material Model Service API base URL for a Granta MI deployment.

    Parameters
    ----------
    base_url : str
        Granta MI instance base URL, e.g. ``"https://grantamaterials.ansys.com"``.
    mms_api_path : str, optional
        Path to the MMS API root. Defaults to :data:`DEFAULT_MMS_API_PATH`.

    Returns
    -------
    str
        MMS API URL used by the generated ``ModelsApi`` client
        (``POST /v1/models/export`` is relative to this base).
    """
    return build_service_api_url(base_url, mms_api_path)


def get_integration_api_url(
    base_url: str,
    *,
    integration_api_path: str = DEFAULT_INTEGRATION_API_PATH,
) -> str:
    """
    Return the Integration Service API base URL for a Granta MI deployment.

    Parameters
    ----------
    base_url : str
        Granta MI instance base URL.
    integration_api_path : str, optional
        Path to the Integration Service API root. Defaults to
        :data:`DEFAULT_INTEGRATION_API_PATH`.

    Returns
    -------
    str
        Integration Service API URL used by the material-picker client.
    """
    return build_service_api_url(base_url, integration_api_path)
