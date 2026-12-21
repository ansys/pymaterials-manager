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
from ansys.materials.manager.integrations.lsdyna._ls_dyna_model_data import hardening_curves
from ansys.materials.manager.models import (
    CoefficientofThermalExpansionIsotropic,
    Density,
    ElasticityAnisotropic,
    ElasticityIsotropic,
    IndependentParameter,
    IsotropicHardening,
    IsotropicHardeningVoceLaw,
    Material,
    ModelQualifier,
    ZeroThermalStrainReferenceTemperatureIsotropic,
)

PLASTIC_STRAIN = [0.0, 0.01, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
STRESS = [250.0, 260.0, 280.0, 300.0, 330.0, 350.0, 365.0, 375.0, 382.0, 386.0]
TEMPERATURES = [20.0, 100.0, 200.0]


def _temperature(values=TEMPERATURES):
    return IndependentParameter(name="Temperature", values=Quantity(value=values, units="C"))


def _elasticity(temperature_dependent=False):
    if temperature_dependent:
        return ElasticityIsotropic(
            youngs_modulus=Quantity(value=[210000.0, 200000.0, 190000.0], units="Pa"),
            poissons_ratio=Quantity(value=[0.3, 0.3, 0.31], units=""),
            independent_parameters=[_temperature()],
        )
    return ElasticityIsotropic(
        youngs_modulus=Quantity(value=[210000.0], units="Pa"),
        poissons_ratio=Quantity(value=[0.3], units=""),
    )


def _hardening(temperature_dependent=False):
    strain, stress = PLASTIC_STRAIN, STRESS
    parameters = [IndependentParameter(name="Plastic Strain", values=Quantity(strain, "m m^-1"))]
    if temperature_dependent:
        half = len(strain) // 2
        strain = strain[:half] * 2
        stress = stress[:half] + [value * 0.8 for value in stress[:half]]
        parameters = [
            IndependentParameter(name="Plastic Strain", values=Quantity(strain, "m m^-1")),
            _temperature([20.0] * half + [200.0] * half),
        ]
    return IsotropicHardening(
        stress=Quantity(value=stress, units="Pa"), independent_parameters=parameters
    )


def _voce(temperature_dependent=False, linear=0.0):
    if temperature_dependent:
        return IsotropicHardeningVoceLaw(
            initial_yield_stress=Quantity([250.0, 220.0, 200.0], "Pa"),
            linear_coefficient=Quantity([linear] * 3, "Pa"),
            exponential_coefficient=Quantity([100.0, 80.0, 50.0], "Pa"),
            exponential_saturation_parameter=Quantity([12.0] * 3, ""),
            independent_parameters=[_temperature()],
        )
    return IsotropicHardeningVoceLaw(
        initial_yield_stress=Quantity([250.0], "Pa"),
        linear_coefficient=Quantity([linear], "Pa"),
        exponential_coefficient=Quantity([100.0], "Pa"),
        exponential_saturation_parameter=Quantity([12.0], ""),
    )


def _write(*models, material_id=7, **kwargs):
    material = Material(name="Steel", material_id=material_id, models=list(models))
    return LsDynaWriter([material], **kwargs).write()


def test_multilinear_hardening_constant_uses_piecewise_linear_plasticity():
    density = Density(density=Quantity(value=[7.85e-9], units="kg m^-3"))

    mat, curve = _write(density, _elasticity(), _hardening())

    assert mat.keyword == "MAT"
    assert mat.subkeyword == "024"
    assert (mat.mid, mat.ro, mat.e, mat.pr, mat.sigy) == (7, 7.85e-9, 210000.0, 0.3, 250.0)
    assert mat.lcss == curve.lcid == 1
    assert curve.curves["a1"].tolist() == PLASTIC_STRAIN
    assert curve.curves["o1"].tolist() == STRESS


def test_multilinear_hardening_without_density():
    mat, curve = _write(_elasticity(), _hardening())

    assert mat.subkeyword == "024"
    assert mat.lcss == curve.lcid


def test_multilinear_hardening_requires_stress_values():
    model = _hardening()
    model.stress = None

    with pytest.raises(ValueError, match="Plastic strain and stress values must be set"):
        hardening_curves(model)


def test_multilinear_hardening_over_temperature_uses_a_table():
    mat, table, cold, hot = _write(_elasticity(), _hardening(temperature_dependent=True))

    assert mat.subkeyword == "106"
    assert (table.keyword, table.subkeyword) == ("DEFINE", "TABLE")
    assert mat.lcss == table.tbid
    assert list(table.points.data) == [20.0, 200.0]
    assert cold.curves["o1"].tolist() == STRESS[:5]
    assert hot.curves["o1"].tolist() == pytest.approx([value * 0.8 for value in STRESS[:5]])
    assert len({table.tbid, cold.lcid, hot.lcid}) == 3


def test_temperature_dependent_elasticity_and_expansion_use_curves():
    expansion = CoefficientofThermalExpansionIsotropic(
        coefficient_of_thermal_expansion=Quantity([1e-5, 1.2e-5, 1.3e-5], "C^-1"),
        independent_parameters=[_temperature()],
    )

    mat, young, poisson, hardening, alpha = _write(
        Density(density=Quantity([7.85e-9], "kg m^-3")),
        _elasticity(temperature_dependent=True),
        _hardening(),
        expansion,
    )

    assert mat.subkeyword == "106"
    assert mat.ro == 7.85e-9
    assert (mat.lce, mat.lcpr, mat.lcss, mat.lcalph) == (
        young.lcid,
        poisson.lcid,
        hardening.lcid,
        alpha.lcid,
    )
    assert young.curves["a1"].tolist() == TEMPERATURES
    assert young.curves["o1"].tolist() == [210000.0, 200000.0, 190000.0]
    assert poisson.curves["o1"].tolist() == [0.3, 0.3, 0.31]
    assert alpha.curves["o1"].tolist() == [1e-5, 1.2e-5, 1.3e-5]


def test_constant_expansion_with_hardening_uses_elastic_viscoplastic_thermal():
    expansion = CoefficientofThermalExpansionIsotropic(
        coefficient_of_thermal_expansion=Quantity([1.2e-5], "C^-1")
    )

    mat, _ = _write(_elasticity(), _hardening(), expansion)

    assert mat.subkeyword == "106"
    assert mat.alpha == 1.2e-5


def test_secant_expansion_over_temperature_uses_reference_temperature():
    secant = CoefficientofThermalExpansionIsotropic(
        coefficient_of_thermal_expansion=Quantity([1e-5, 1.2e-5, 1.3e-5], "C^-1"),
        independent_parameters=[_temperature()],
        model_qualifiers=[ModelQualifier(name="Definition", value="Secant")],
    )
    reference = ZeroThermalStrainReferenceTemperatureIsotropic(
        zero_thermal_strain_reference_temperature=Quantity([22.0], "C")
    )

    mat, _, alpha = _write(_elasticity(), _hardening(), secant, reference)

    assert mat.lcalph == -alpha.lcid
    assert mat.tref == 22.0

    with pytest.raises(ValueError, match="reference temperature"):
        _write(_elasticity(), _hardening(), secant)


def test_voce_hardening_constant():
    mat = _write(_elasticity(), _voce())[0]

    assert mat.subkeyword == "106"
    assert (mat.sigy, mat.qr1, mat.cr1) == (250.0, 100.0, 12.0)
    assert mat.e == 210000.0
    assert mat.lcss is None or mat.lcss == 0


def test_voce_hardening_over_temperature_scales_the_parameters():
    mat, sigy, scale = _write(_elasticity(), _voce(temperature_dependent=True))

    assert (mat.qr1, mat.cr1) == (100.0, 12.0)
    assert (mat.lcsigy, mat.lcr) == (sigy.lcid, scale.lcid)
    assert sigy.curves["o1"].tolist() == [250.0, 220.0, 200.0]
    assert scale.curves["o1"].tolist() == [1.0, 0.8, 0.5]


def test_voce_with_linear_term_is_not_supported():
    with pytest.raises(ValueError, match="linear"):
        _write(_elasticity(), _voce(linear=10.0))


def test_temperature_dependent_elasticity_without_hardening_uses_mat_023():
    (mat,) = _write(
        Density(density=Quantity([7.85e-9], "kg m^-3")), _elasticity(temperature_dependent=True)
    )

    assert mat.subkeyword == "023"
    assert (mat.mid, mat.ro) == (7, 7.85e-9)
    table = mat.temperature_points
    assert table["ti"].tolist() == TEMPERATURES
    youngs_modulus = [210000.0, 200000.0, 190000.0]
    poissons_ratio = [0.3, 0.3, 0.31]
    for name in ("eai", "ebi", "eci"):
        assert table[name].tolist() == pytest.approx(youngs_modulus)
    for name in ("prbai", "prcai", "prcbi"):
        assert table[name].tolist() == pytest.approx(poissons_ratio)
    shear_modulus = [
        e / (2.0 * (1.0 + nu)) for e, nu in zip(youngs_modulus, poissons_ratio, strict=True)
    ]
    for name in ("gabi", "gbci", "gcai"):
        assert table[name].tolist() == pytest.approx(shear_modulus)


def test_unsupported_independent_parameter_raises():
    elasticity = ElasticityIsotropic(
        youngs_modulus=Quantity([1.0, 2.0], "Pa"),
        poissons_ratio=Quantity([0.3, 0.3], ""),
        independent_parameters=[
            IndependentParameter(name="Strain Rate", values=Quantity([1.0, 2.0], "s^-1"))
        ],
    )

    with pytest.raises(ValueError, match="Temperature"):
        _write(elasticity, _hardening())


def test_temperature_dependent_anisotropic_elasticity_is_not_supported():
    names = [f"c_{i}{j}" for i in range(1, 7) for j in range(i, 7)]
    anisotropic = ElasticityAnisotropic(
        independent_parameters=[_temperature([20.0, 100.0])],
        **{name: Quantity([1.0, 2.0], "Pa") for name in names},
    )

    with pytest.raises(ValueError, match="needs a hardening model"):
        _write(anisotropic)


def test_curve_ids_are_unique_across_materials_and_configurable():
    materials = [
        Material(name="A", material_id=1, models=[_elasticity(), _hardening()]),
        Material(name="B", material_id=2, models=[_elasticity(), _hardening()]),
    ]

    keywords = LsDynaWriter(materials, first_curve_id=100).write()

    curves = [kw for kw in keywords if kw.subkeyword == "CURVE"]
    assert [curve.lcid for curve in curves] == [100, 101]
    assert [kw.lcss for kw in keywords if kw.subkeyword == "024"] == [100, 101]


def test_write_extends_an_empty_deck():
    from ansys.dyna.core import Deck

    deck = Deck()
    material = Material(name="Steel", material_id=7, models=[_elasticity(), _hardening()])

    assert LsDynaWriter([material]).write(deck) is None
    assert [kw.subkeyword for kw in deck.keywords] == ["024", "CURVE"]


def test_unmapped_models_are_reported():
    expansion_only = CoefficientofThermalExpansionIsotropic(
        coefficient_of_thermal_expansion=Quantity([1.2e-5], "C^-1")
    )

    with pytest.warns(UserWarning, match="CoefficientofThermalExpansionIsotropic"):
        keywords = _write(_elasticity(), expansion_only)

    assert [kw.subkeyword for kw in keywords] == ["001"]


def test_invalid_model_not_used_by_any_keyword_is_only_reported():
    # Without isotropic elasticity no keyword uses the Voce law, so its unsupported linear
    # term is not an error.
    with pytest.warns(UserWarning, match="IsotropicHardeningVoceLaw"):
        keywords = _write(_voce(linear=10.0))

    assert keywords == []


def test_invalid_model_used_by_a_keyword_raises_on_write():
    material = Material(name="Steel", material_id=7, models=[_elasticity(), _voce(linear=10.0)])
    writer = LsDynaWriter([material])

    with pytest.raises(ValueError, match="linear"):
        writer.write()
