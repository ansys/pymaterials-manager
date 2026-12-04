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

from ansys.units import Quantity
import pytest

from ansys.materials.manager.integrations import LsDynaWriter
from ansys.materials.manager.models import (
    CoefficientofThermalExpansionOrthotropic,
    Density,
    ElasticityOrthotropic,
    IndependentParameter,
    Material,
    SpecificHeat,
    ThermalConductivityIsotropic,
    ThermalConductivityOrthotropic,
)

TEMPERATURES = [20.0, 100.0, 200.0]


def _temperature(values=TEMPERATURES):
    return IndependentParameter(name="Temperature", values=Quantity(value=values, units="C"))


def _orthotropic(temperature_dependent=False):
    scale = [1.0, 0.9, 0.8] if temperature_dependent else [1.0]
    return ElasticityOrthotropic(
        youngs_modulus_x=Quantity([1000.0 * s for s in scale], "Pa"),
        youngs_modulus_y=Quantity([2000.0 * s for s in scale], "Pa"),
        youngs_modulus_z=Quantity([3000.0 * s for s in scale], "Pa"),
        shear_modulus_xy=Quantity([100.0 * s for s in scale], "Pa"),
        shear_modulus_yz=Quantity([200.0 * s for s in scale], "Pa"),
        shear_modulus_xz=Quantity([300.0 * s for s in scale], "Pa"),
        poissons_ratio_xy=Quantity([0.1] * len(scale), ""),
        poissons_ratio_yz=Quantity([0.2] * len(scale), ""),
        poissons_ratio_xz=Quantity([0.3] * len(scale), ""),
        independent_parameters=[_temperature()] if temperature_dependent else None,
    )


def _write(*models):
    return LsDynaWriter([Material(name="M", material_id=5, models=list(models))]).write()


def test_temperature_dependent_orthotropic_elasticity_uses_mat_023():
    (mat,) = _write(Density(density=Quantity([1.5], "kg m^-3")), _orthotropic(True))

    assert mat.subkeyword == "023"
    assert (mat.mid, mat.ro) == (5, 1.5)
    table = mat.temperature_points
    assert table["ti"].tolist() == TEMPERATURES
    assert table["eai"].tolist() == pytest.approx([1000.0, 900.0, 800.0])
    assert table["gcai"].tolist() == pytest.approx([300.0, 270.0, 240.0])
    # Minor Poisson's ratios: nu_ba = nu_ab * E_b / E_a.
    assert table["prbai"].tolist() == pytest.approx([0.1 * 2.0] * 3)
    assert table["prcbi"].tolist() == pytest.approx([0.2 * 3.0 / 2.0] * 3)
    assert table["prcai"].tolist() == pytest.approx([0.3 * 3.0] * 3)


def test_temperature_dependent_minor_poissons_ratios_follow_the_moduli():
    elasticity = _orthotropic(True)
    elasticity.youngs_modulus_y = Quantity([2000.0, 1000.0, 500.0], "Pa")

    (mat,) = _write(elasticity)

    table = mat.temperature_points
    assert table["prbai"].tolist() == pytest.approx([0.1 * 2.0, 0.1 * 1.0 / 0.9, 0.1 * 0.5 / 0.8])
    assert table["prcbi"].tolist() == pytest.approx([0.2 * 3.0 / 2.0, 0.2 * 2.7, 0.2 * 4.8])


def test_orthotropic_thermal_expansion_is_merged_on_the_temperature_grid():
    expansion = CoefficientofThermalExpansionOrthotropic(
        coefficient_of_thermal_expansion_x=Quantity([1e-5, 3e-5], "C^-1"),
        coefficient_of_thermal_expansion_y=Quantity([2e-5, 4e-5], "C^-1"),
        coefficient_of_thermal_expansion_z=Quantity([3e-5, 5e-5], "C^-1"),
        independent_parameters=[_temperature([20.0, 200.0])],
    )

    (mat,) = _write(_orthotropic(True), expansion)

    table = mat.temperature_points
    assert table["ti"].tolist() == TEMPERATURES
    assert table["aai"].tolist() == pytest.approx([1e-5, 1.0e-5 + 2e-5 * 80 / 180, 3e-5])
    assert table["aci"].tolist() == pytest.approx(  # codespell:ignore aci
        [3e-5, 3e-5 + 2e-5 * 80 / 180, 5e-5]
    )


def test_constant_orthotropic_elasticity_keeps_mat_002():
    (mat,) = _write(_orthotropic())

    assert mat.subkeyword == "002"
    assert mat.ea == 1000.0


def test_constant_thermal_properties_use_thermal_isotropic():
    conductivity = ThermalConductivityIsotropic(
        thermal_conductivity=Quantity([45.0], "W m^-1 C^-1")
    )
    heat = SpecificHeat(specific_heat=Quantity([480.0], "J kg^-1 C^-1"))

    (mat,) = _write(conductivity, heat)

    assert mat.keyword == "MAT"
    assert mat.subkeyword == "THERMAL_ISOTROPIC"
    assert (mat.tmid, mat.tc, mat.hc) == (5, 45.0, 480.0)


def test_temperature_dependent_thermal_properties_use_curves():
    conductivity = ThermalConductivityIsotropic(
        thermal_conductivity=Quantity([45.0, 40.0, 35.0], "W m^-1 C^-1"),
        independent_parameters=[_temperature()],
    )
    heat = SpecificHeat(specific_heat=Quantity([480.0], "J kg^-1 C^-1"))

    mat, tc_curve, hc_curve = _write(conductivity, heat)

    assert mat.subkeyword == "THERMAL_ISOTROPIC_TD_LC"
    assert mat.tclc == tc_curve.lcid or mat.tclc == hc_curve.lcid
    curves = {curve.lcid: curve for curve in (tc_curve, hc_curve)}
    assert curves[mat.tclc].curves["o1"].tolist() == [45.0, 40.0, 35.0]
    constant_curve = curves[mat.hclc].curves
    assert constant_curve["a1"].tolist() == [20.0, 200.0]
    assert constant_curve["o1"].tolist() == [480.0, 480.0]


def test_orthotropic_thermal_conductivity():
    conductivity = ThermalConductivityOrthotropic(
        thermal_conductivity_x=Quantity([1.0], "W m^-1 C^-1"),
        thermal_conductivity_y=Quantity([2.0], "W m^-1 C^-1"),
        thermal_conductivity_z=Quantity([3.0], "W m^-1 C^-1"),
    )

    (mat,) = _write(conductivity)

    assert mat.subkeyword == "THERMAL_ORTHOTROPIC"
    assert (mat.k1, mat.k2, mat.k3) == (1.0, 2.0, 3.0)

    varying = ThermalConductivityOrthotropic(
        thermal_conductivity_x=Quantity([1.0, 1.5, 2.0], "W m^-1 C^-1"),
        thermal_conductivity_y=Quantity([2.0, 2.5, 3.0], "W m^-1 C^-1"),
        thermal_conductivity_z=Quantity([3.0, 3.5, 4.0], "W m^-1 C^-1"),
        independent_parameters=[_temperature()],
    )

    mat, *curves = _write(varying)

    assert mat.subkeyword == "THERMAL_ORTHOTROPIC_TD_LC"
    assert sorted([mat.lck1, mat.lck2, mat.lck3]) == [curve.lcid for curve in curves]
