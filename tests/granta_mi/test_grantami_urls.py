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

import pytest

from ansys.materials.manager.integrations.granta_mi._grantami_urls import (
    DEFAULT_INTEGRATION_API_PATH,
    DEFAULT_MMS_API_PATH,
    build_service_api_url,
    get_integration_api_url,
    get_mms_api_url,
    resolve_service_api_url,
)


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        (
            "https://grantamaterials.ansys.com",
            "https://grantamaterials.ansys.com/material-model-service",
        ),
        (
            "https://test-grantami.awsansys7np.onscale.com/",
            "https://test-grantami.awsansys7np.onscale.com/material-model-service",
        ),
    ],
)
def test_get_mms_api_url(base_url, expected):
    assert get_mms_api_url(base_url) == expected


def test_get_integration_api_url_strips_trailing_slash():
    assert (
        get_integration_api_url("https://grantamaterials.ansys.com/")
        == "https://grantamaterials.ansys.com/integration-service/api/v1"
    )


def test_url_helpers_share_same_host():
    base = "https://test-grantami.awsansys7np.onscale.com"
    assert get_mms_api_url(base).startswith(base)
    assert get_integration_api_url(base).startswith(base)


def test_get_mms_api_url_custom_path():
    assert (
        get_mms_api_url("https://grantami.example.com", mms_api_path="/custom/mms")
        == "https://grantami.example.com/custom/mms"
    )


def test_get_integration_api_url_custom_path():
    assert (
        get_integration_api_url("https://grantami.example.com", integration_api_path="/custom/is")
        == "https://grantami.example.com/custom/is"
    )


def test_resolve_service_api_url_prefers_full_url():
    assert (
        resolve_service_api_url(
            "https://grantami.example.com",
            api_path="/ignored",
            api_url="https://proxy.example.com/integration-service/api/v1",
            default_path=DEFAULT_INTEGRATION_API_PATH,
        )
        == "https://proxy.example.com/integration-service/api/v1"
    )


def test_resolve_service_api_url_uses_custom_path():
    assert (
        resolve_service_api_url(
            "https://grantami.example.com/",
            api_path="/custom/mms",
            default_path=DEFAULT_MMS_API_PATH,
        )
        == "https://grantami.example.com/custom/mms"
    )


def test_build_service_api_url_strips_trailing_slash_from_base():
    assert (
        build_service_api_url("https://grantami.example.com/", DEFAULT_MMS_API_PATH)
        == "https://grantami.example.com/material-model-service"
    )
