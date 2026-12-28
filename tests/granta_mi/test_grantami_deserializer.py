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

import json

from ansys.grantami.integrationcore_openapi.integration.models import SequencedData
import pytest

from ansys.materials.manager.integrations.granta_mi._exceptions import GrantaMIError
from ansys.materials.manager.integrations.granta_mi._grantami_deserializer import (
    deserialize_export_payload,
    deserialize_granta_model,
    deserialize_session_data,
)

from .common import density_model_section, minimal_json


def test_deserialize_export_payload_returns_model_export_response():
    payload = minimal_json(models=[density_model_section(7850.0)])
    result = deserialize_export_payload(payload)
    assert result.materials[0].material_name == "Steel"


def test_deserialize_session_data_parses_sequenced_json():
    inner = minimal_json(name="Aluminum", material_id="al-1", models=[])
    data = SequencedData(id=1, value=json.dumps(inner))
    result = deserialize_session_data(data)
    assert result.materials[0].material_name == "Aluminum"


def test_deserialize_session_data_invalid_json_raises_granta_mi_error():
    data = SequencedData(id=1, value="not-json")
    with pytest.raises(GrantaMIError, match="could not be parsed as JSON"):
        deserialize_session_data(data)


def test_deserialize_session_data_malformed_payload_raises_granta_mi_error():
    data = SequencedData(id=1, value=json.dumps({"materials": "not-an-array"}))
    with pytest.raises(GrantaMIError, match="could not be deserialized"):
        deserialize_session_data(data)


def test_deserialize_granta_model_passes_through_typed_object():
    export = deserialize_export_payload(minimal_json(models=[density_model_section(1.0)]))
    model = export.materials[0].models[0]
    assert deserialize_granta_model(model) is model


def test_deserialize_granta_model_deserializes_dict():
    section = density_model_section(7850.0)
    result = deserialize_granta_model(section)
    assert result.model_id == "density"
