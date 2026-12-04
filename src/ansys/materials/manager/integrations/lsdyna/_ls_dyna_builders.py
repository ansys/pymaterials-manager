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

"""Builders for the LS-DYNA keywords that need curves, tables or several material models."""

import numpy as np

from ...models import MaterialModel
from ...models._common import _DynaKeywordBase

TEMPERATURE = "Temperature"
PLASTIC_STRAIN = "Plastic Strain"


def _kwd():
    """Return the dyna-core keywords module, loading dyna-core on first use."""
    from ansys.dyna.core import keywords as kwd

    return kwd


class CurveRegistry:
    """
    Allocate ``*DEFINE_CURVE`` and ``*DEFINE_TABLE`` ids and collect the keywords.

    LS-DYNA load curves and tables share a single id space, so one registry is shared by
    all the materials of a writer.

    Parameters
    ----------
    first_id : int
        First id handed out.
    """

    def __init__(self, first_id: int = 1):
        self._next_id = first_id
        self._keywords: list[_DynaKeywordBase] = []

    def _allocate(self) -> int:
        allocated = self._next_id
        self._next_id += 1
        return allocated

    def _curve_keyword(self, x, y):
        import pandas as pd

        curve = _kwd().DefineCurve(lcid=self._allocate())
        curve.curves = pd.DataFrame({"a1": np.asarray(x, float), "o1": np.asarray(y, float)})
        return curve

    def curve(self, x, y) -> int:
        """Add a ``*DEFINE_CURVE`` and return its id."""
        x, y = _sorted_unique(x, y)
        curve = self._curve_keyword(x, y)
        self._keywords.append(curve)
        return curve.lcid

    def table(self, values, curves_xy) -> int:
        """Add a ``*DEFINE_TABLE`` with one curve per value and return the table id."""
        table_id = self._allocate()
        curves = [self._curve_keyword(*_sorted_unique(x, y)) for x, y in curves_xy]
        table = _kwd().DefineTable(tbid=table_id)
        table.points.data = [float(value) for value in values]
        self._keywords.append(table)
        self._keywords.extend(curves)
        return table.tbid

    def drain(self) -> list[_DynaKeywordBase]:
        """Return the collected keywords and forget them."""
        keywords, self._keywords = self._keywords, []
        return keywords


def _sorted_unique(x, y) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    if len(np.unique(x)) != len(x):
        raise ValueError("LS-DYNA curves need strictly increasing abscissa values.")
    return x, y


def _values(quantity) -> np.ndarray | None:
    if quantity is None:
        return None
    return np.atleast_1d(np.asarray(quantity.value, dtype=float))


def temperatures(model: MaterialModel) -> np.ndarray | None:
    """
    Return the temperature grid of a model, or ``None`` if its data are constant.

    Raises
    ------
    ValueError
        If the model depends on something other than the temperature.
    """
    parameters = model.independent_parameters or []
    unsupported = [parameter.name for parameter in parameters if parameter.name != TEMPERATURE]
    if unsupported or len(parameters) > 1:
        raise ValueError(
            f"LS-DYNA writer only supports '{TEMPERATURE}' as independent parameter of "
            f"'{model.__class__.__name__}', got {[parameter.name for parameter in parameters]}."
        )
    if not parameters:
        return None
    grid = _values(parameters[0].values)
    return grid if grid is not None and grid.size > 1 else None


def constant(model: MaterialModel, attribute: str) -> float | None:
    """Return the constant value of a model attribute, or ``None`` if it is not set."""
    values = _values(getattr(model, attribute))
    if values is None:
        return None
    if not np.all(values == values[0]):
        raise ValueError(
            f"LS-DYNA cannot represent a varying '{attribute}' for '{model.__class__.__name__}'."
        )
    return float(values[0])


def _property(model: MaterialModel, attribute: str, grid: np.ndarray | None):
    """Return ``(scalar, curve_values)`` of an attribute depending on the model grid."""
    values = _values(getattr(model, attribute))
    if values is None:
        return None, None
    if grid is None:
        return constant(model, attribute), None
    if values.size != grid.size:
        raise ValueError(
            f"'{attribute}' of '{model.__class__.__name__}' has {values.size} values "
            f"but {grid.size} temperatures."
        )
    return None, values


# LS-DYNA orthotropic cards take the minor Poisson's ratios PRBA, PRCB and PRCA, while the
# material models store the major ones (xy, yz, xz, Ansys convention). Each entry maps the
# LS-DYNA field to the major Poisson's ratio and the Young's moduli of the reciprocal relation
# nu_ba = nu_ab * E_b / E_a.
ORTHOTROPIC_MINOR_POISSONS_RATIOS = {
    "prba": ("poissons_ratio_xy", "youngs_modulus_y", "youngs_modulus_x"),
    "prcb": ("poissons_ratio_yz", "youngs_modulus_z", "youngs_modulus_y"),
    "prca": ("poissons_ratio_xz", "youngs_modulus_z", "youngs_modulus_x"),
}


def minor_poissons_ratio(model: MaterialModel, field: str) -> np.ndarray | None:
    """
    Return the LS-DYNA minor Poisson's ratio ``field`` of an orthotropic elasticity model.

    Returns
    -------
    np.ndarray | None
        Minor Poisson's ratio per data point of the model, or ``None`` if the major
        Poisson's ratio is not set.

    Raises
    ------
    ValueError
        If a Young's modulus needed by the conversion is not set.
    """
    major, numerator, denominator = ORTHOTROPIC_MINOR_POISSONS_RATIOS[field]
    nu = _values(getattr(model, major))
    if nu is None:
        return None
    e_numerator = _values(getattr(model, numerator))
    e_denominator = _values(getattr(model, denominator))
    if e_numerator is None or e_denominator is None:
        raise ValueError(
            f"Converting '{major}' to the LS-DYNA minor Poisson's ratio '{field}' needs "
            f"'{numerator}' and '{denominator}'."
        )
    return nu * e_numerator / e_denominator


def _set_property(card, model, attribute, constant_field, curve_field, curves, negate=False):
    """Set a card field either to a constant or to the id of a temperature curve."""
    grid = temperatures(model)
    scalar, varying = _property(model, attribute, grid)
    if scalar is not None:
        setattr(card, constant_field, scalar)
    elif varying is not None:
        curve_id = curves.curve(grid, varying)
        setattr(card, curve_field, -curve_id if negate else curve_id)


def _qualifier(model: MaterialModel, name: str, default: str) -> str:
    for qualifier in model.model_qualifiers:
        if qualifier.name == name:
            return qualifier.value
    return default


def hardening_curve(model, curves: CurveRegistry) -> tuple[int, float]:
    """
    Write the multilinear hardening and return ``(lcss, initial_yield_stress)``.

    The ids point to a curve (stress against plastic strain) or, if the hardening depends on
    the temperature, to a table with one curve per temperature.
    """
    parameters = {
        parameter.name: _values(parameter.values) for parameter in model.independent_parameters
    }
    if PLASTIC_STRAIN not in parameters or set(parameters) - {PLASTIC_STRAIN, TEMPERATURE}:
        raise ValueError(
            f"LS-DYNA multilinear isotropic hardening needs '{PLASTIC_STRAIN}' and optionally "
            f"'{TEMPERATURE}' as independent parameters, got {list(parameters)}."
        )
    strain = parameters[PLASTIC_STRAIN]
    stress = _values(model.stress)
    if strain.shape != stress.shape:
        raise ValueError("Plastic strain and stress must have the same number of points.")

    grid = parameters.get(TEMPERATURE)
    if grid is None or len(np.unique(grid)) == 1:
        return curves.curve(strain, stress), float(stress[np.argmin(strain)])
    if grid.shape != strain.shape:
        raise ValueError("Temperature and plastic strain must have the same number of points.")

    unique_temperatures = np.unique(grid)
    curves_xy = [(strain[grid == value], stress[grid == value]) for value in unique_temperatures]
    initial_yield = [float(y[np.argmin(x)]) for x, y in curves_xy][0]
    return curves.table(unique_temperatures, curves_xy), initial_yield


def _set_voce_hardening(card, voce, curves: CurveRegistry) -> None:
    """Map the Voce law to the ``SIGY``, ``QR1`` and ``CR1`` terms of ``*MAT_106``."""
    linear = _values(voce.linear_coefficient)
    if linear is not None and np.any(linear != 0.0):
        raise ValueError(
            "LS-DYNA has no linear term in its Voce law, the linear coefficient must be zero."
        )
    grid = temperatures(voce)
    _set_property(card, voce, "initial_yield_stress", "sigy", "lcsigy", curves)

    q_scalar, q_values = _property(voce, "exponential_coefficient", grid)
    c_values = _values(voce.exponential_saturation_parameter)
    if c_values is not None:
        if not np.all(c_values == c_values[0]):
            raise ValueError(
                "LS-DYNA cannot vary the Voce saturation parameter with the temperature."
            )
        card.cr1 = float(c_values[0])
    if q_scalar is not None:
        card.qr1 = q_scalar
    elif q_values is not None:
        if q_values[0] == 0.0:
            raise ValueError("The Voce exponential coefficient cannot start from zero.")
        card.qr1 = float(q_values[0])
        card.lcr = curves.curve(grid, q_values / q_values[0])


def _set_thermal_expansion(card, models, curves: CurveRegistry) -> None:
    from ...models import (
        CoefficientofThermalExpansionIsotropic,
        ZeroThermalStrainReferenceTemperatureIsotropic,
    )

    cte = models.get(CoefficientofThermalExpansionIsotropic)
    if cte is None:
        return
    secant = _qualifier(cte, "Definition", "Instantaneous") == "Secant"
    grid = temperatures(cte)
    if secant and grid is not None:
        reference = models.get(ZeroThermalStrainReferenceTemperatureIsotropic)
        if reference is None:
            raise ValueError(
                "A secant temperature-dependent thermal expansion needs the zero-thermal-strain "
                "reference temperature."
            )
        card.tref = constant(reference, "zero_thermal_strain_reference_temperature")
    _set_property(
        card, cte, "coefficient_of_thermal_expansion", "alpha", "lcalph", curves, negate=secant
    )


def build_elastic_viscoplastic_thermal(
    mid: int, models: dict, curves: CurveRegistry
) -> tuple[_DynaKeywordBase, set]:
    """Build ``*MAT_106``: temperature-dependent elasticity, expansion and hardening."""
    from ...models import (
        CoefficientofThermalExpansionIsotropic,
        Density,
        ElasticityIsotropic,
        IsotropicHardening,
        IsotropicHardeningVoceLaw,
        ZeroThermalStrainReferenceTemperatureIsotropic,
    )

    elasticity = models[ElasticityIsotropic]
    card = _kwd().Mat106(mid=mid)
    if Density in models:
        card.ro = constant(models[Density], "density")
    _set_property(card, elasticity, "youngs_modulus", "e", "lce", curves)
    _set_property(card, elasticity, "poissons_ratio", "pr", "lcpr", curves)

    consumed = {Density, ElasticityIsotropic}
    if IsotropicHardening in models:
        card.lcss, card.sigy = hardening_curve(models[IsotropicHardening], curves)
        consumed.add(IsotropicHardening)
    else:
        _set_voce_hardening(card, models[IsotropicHardeningVoceLaw], curves)
        consumed.add(IsotropicHardeningVoceLaw)
    _set_thermal_expansion(card, models, curves)
    consumed.update(
        {CoefficientofThermalExpansionIsotropic, ZeroThermalStrainReferenceTemperatureIsotropic}
    )
    return card, consumed


def build_piecewise_linear_plasticity(
    mid: int, models: dict, curves: CurveRegistry
) -> tuple[_DynaKeywordBase, set]:
    """Build ``*MAT_024``: constant elasticity with a multilinear hardening curve."""
    from ...models import Density, ElasticityIsotropic, IsotropicHardening

    elasticity = models[ElasticityIsotropic]
    card = _kwd().Mat024(mid=mid)
    if Density in models:
        card.ro = constant(models[Density], "density")
    card.e = constant(elasticity, "youngs_modulus")
    card.pr = constant(elasticity, "poissons_ratio")
    card.lcss, card.sigy = hardening_curve(models[IsotropicHardening], curves)
    return card, {Density, ElasticityIsotropic, IsotropicHardening}


def needs_elastic_viscoplastic_thermal(models: dict) -> bool:
    """Return whether the isotropic plasticity needs ``*MAT_106`` instead of ``*MAT_024``."""
    from ...models import (
        CoefficientofThermalExpansionIsotropic,
        ElasticityIsotropic,
        IsotropicHardening,
        IsotropicHardeningVoceLaw,
    )

    if IsotropicHardeningVoceLaw in models or CoefficientofThermalExpansionIsotropic in models:
        return True
    if temperatures(models[ElasticityIsotropic]) is not None:
        return True
    hardening_temperature = [
        parameter
        for parameter in models[IsotropicHardening].independent_parameters or []
        if parameter.name == TEMPERATURE
    ]
    return any(np.unique(_values(parameter.values)).size > 1 for parameter in hardening_temperature)


def build_temperature_dependent_orthotropic(mid: int, models: dict) -> tuple[_DynaKeywordBase, set]:
    """Build ``*MAT_023``: orthotropic elasticity and expansion over temperature."""
    import pandas as pd

    from ...models import (
        CoefficientofThermalExpansionOrthotropic,
        Density,
        ElasticityOrthotropic,
    )

    elasticity = models[ElasticityOrthotropic]
    expansion = models.get(CoefficientofThermalExpansionOrthotropic)
    sources = [
        (
            elasticity,
            {
                "eai": "youngs_modulus_x",
                "ebi": "youngs_modulus_y",
                "eci": "youngs_modulus_z",
                "gabi": "shear_modulus_xy",
                "gbci": "shear_modulus_yz",
                "gcai": "shear_modulus_xz",
            },
        )
    ]
    if expansion is not None:
        sources.append(
            (
                expansion,
                {
                    "aai": "coefficient_of_thermal_expansion_x",
                    "abi": "coefficient_of_thermal_expansion_y",
                    "aci": "coefficient_of_thermal_expansion_z",
                },
            )
        )

    grids = [temperatures(model) for model, _ in sources]
    common = np.unique(np.concatenate([grid for grid in grids if grid is not None] or [[0.0]]))
    table = {"ti": common}

    def _on_common_grid(model, attribute, values, grid):
        if grid is None:
            if not np.all(values == values[0]):
                raise ValueError(
                    f"LS-DYNA cannot represent a varying '{attribute}' for "
                    f"'{model.__class__.__name__}'."
                )
            return np.full(common.shape, float(values[0]))
        order = np.argsort(grid)
        return np.interp(common, grid[order], values[order])

    for (model, columns), grid in zip(sources, grids):
        for column, attribute in columns.items():
            values = _values(getattr(model, attribute))
            if values is not None:
                table[column] = _on_common_grid(model, attribute, values, grid)

    elasticity_grid = grids[0]
    for field in ORTHOTROPIC_MINOR_POISSONS_RATIOS:
        values = minor_poissons_ratio(elasticity, field)
        if values is not None:
            table[f"{field}i"] = _on_common_grid(elasticity, field, values, elasticity_grid)

    card = _kwd().Mat023(mid=mid)
    if Density in models:
        card.ro = constant(models[Density], "density")
    card.temperature_points = pd.DataFrame(table)
    return card, {Density, ElasticityOrthotropic, CoefficientofThermalExpansionOrthotropic}


def build_thermal_keywords(mid: int, models: dict, curves: CurveRegistry):
    """Build the ``*MAT_THERMAL_*`` keyword of conductivity and specific heat, if any."""
    from ...models import (
        SpecificHeat,
        ThermalConductivityIsotropic,
        ThermalConductivityOrthotropic,
    )

    heat = models.get(SpecificHeat)
    isotropic = models.get(ThermalConductivityIsotropic)
    orthotropic = models.get(ThermalConductivityOrthotropic)
    conductivity = isotropic or orthotropic
    if heat is None and conductivity is None:
        return None, set()

    consumed = {SpecificHeat, ThermalConductivityIsotropic, ThermalConductivityOrthotropic}
    conductivity_attributes = (
        ["thermal_conductivity"]
        if orthotropic is None
        else [f"thermal_conductivity_{axis}" for axis in "xyz"]
    )
    properties = [(heat, "specific_heat")] + [(conductivity, a) for a in conductivity_attributes]
    properties = [(m, a) for m, a in properties if m is not None and getattr(m, a) is not None]

    grids = {(id(m), a): temperatures(m) for m, a in properties}
    if all(grid is None for grid in grids.values()):
        values = {a: constant(m, a) for m, a in properties}
        if orthotropic is None:
            card = _kwd().MatThermalIsotropic(tmid=mid)
            _assign(card, hc=values.get("specific_heat"), tc=values.get("thermal_conductivity"))
        else:
            card = _kwd().MatThermalOrthotropic(tmid=mid)
            _assign(
                card,
                hc=values.get("specific_heat"),
                k1=values.get("thermal_conductivity_x"),
                k2=values.get("thermal_conductivity_y"),
                k3=values.get("thermal_conductivity_z"),
            )
        return card, consumed

    curve_ids = {}
    for model, attribute in properties:
        grid = grids[(id(model), attribute)]
        if grid is None:
            # A constant needs two points to be a curve: span the range of the other data.
            all_grids = [g for g in grids.values() if g is not None]
            span = [min(g.min() for g in all_grids), max(g.max() for g in all_grids)]
            curve_ids[attribute] = curves.curve(span, [constant(model, attribute)] * 2)
        else:
            _, values = _property(model, attribute, grid)
            curve_ids[attribute] = curves.curve(grid, values)

    if orthotropic is None:
        card = _kwd().MatThermalIsotropicTdLc(tmid=mid)
        _assign(
            card, hclc=curve_ids.get("specific_heat"), tclc=curve_ids.get("thermal_conductivity")
        )
    else:
        card = _kwd().MatThermalOrthotropicTdLc(tmid=mid)
        _assign(
            card,
            lcc=curve_ids.get("specific_heat"),
            lck1=curve_ids.get("thermal_conductivity_x"),
            lck2=curve_ids.get("thermal_conductivity_y"),
            lck3=curve_ids.get("thermal_conductivity_z"),
        )
    return card, consumed


def _assign(card, **fields) -> None:
    for field, value in fields.items():
        if value is not None:
            setattr(card, field, value)
