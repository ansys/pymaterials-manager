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

"""Visitor wiring of the LS-DYNA writer."""

from ansys.units import Quantity
import pytest

from ansys.materials.manager.integrations import LsDynaWriter
from ansys.materials.manager.integrations.base_visitor import _visit_registry
from ansys.materials.manager.integrations.lsdyna._ls_dyna_model_map import MATERIAL_MODEL_MAP
from ansys.materials.manager.integrations.material_model_writer_visitor import (
    UnsupportedMaterialModelError,
)
from ansys.materials.manager.models import MaterialModel, TensileStrengthUltimate


def test_every_mapped_model_has_its_own_visit_handler():
    registry = _visit_registry(LsDynaWriter)

    assert MaterialModel not in registry, "LS-DYNA models must not rely on a catch-all handler."
    assert set(MATERIAL_MODEL_MAP) <= set(registry)


def test_unmapped_model_has_no_visit_handler():
    model = TensileStrengthUltimate(tensile_strength_ultimate=Quantity([1.0], "Pa"))
    writer = LsDynaWriter([])

    assert not writer.is_supported(model)
    with pytest.raises(UnsupportedMaterialModelError):
        model.accept(writer, material_name="M")
