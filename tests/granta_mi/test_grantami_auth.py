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

from ansys.openapi.common._oidc import OIDCSessionFactory
import pytest
import requests

from ansys.materials.manager.integrations.granta_mi._grantami_auth import (
    AnsysIDDevelopment,
    AnsysIDProduction,
    get_oidc_config_for_url,
    resolve_oidc_configuration,
)


def test_production_client_id_is_set():
    assert AnsysIDProduction.client_id == "28982bbf-f354-4e48-8bfb-e542d44c588c"


def test_production_well_known_url_targets_ansysaccount():
    assert "ansysaccount.b2clogin.com" in AnsysIDProduction.well_known_url


def test_production_scope_targets_ansysaccount():
    assert "ansysaccount.onmicrosoft.com" in AnsysIDProduction.scopes[0]


def test_production_uses_default_port():
    assert AnsysIDProduction.redirect_uri_port == 32284


def test_development_client_id_is_set():
    assert AnsysIDDevelopment.client_id == "63377600-f6ce-4c19-9c0e-a7278d7bde8c"


def test_development_well_known_url_targets_a365dev():
    assert "a365dev.b2clogin.com" in AnsysIDDevelopment.well_known_url


def test_development_scope_targets_a365dev():
    assert "a365dev.onmicrosoft.com" in AnsysIDDevelopment.scopes[0]


def test_development_uses_default_port():
    assert AnsysIDDevelopment.redirect_uri_port == 32284


def test_production_and_development_configs_differ():
    """The two built-in configs must not share credentials."""
    assert AnsysIDProduction.client_id != AnsysIDDevelopment.client_id
    assert AnsysIDProduction.well_known_url != AnsysIDDevelopment.well_known_url
    assert AnsysIDProduction.scopes != AnsysIDDevelopment.scopes


@pytest.mark.parametrize("config", [AnsysIDProduction, AnsysIDDevelopment])
def test_presets_accepted_by_oidc_from_configuration(config):
    """Upfront OIDC config must satisfy ansys-openapi-common's from_configuration()."""
    OIDCSessionFactory.from_configuration(
        "https://example.com/integration-service/api/v1",
        config,
        requests.Session(),
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://grantamaterials.ansys.com",
        "https://grantamaterials.ansys.com/",
        "https://GRANTAMATERIALS.ANSYS.COM",
    ],
)
def test_production_url_returns_production_config(url):
    config = get_oidc_config_for_url(url)
    assert config is AnsysIDProduction


@pytest.mark.parametrize(
    "url",
    [
        "https://test-grantami.awsansys7np.onscale.com",
        "https://test-grantami.awsansys7np.onscale.com/",
    ],
)
def test_test_url_returns_development_config(url):
    config = get_oidc_config_for_url(url)
    assert config is AnsysIDDevelopment


def test_unknown_url_raises_value_error():
    with pytest.raises(ValueError, match="No default OIDC configuration"):
        get_oidc_config_for_url("https://my-internal-server.example.com")


def test_unknown_url_error_mentions_known_urls():
    with pytest.raises(ValueError, match=r"ConnectedMaterials\.production"):
        get_oidc_config_for_url("https://unknown.example.com")


def test_unknown_url_error_suggests_explicit_config():
    with pytest.raises(ValueError, match="oidc_config"):
        get_oidc_config_for_url("https://unknown.example.com")


def test_resolve_oidc_configuration_returns_explicit_config():
    assert resolve_oidc_configuration("https://grantami.example.com", AnsysIDProduction) is (
        AnsysIDProduction
    )


def test_resolve_oidc_configuration_resolves_hosted_url():
    assert (
        resolve_oidc_configuration("https://grantamaterials.ansys.com", None) is AnsysIDProduction
    )


def test_resolve_oidc_configuration_unknown_url_matches_factory_message():
    with pytest.raises(ValueError, match="Configure authentication"):
        resolve_oidc_configuration("https://grantami.example.com", None)
