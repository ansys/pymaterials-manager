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

from pathlib import Path
import runpy
from unittest.mock import MagicMock

from ansys.openapi.common import OIDCSessionBuilder
from ansys.openapi.common._oidc import OIDCSessionFactory
import pytest
import requests

from ansys.materials.manager import MaterialManager
from ansys.materials.manager.integrations.granta_mi import CloudConnection, OnPremisesConnection
from ansys.materials.manager.models import Material


@pytest.mark.parametrize(
    ("filename", "entry_point", "base_url"),
    [
        (
            "00_cloud_material_picker.py",
            "from_granta_material_picker",
            "https://test-grantami.awsansys7np.onscale.com",
        ),
        (
            "01_on_premises_mms_export.py",
            "from_granta_mms",
            "https://grantami.example.com",
        ),
        (
            "02_on_premises_material_picker.py",
            "from_granta_material_picker",
            "https://grantami.example.com",
        ),
    ],
)
@pytest.mark.parametrize("has_materials", [True, False])
def test_examples_run_without_network(monkeypatch, filename, entry_point, base_url, has_materials):
    manager = MagicMock(spec=MaterialManager)
    manager.materials = {"Steel": Material(name="Steel")} if has_materials else {}
    import_materials = MagicMock(return_value=manager)
    monkeypatch.setattr(MaterialManager, entry_point, import_materials)
    oidc_factory = MagicMock()
    monkeypatch.setattr(OIDCSessionFactory, "from_unauthorized_response", oidc_factory)
    authorized_connections = []

    def authorize(builder):
        authorized_connections.append(builder._client_factory)
        return builder._client_factory

    monkeypatch.setattr(OIDCSessionBuilder, "authorize", authorize)
    autologon_connections = []

    def autologon(connection):
        autologon_connections.append(connection)
        return connection

    monkeypatch.setattr(OnPremisesConnection, "with_autologon", autologon)
    unauthorized = requests.Response()
    unauthorized.status_code = 401
    unauthorized.url = f"{base_url}/mi_servicelayer/Health/v2.svc"
    request = MagicMock(
        return_value=unauthorized,
        side_effect=None
        if filename == "02_on_premises_material_picker.py"
        else AssertionError("Unexpected network call"),
    )
    monkeypatch.setattr(requests.Session, "request", request)

    path = Path(__file__).resolve().parents[2].joinpath("examples", "grantami", filename)
    runpy.run_path(str(path))

    import_materials.assert_called_once()
    connection = import_materials.call_args.kwargs["connection"]
    assert isinstance(
        connection,
        CloudConnection if filename == "00_cloud_material_picker.py" else OnPremisesConnection,
    )
    assert connection.base_url == base_url
    if filename == "01_on_premises_mms_export.py":
        assert autologon_connections == [connection]
    if filename == "02_on_premises_material_picker.py":
        oidc_factory.assert_called_once()
        request.assert_called_once_with("GET", unauthorized.url, params=None, allow_redirects=True)
        assert oidc_factory.call_args.args[1] is unauthorized
        assert authorized_connections == [connection]
    if filename != "02_on_premises_material_picker.py" and has_materials:
        manager.write_to_matml.assert_called_once()
    else:
        manager.write_to_matml.assert_not_called()
