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

import uuid

from ansys.materials.manager import MaterialManager
from ansys.materials.manager.integrations import MatmlReader
from ansys.materials.manager.models import Material


def test_material_without_guid_gets_generated_guid():
    guid = Material("A").guid
    assert guid is not None
    assert uuid.UUID(guid)


def test_material_keeps_explicit_guid():
    guid = str(uuid.uuid4())
    assert Material("A", guid=guid).guid == guid


def test_roundtrip_preserves_guids(tmp_path):
    guid = str(uuid.uuid4())
    manager = MaterialManager()
    manager.add_material(Material("A"))
    manager.add_material(Material("B", guid=guid))
    path = tmp_path / "materials.xml"
    manager.write_to_matml(path)

    reader = MatmlReader(path)
    reader.convert_matml_materials()
    assert set(reader._transfer_ids) == {"A", "B"}
    assert reader._transfer_ids["B"] == guid


def test_reader_generates_transfer_id_for_material_missing_from_transfer_section(tmp_path):
    manager = MaterialManager()
    manager.add_material(Material("A", guid=str(uuid.uuid4())))
    manager.add_material(Material("B", guid=str(uuid.uuid4())))
    path = tmp_path / "materials.xml"
    manager.write_to_matml(path)

    # Drop B from the transfer section, as older writers did for materials without a guid.
    text = path.read_text(encoding="utf8")
    start = text.index("<Material>", text.index("<ANSYSWBTransferData>") + 1)
    start = text.index("<Material>", start + 1)
    end = text.index("</Material>", start) + len("</Material>")
    path.write_text(text[:start] + text[end:], encoding="utf8")

    reader = MatmlReader(path)
    assert set(reader._transfer_ids) == {"A", "B"}
    assert all(reader._transfer_ids.values())
