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

from collections.abc import Iterator
import os

import pytest

from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials, GrantaMmsClient


@pytest.fixture(scope="session")
def grantami_connection():
    """Create an on-premises connection from integration-test settings."""
    base_url = os.getenv("TEST_GRANTA_MI_URL")
    auth_base_url = os.getenv("TEST_GRANTA_MI_AUTH_URL")
    username = os.getenv("TEST_GRANTA_MI_USER")
    password = os.getenv("TEST_GRANTA_MI_PASS")
    if not base_url or not username or not password:
        pytest.skip(
            "Set TEST_GRANTA_MI_URL, TEST_GRANTA_MI_USER, and TEST_GRANTA_MI_PASS "
            "to run live Granta MI tests."
        )

    connection = ConnectedMaterials.on_premises(base_url, auth_base_url=auth_base_url)
    connection.with_credentials(username, password)
    return connection


@pytest.fixture(scope="session")
def grantami_mms_client(grantami_connection) -> Iterator[GrantaMmsClient]:
    """Create an MMS client using TEST_GRANTA_MI_* integration-test settings."""
    mms_api_url = os.getenv("TEST_GRANTA_MI_MMS_URL")
    builder = grantami_connection.mms()
    if mms_api_url:
        builder.with_mms_api_url(mms_api_url)
    client = builder.connect()
    try:
        yield client
    finally:
        client.close()
