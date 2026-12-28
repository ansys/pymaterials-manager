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

"""Integration-style unit tests linking MMS export to GrantaMaterialReader."""

import pytest

from ansys.materials.manager.integrations._common import ModelInfo
from ansys.materials.manager.integrations.granta_mi._granta_model_map import (
    MATERIAL_MODEL_MAP,
    MODEL_ID_MAP,
)
from ansys.materials.manager.integrations.granta_mi.granta_material_reader import (
    GrantaMaterialReader,
)
from ansys.materials.manager.models._material_models.density import Density

from .common import density_model_section, minimal_export


@pytest.mark.usefixtures("_clean_model_maps")
def test_mms_export_response_converts_to_materials():
    MODEL_ID_MAP["density"] = Density
    MATERIAL_MODEL_MAP[Density] = ModelInfo(labels=["Density"], attributes=["density"])

    export = minimal_export(models=[density_model_section(7850.0)])
    materials = GrantaMaterialReader(export).convert_materials()

    assert "mat-1" in materials
    assert materials["mat-1"].models[0].__class__ is Density
