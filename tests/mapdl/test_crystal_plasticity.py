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

"""Crystal plasticity (TB,XTAL): MAPDL writing and MatML round trip."""

from ansys.units import Quantity
import pytest

from ansys.materials.manager.integrations import MapdlWriter
from ansys.materials.manager.material_manager import MaterialManager
from ansys.materials.manager.models import (
    CoefficientofThermalExpansionIsotropic,
    CrystalPlasticityFCC,
    CrystalPlasticityHCP,
    ElasticityIsotropic,
    ElasticityOrthotropic,
    IndependentParameter,
    Material,
    ModelQualifier,
)


def _fcc(**overrides) -> CrystalPlasticityFCC:
    values = dict(
        initial_hardness_1=Quantity([16e6], "Pa"),
        hardness_modulus_1=Quantity([180e6], "Pa"),
        saturation_hardness_1=Quantity([148e6], "Pa"),
        hardness_modulus_exponent=Quantity([2.25], ""),
        saturation_hardness_exponent=Quantity([0.0], ""),
        cross_hardness_parameter=Quantity([1.4], ""),
        slip_pre_exponential=Quantity([1e-3], "s^-1"),
        slip_exponent_p=Quantity([0.5], ""),
        slip_exponent_q=Quantity([1.5], ""),
        thermal_to_athermal_ratio=Quantity([0.5], ""),
        activation_energy=Quantity([3e-19], "J"),
        lattice_c_over_a=Quantity([1.0], ""),
    )
    values.update(overrides)
    return CrystalPlasticityFCC(**values)


def _elastic() -> ElasticityIsotropic:
    return ElasticityIsotropic(
        youngs_modulus=Quantity([130e9], "Pa"), poissons_ratio=Quantity([0.3], "")
    )


def _hcp() -> CrystalPlasticityHCP:
    fields = {}
    for i in range(1, 6):
        fields[f"initial_hardness_{i}"] = Quantity([100e6, 80e6], "Pa")
        fields[f"hardness_modulus_{i}"] = Quantity([500e6, 400e6], "Pa")
        fields[f"saturation_hardness_{i}"] = Quantity([300e6, 250e6], "Pa")
    return CrystalPlasticityHCP(
        **fields,
        hardness_modulus_exponent=Quantity([2.0, 2.0], ""),
        saturation_hardness_exponent=Quantity([0.1, 0.1], ""),
        cross_hardness_parameter=Quantity([1.4, 1.4], ""),
        slip_pre_exponential=Quantity([1e-3, 1e-3], "s^-1"),
        slip_exponent_m=Quantity([0.05, 0.06], ""),
        lattice_c_over_a=Quantity([1.587, 1.587], ""),
        independent_parameters=[
            IndependentParameter(name="Temperature", values=Quantity([20.0, 400.0], "C"))
        ],
        model_qualifiers=[ModelQualifier(name="Active Slip Families", value="1,1,1,0,0")],
    )


def test_fcc_constant_mapdl_write():
    cte = CoefficientofThermalExpansionIsotropic(
        coefficient_of_thermal_expansion=Quantity([1.7e-5], "C^-1")
    )
    material = Material(name="Cu", material_id=3, models=[_elastic(), cte, _fcc()])
    g = 130e9 / 1.3  # TB,XTAL: C4-C6 = 2G = E / (1 + nu)
    assert MapdlWriter(materials=[material]).write(crystal_orientations=[(30, 45, 60)]) == [
        "TB,ELASTIC,3,,,OELM\n"
        f"TBDATA,1,130000000000.0,130000000000.0,130000000000.0,{g},{g},{g}\n"
        "TBDATA,7,0.3,0.3,0.3,,,\n"
        "TB,CTE,3,,,\n"
        "TBDATA,1,1.7e-05,1.7e-05,1.7e-05,,,\n"
        "TB,XTAL,3,,,ORIE\n"
        "TBDATA,1,30.0,45.0,60.0,,,\n"
        "TB,XTAL,3,,,NSLFAM\n"
        "TBDATA,1,1,,,,,\n"
        "TB,XTAL,3,,,FORM\n"
        "TBDATA,1,1,,,,,\n"
        "TB,XTAL,3,,,XPARAM\n"
        "TBDATA,1,1,0,3,12,0,1\n"
        "TB,XTAL,3,,,HARD\n"
        "TBDATA,1,16000000.0,180000000.0,148000000.0,2.25,0.0,1.4\n"
        "TB,XTAL,3,,,FLFCC\n"
        "TBDATA,1,0.001,0.5,1.5,0.5,3e-19,1.0\n"
    ]


def _orthotropic() -> ElasticityOrthotropic:
    return ElasticityOrthotropic(
        youngs_modulus_x=Quantity([100e9], "Pa"),
        youngs_modulus_y=Quantity([150e9], "Pa"),
        youngs_modulus_z=Quantity([200e9], "Pa"),
        shear_modulus_xy=Quantity([30e9], "Pa"),
        shear_modulus_yz=Quantity([55e9], "Pa"),
        shear_modulus_xz=Quantity([70e9], "Pa"),
        poissons_ratio_xy=Quantity([0.3], ""),
        poissons_ratio_yz=Quantity([0.25], ""),
        poissons_ratio_xz=Quantity([0.2], ""),
    )


def test_orthotropic_crystal_elasticity_writes_twice_the_shear_moduli():
    material = Material(name="Ti", material_id=2, models=[_orthotropic(), _fcc()])
    text = MapdlWriter(materials=[material]).write()[0]
    assert (
        "TB,ELASTIC,2,,,OELM\n"
        "TBDATA,1,100000000000.0,150000000000.0,200000000000.0,"
        "60000000000.0,110000000000.0,140000000000.0\n"
        "TBDATA,7,0.3,0.25,0.2,,,\n"
    ) in text


def test_shear_factor_only_for_crystal_plasticity():
    """Without TB,XTAL the orthotropic elasticity keeps the plain shear moduli."""
    text = MapdlWriter(
        materials=[Material(name="Ortho", material_id=1, models=[_orthotropic()])]
    ).write()[0]
    assert "XTAL" not in text
    assert "30000000000.0" in text
    assert "60000000000.0" not in text


def test_defaults_and_options():
    fcc = _fcc(
        model_qualifiers=[
            ModelQualifier(name="Formulation", value="Exponential"),
            ModelQualifier(name="Slip Family Hardening", value="No"),
            ModelQualifier(name="Orientation Transformation", value="Transformed"),
        ],
    )
    text = MapdlWriter(
        materials=[Material(name="g", material_id=5, models=[_elastic(), fcc])]
    ).write()[0]
    assert "TB,XTAL,5,,,ORIE\nTBDATA,1,0.0,0.0,0.0,,,\n" in text  # default orientation
    assert "TB,XTAL,5,,,FORM\nTBDATA,1,2,,,,,\n" in text
    assert "TB,XTAL,5,,,XPARAM\nTBDATA,1,1,1,5,12,1,1\n" in text  # grain ID = material ID
    assert "MP," not in text  # elasticity written as TB,ELASTIC only
    assert "<" not in text  # no placeholder left


def test_one_material_per_grain():
    """The same material written once per grain, each with its own orientation and grain ID."""
    copper = Material(name="Cu", material_id=1, models=[_elastic(), _fcc()])
    texts = MapdlWriter(materials=[copper]).write(
        material_names=["Cu"] * 3,
        material_ids=[2, 3, 4],
        crystal_orientations=[(10, 20, 30), None, (0, 90, 0)],
        grain_ids=[1, 2, None],
    )
    assert "TB,XTAL,2,,,ORIE\nTBDATA,1,10.0,20.0,30.0,,,\n" in texts[0]
    assert "TB,XTAL,2,,,XPARAM\nTBDATA,1,1,0,1,12,0,1\n" in texts[0]
    assert "TB,XTAL,3,,,ORIE\nTBDATA,1,0.0,0.0,0.0,,,\n" in texts[1]
    assert "TB,XTAL,3,,,XPARAM\nTBDATA,1,1,0,2,12,0,1\n" in texts[1]
    assert "TB,XTAL,4,,,ORIE\nTBDATA,1,0.0,90.0,0.0,,,\n" in texts[2]
    assert "TB,XTAL,4,,,XPARAM\nTBDATA,1,1,0,4,12,0,1\n" in texts[2]
    assert all("TB,ELASTIC," in t for t in texts)


def test_grain_arguments_validation():
    copper = Material(name="Cu", material_id=1, models=[_elastic(), _fcc()])
    steel = Material(name="Steel", material_id=2, models=[_elastic()])
    writer = MapdlWriter(materials=[copper, steel])
    with pytest.raises(ValueError, match="one entry per written material"):
        writer.write(crystal_orientations=[(0, 0, 0)])
    with pytest.raises(ValueError, match="'Steel', which has no crystal plasticity"):
        writer.write(crystal_orientations=[(0, 0, 0), (1, 2, 3)])
    texts = writer.write(crystal_orientations=[(1, 2, 3), None])
    assert "TBDATA,1,1.0,2.0,3.0,,," in texts[0]
    assert texts[1].startswith("MP,EX,2,")


def test_hcp_temperature_dependent_mapdl_write():
    material = Material(name="Ti", material_id=4, models=[_elastic(), _hcp()])
    text = MapdlWriter(materials=[material]).write()[0]
    assert "TB,XTAL,4,,,NSLFAM\nTBDATA,1,5,,,,,\n" in text
    assert "TB,XTAL,4,,,XPARAM\nTBDATA,1,2,0,4,30,0,1\nTBDATA,7,1,1,0,0,,\n" in text
    assert "TB,XTAL,4,,,HARD\nTBFIELD,TEMP,20.0, ! C\n" in text
    assert text.count("TBFIELD,TEMP,400.0, ! C\n") == 2  # HARD and FLHCP
    assert "TB,XTAL,4,,,FLHCP\nTBFIELD,TEMP,20.0, ! C\nTBDATA,1,0.001,0.05,1.587,,,\n" in text


def test_missing_elasticity_or_parameter_raises():
    with pytest.raises(ValueError, match="no isotropic or orthotropic elasticity"):
        MapdlWriter(materials=[Material(name="m", material_id=1, models=[_fcc()])])
    with pytest.raises(ValueError, match="slip_exponent_q"):
        MapdlWriter(
            materials=[
                Material(name="m", material_id=1, models=[_elastic(), _fcc(slip_exponent_q=None)])
            ]
        )


def test_qualifier_validation():
    with pytest.raises(ValueError, match="Formulation"):
        _fcc(model_qualifiers=[ModelQualifier(name="Formulation", value="Linear")])
    bad = CrystalPlasticityHCP(
        model_qualifiers=[ModelQualifier(name="Active Slip Families", value="1,1")]
    )
    with pytest.raises(ValueError, match="5 comma separated"):
        bad.active_slip_families()


def test_matml_round_trip(tmp_path):
    fcc = _fcc()
    manager = MaterialManager()
    manager.add_material(Material(name="Cu", models=[_elastic(), fcc], guid="cu"))
    manager.add_material(Material(name="Ti", models=[_elastic(), _hcp()], guid="ti"))
    path = tmp_path / "crystal_plasticity.xml"
    manager.write_to_matml(path, ["Cu", "Ti"])

    reread = MaterialManager()
    reread.read_from_matml(path)
    for name, original in (("Cu", fcc), ("Ti", _hcp())):
        model = next(m for m in reread.get_material(name).models if m.name == "Crystal Plasticity")
        assert type(model) is type(original)
        for field in type(original).model_fields:
            value = getattr(original, field)
            if isinstance(value, Quantity):
                assert list(getattr(model, field).value) == list(value.value), field
        assert {q.name: q.value for q in model.model_qualifiers} == {
            q.name: q.value for q in original.model_qualifiers
        }
    ti = next(m for m in reread.get_material("Ti").models if m.name == "Crystal Plasticity")
    assert [p.name for p in ti.independent_parameters] == ["Temperature"]
