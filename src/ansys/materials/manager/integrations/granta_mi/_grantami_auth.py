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

"""OIDC authentication presets for the Granta MI REST API.

Two pre-built :class:`~ansys.openapi.common.OIDCConfiguration` instances are provided:

* :data:`AnsysIDProduction` — Ansys ID production environment.
* :data:`AnsysIDDevelopment` — Ansys ID development / staging environment.

Hosted Granta MI base URLs are registered on :class:`GrantaMIEnvironment`. Prefer
:class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials` factory methods
(``ConnectedMaterials.production()``, ``ConnectedMaterials.test()``) rather than passing
environment selectors into client constructors.
"""

from enum import StrEnum
import logging

from ansys.openapi.common import OIDCConfiguration

_logger = logging.getLogger(__name__)

_ANSYSID_PRODUCTION_AUTHORITY = (
    "https://ansysaccount.b2clogin.com/ansysaccount.onmicrosoft.com/B2C_1A_ANSYSID_SIGNUP_SIGNIN"
)
_ANSYSID_DEVELOPMENT_AUTHORITY = (
    "https://a365dev.b2clogin.com/a365dev.onmicrosoft.com/B2C_1A_ANSYSID_SIGNUP_SIGNIN"
)


def _b2c_well_known_url(authority: str) -> str:
    """
    Return the Azure AD B2C OpenID Provider metadata URL for ``authority``.

    Returns
    -------
    str
        OpenID Provider metadata URL.
    """
    return f"{authority.rstrip('/')}/v2.0/.well-known/openid-configuration"


AnsysIDProduction = OIDCConfiguration(
    client_id="28982bbf-f354-4e48-8bfb-e542d44c588c",
    well_known_url=_b2c_well_known_url(_ANSYSID_PRODUCTION_AUTHORITY),
    scopes=["https://ansysaccount.onmicrosoft.com/AnsysID/Authentication"],
    redirect_uri_port=32284,
)
"""OIDC configuration targeting the Ansys ID production environment."""

AnsysIDDevelopment = OIDCConfiguration(
    client_id="63377600-f6ce-4c19-9c0e-a7278d7bde8c",
    well_known_url=_b2c_well_known_url(_ANSYSID_DEVELOPMENT_AUTHORITY),
    scopes=["https://a365dev.onmicrosoft.com/AnsysID/Authentication"],
    redirect_uri_port=32284,
)
"""OIDC configuration targeting the Ansys ID development / staging environment."""


class GrantaMIEnvironment(StrEnum):
    """Known hosted Granta MI Connected Materials deployments."""

    PRODUCTION = "https://grantamaterials.ansys.com"
    """Ansys cloud production Granta MI."""

    TEST = "https://test-grantami.awsansys7np.onscale.com"
    """Ansys cloud test / staging Granta MI."""

    DEV = "https://dev-grantami.awsansys7np.onscale.com"
    """Ansys cloud development Granta MI."""


_URL_CONFIG_MAP: dict[str, OIDCConfiguration] = {
    GrantaMIEnvironment.PRODUCTION.value.casefold(): AnsysIDProduction,
    GrantaMIEnvironment.TEST.value.casefold(): AnsysIDDevelopment,
    GrantaMIEnvironment.DEV.value.casefold(): AnsysIDDevelopment,
}


def get_oidc_config_for_url(url: str) -> OIDCConfiguration:
    """
    Return the appropriate :class:`~ansys.openapi.common.OIDCConfiguration` for ``url``.

    The URL is normalised before lookup.

    Parameters
    ----------
    url : str
        Base URL of the Granta MI instance.

    Returns
    -------
    OIDCConfiguration
        The matching configuration instance.

    Raises
    ------
    ValueError
        If ``url`` does not match any known Granta MI deployment.
    """
    normalised = url.strip().rstrip("/").casefold()
    config = _URL_CONFIG_MAP.get(normalised)
    if config is None:
        known = ", ".join(
            f"ConnectedMaterials.{environment.name.lower()}() ({environment.value})"
            for environment in GrantaMIEnvironment
        )
        raise ValueError(
            f"No default OIDC configuration is registered for {url!r}. "
            f"Known hosted environments: {known}. "
            f"Pass an explicit 'oidc_config' to use a custom configuration."
        )
    _logger.debug("Resolved OIDC config for %r.", url.strip().rstrip("/"))
    return config


def resolve_oidc_configuration(
    base_url: str,
    oidc_config: OIDCConfiguration | None = None,
) -> OIDCConfiguration:
    """
    Resolve OIDC settings for a Granta MI deployment.

    Parameters
    ----------
    base_url : str
        Granta MI instance base URL.
    oidc_config : OIDCConfiguration | None
        Explicit OIDC configuration. When ``None``, a hosted preset is looked up from
        ``base_url``.

    Returns
    -------
    OIDCConfiguration
        Resolved configuration.

    Raises
    ------
    ValueError
        If ``oidc_config`` is ``None`` and ``base_url`` has no hosted preset. The error
        message mentions ``Connection.with_oidc``.
    """
    if oidc_config is not None:
        return oidc_config
    try:
        return get_oidc_config_for_url(base_url)
    except ValueError as exc:
        raise ValueError(
            f"No default OIDC configuration is registered for {base_url!r}. "
            "Configure authentication with Connection.with_oidc(), with_autologon(), "
            "or with_credentials(), or pass an explicit OIDCConfiguration to the client."
        ) from exc
