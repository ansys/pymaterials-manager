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

"""Deserialize Granta MI session payloads into material model service types."""

import json

from ansys.grantami.integrationcore_openapi.integration.models import SequencedData
import ansys.grantami.integrationcore_openapi.material_models.models as material_models
from ansys.grantami.integrationcore_openapi.material_models.models import (
    MaterialModel as GrantaMaterialModel,
)
from ansys.grantami.integrationcore_openapi.material_models.models import (
    ModelExportResponse,
)
from ansys.openapi.common import Deserializer, ModelRegistry

from ._exceptions import GrantaMIError

_registry = ModelRegistry()
_registry.register_module(material_models)
_deserializer = Deserializer(_registry)


def deserialize_granta_model(model_data: GrantaMaterialModel | dict) -> GrantaMaterialModel:
    """
    Deserialize a raw model section dict when tests pass JSON-shaped data.

    Returns
    -------
    GrantaMaterialModel
        Typed model section.
    """
    if isinstance(model_data, dict):
        return _deserializer.deserialize(model_data, "MaterialModel")
    return model_data


def deserialize_export_payload(payload: dict) -> ModelExportResponse:
    """
    Deserialize a material export JSON object into a :class:`ModelExportResponse`.

    Parameters
    ----------
    payload : dict
        Parsed JSON object containing a ``materials`` array.

    Returns
    -------
    ModelExportResponse
        Typed export response from the Material Model Service schema.
    """
    return _deserializer.deserialize(payload, "ModelExportResponse")


def deserialize_session_data(sequenced_data: SequencedData) -> ModelExportResponse:
    """
    Deserialize the JSON string carried in a session :class:`SequencedData` response.

    Parameters
    ----------
    sequenced_data : SequencedData
        Integration-service response from ``sessions_uid_data_get``.

    Returns
    -------
    ModelExportResponse
        Typed material export payload.

    Raises
    ------
    GrantaMIError
        If the ``value`` field cannot be parsed as JSON or deserialized.
    """
    try:
        payload = json.loads(sequenced_data.value)
    except json.JSONDecodeError as exc:
        raise GrantaMIError(
            "The Granta MI session response contained a 'value' field that could not "
            "be parsed as JSON. The server response may be malformed."
        ) from exc
    try:
        return deserialize_export_payload(payload)
    except (TypeError, KeyError, ValueError) as exc:
        raise GrantaMIError(
            "The Granta MI session response could not be deserialized into material data. "
            "The server response may be malformed."
        ) from exc
