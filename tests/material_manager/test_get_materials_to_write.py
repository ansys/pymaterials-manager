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

from ansys.materials.manager.material_manager import MaterialManager
from ansys.materials.manager.models.material import Material


def test_material_manager_imports_without_grantami_extra():
    """Granta MI types must not be resolved at import time when the extra is absent."""
    from ansys.materials.manager import material_manager

    assert material_manager.MaterialManager is MaterialManager
    assert "Connection" not in material_manager.__dict__


def test_get_materials_to_write_without_names_returns_list():
    manager = MaterialManager()
    steel = Material(name="Steel", models=[])
    aluminum = Material(name="Aluminum", models=[])
    manager.add_material(steel)
    manager.add_material(aluminum)

    materials = manager._get_materials_to_write(None)

    assert isinstance(materials, list)
    assert {material.name for material in materials} == {"Steel", "Aluminum"}


def test_get_materials_to_write_with_names_returns_list():
    manager = MaterialManager()
    manager.add_material(Material(name="Steel", models=[]))
    manager.add_material(Material(name="Aluminum", models=[]))

    materials = manager._get_materials_to_write(["Steel"])

    assert isinstance(materials, list)
    assert [material.name for material in materials] == ["Steel"]
