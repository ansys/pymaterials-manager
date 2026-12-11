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

from ansys.materials.manager.material_manager import MaterialManager
from ansys.materials.manager.models.material import Material


def test_mapdl_import_disambiguates_names(monkeypatch, caplog):
    existing = Material(name="Steel", material_id=7, guid="existing")
    first = Material(name="Steel", material_id=1, guid="guid-1")
    second = Material(name="Steel", material_id=2, guid="guid-2")
    manager = MaterialManager()
    manager.add_material(existing)
    monkeypatch.setattr(
        "ansys.materials.manager.material_manager.read_mapdl",
        lambda client: {"first": first, "second": second},
    )

    manager.read_from_mapdl_session(None)

    assert manager.materials == {
        "Steel": existing,
        "Steel (guid-1)": first,
        "Steel (guid-2)": second,
    }
    assert (existing.mat_id, first.mat_id, second.mat_id) == (7, 1, 2)
    assert "Steel (guid-1)" in caplog.text
    assert "Steel (guid-2)" in caplog.text


def test_matml_reimport_disambiguates_existing_names(caplog):
    path = Path(__file__).resolve().parent.parent / "data" / "matml_unittest_elasticity.xml"
    manager = MaterialManager()
    manager.read_from_matml(path)
    originals = manager.materials.copy()

    manager.read_from_matml(path)

    assert len(manager.materials) == 2 * len(originals)
    for name, material in originals.items():
        assert manager.materials[name] is material
        imported = next(m for m in manager.materials.values() if m.name.startswith(f"{name} ("))
        assert imported.name == f"{name} ({imported.guid})"
        assert manager.materials[imported.name] is imported
        assert imported.name in caplog.text
