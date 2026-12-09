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

"""
Granta MI Connected Materials integration.

Public clients:

- :class:`ConnectedMaterials` — factory for cloud and on-premises deployments
- :class:`CloudConnection` — picker access for hosted deployments
- :class:`OnPremisesConnection` — picker and MMS access for on-premises deployments
- :class:`GrantaPickerClient` — Material Picker via the Integration Service
- :class:`GrantaMmsClient` — direct export via the Material Model Service
- :class:`GrantaMaterialReader` — converts export payloads to :class:`~.Material` objects

Internal ``_grantami_*`` modules hold OIDC presets, URL helpers, and deserialization.

High-level entry points live on :class:`~ansys.materials.manager.material_manager.MaterialManager`:

- :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_material_picker` — Material Picker flow
- :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_mms`

Requires the ``grantami`` extra::

    pip install ansys-materials-manager[grantami]
"""

from __future__ import annotations

import importlib
import sys
from typing import Any

if sys.version_info < (3, 12):
    raise ImportError("The Granta MI integration requires Python 3.12 or later.")

_MISSING: list[str] = []
try:
    import ansys.grantami.integrationcore_openapi
except ImportError:
    _MISSING.append("ansys-grantami-integrationcore-openapi")

try:
    import ansys.openapi.common
except ImportError:
    _MISSING.append("ansys-openapi-common")

if _MISSING:
    raise ImportError(
        f"The following packages are required to use the Granta MI integration but are not "
        f"installed: {', '.join(_MISSING)}. "
        f"Install them with: pip install ansys-materials-manager[grantami]"
    )

__all__ = [
    "DEFAULT_INTEGRATION_API_PATH",
    "DEFAULT_MATERIAL_PICKER_PATH",
    "DEFAULT_MMS_API_PATH",
    "CloudConnection",
    "ConnectedMaterials",
    "GrantaMaterialReader",
    "GrantaMmsClient",
    "GrantaPickerClient",
    "OnPremisesConnection",
]

_LAZY_IMPORTS: dict[str, tuple[str, str]] = {
    "ConnectedMaterials": ("_connection", "ConnectedMaterials"),
    "CloudConnection": ("_connection", "CloudConnection"),
    "OnPremisesConnection": ("_connection", "OnPremisesConnection"),
    "DEFAULT_INTEGRATION_API_PATH": ("_grantami_urls", "DEFAULT_INTEGRATION_API_PATH"),
    "DEFAULT_MATERIAL_PICKER_PATH": ("_grantami_urls", "DEFAULT_MATERIAL_PICKER_PATH"),
    "DEFAULT_MMS_API_PATH": ("_grantami_urls", "DEFAULT_MMS_API_PATH"),
    "GrantaMaterialReader": ("granta_material_reader", "GrantaMaterialReader"),
    "GrantaMmsClient": ("granta_mms_client", "GrantaMmsClient"),
    "GrantaPickerClient": ("granta_session_client", "GrantaPickerClient"),
}


def __getattr__(name: str) -> Any:
    if name in _LAZY_IMPORTS:
        module_name, attr_name = _LAZY_IMPORTS[name]
        module = importlib.import_module(f"{__name__}.{module_name}")
        value = getattr(module, attr_name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
