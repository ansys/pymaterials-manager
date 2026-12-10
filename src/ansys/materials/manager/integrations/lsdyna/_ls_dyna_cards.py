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
Selection and filling of the LS-DYNA keywords of a material.

LS-DYNA merges several material models into one keyword, and the keyword depends on the
combination of models and on whether they depend on the temperature. Once the visit handlers
have translated each model into a :class:`~._ls_dyna_model_data.ModelData`, the first rule of
:data:`STRUCTURAL_RULES` and :data:`THERMAL_RULES` that matches the models of a material
builds its keyword. A builder returns the keyword and the model classes it consumed.
"""

from collections.abc import Callable

import numpy as np

from ...models import (
    CoefficientofThermalExpansionIsotropic,
    CoefficientofThermalExpansionOrthotropic,
    Density,
    ElasticityAnisotropic,
    ElasticityIsotropic,
    ElasticityOrthotropic,
    IsotropicHardening,
    IsotropicHardeningVoceLaw,
    SpecificHeat,
    ThermalConductivityIsotropic,
    ThermalConductivityOrthotropic,
    ZeroThermalStrainReferenceTemperatureIsotropic,
)
from ...models._common import _DynaKeywordBase
from .._common import get_model_attributes
from ._ls_dyna_model_data import Field, ModelData

Models = dict[type, ModelData]
Builder = Callable[[int, Models, "CurveRegistry"], tuple[_DynaKeywordBase, set]]


def _kwd():
    """
    Load dyna-core on first use.

    Returns
    -------
    module
        The ``ansys.dyna.core.keywords`` module.
    """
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
        """
        Add a ``*DEFINE_CURVE``.

        Returns
        -------
        int
            Id of the curve.
        """
        x, y = _sorted_unique(x, y)
        curve = self._curve_keyword(x, y)
        self._keywords.append(curve)
        return curve.lcid

    def table(self, values, curves_xy) -> int:
        """
        Add a ``*DEFINE_TABLE`` with one curve per value.

        Returns
        -------
        int
            Id of the table.
        """
        table_id = self._allocate()
        curves = [self._curve_keyword(*_sorted_unique(x, y)) for x, y in curves_xy]
        table = _kwd().DefineTable(tbid=table_id)
        table.points.data = [float(value) for value in values]
        self._keywords.append(table)
        self._keywords.extend(curves)
        return table.tbid

    def drain(self) -> list[_DynaKeywordBase]:
        """
        Forget the collected keywords.

        Returns
        -------
        list[_DynaKeywordBase]
            Keywords collected since the last call.
        """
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


def _set_constant_or_curve(
    card, data: Field | None, constant_field, curve_field, curves, negate=False
):
    """Set a card field either to a constant or to the id of a temperature curve, if set."""
    if data is None:
        return
    if not data.varies:
        setattr(card, constant_field, data.constant())
        return
    curve_id = curves.curve(data.grid, data.on_own_grid())
    setattr(card, curve_field, -curve_id if negate else curve_id)


def _set_density(card, models: Models) -> None:
    if Density in models:
        card.ro = models[Density].constant("ro")


def _assign(card, **fields) -> None:
    for name, value in fields.items():
        if value is not None:
            setattr(card, name, value)


# --- Rule predicates --------------------------------------------------------------------------


def _isotropic_plasticity(models: Models) -> bool:
    return ElasticityIsotropic in models and (
        IsotropicHardening in models or IsotropicHardeningVoceLaw in models
    )


def _thermal_isotropic_plasticity(models: Models) -> bool:
    """
    Check whether the isotropic plasticity needs ``*MAT_106`` instead of ``*MAT_024``.

    Returns
    -------
    bool
        ``True`` with Voce hardening, thermal expansion, or temperature-dependent data.
    """
    if not _isotropic_plasticity(models):
        return False
    if IsotropicHardeningVoceLaw in models or CoefficientofThermalExpansionIsotropic in models:
        return True
    if models[ElasticityIsotropic].grid is not None:
        return True
    return models[IsotropicHardening].hardening.temperatures is not None


def _temperature_dependent_orthotropic(models: Models) -> bool:
    return ElasticityOrthotropic in models and (
        models[ElasticityOrthotropic].grid is not None
        or CoefficientofThermalExpansionOrthotropic in models
    )


def _temperature_dependent_isotropic(models: Models) -> bool:
    """
    Check whether isotropic elasticity without hardening depends on the temperature.

    ``*MAT_ELASTIC`` has no temperature dependency, so it is written as ``*MAT_023``.

    Returns
    -------
    bool
        ``True`` if the isotropic elasticity is defined on a temperature grid.
    """
    return ElasticityIsotropic in models and models[ElasticityIsotropic].grid is not None


def _constant_elasticity(models: Models) -> bool:
    return any(cls in models for cls in _ELASTIC_CLASSES)


def _thermal(models: Models) -> bool:
    return any(cls in models for cls in _THERMAL_CLASSES)


# --- Builders ---------------------------------------------------------------------------------


def _set_thermal_expansion(card, models: Models, curves: "CurveRegistry") -> None:
    cte = models.get(CoefficientofThermalExpansionIsotropic)
    if cte is None:
        return
    if cte.secant and cte.grid is not None:
        reference = models.get(ZeroThermalStrainReferenceTemperatureIsotropic)
        if reference is None:
            raise ValueError(
                "A secant temperature-dependent thermal expansion needs the zero-thermal-strain "
                "reference temperature."
            )
        card.tref = reference.constant("tref")
    _set_constant_or_curve(
        card, cte.fields.get("alpha"), "alpha", "lcalph", curves, negate=cte.secant
    )


def _set_voce_hardening(card, voce: ModelData, curves: "CurveRegistry") -> None:
    """
    Map the Voce law to the ``SIGY``, ``QR1`` and ``CR1`` terms of ``*MAT_106``.

    Raises
    ------
    ValueError
        If the exponential coefficient varies with the temperature and starts from zero.
    """
    _set_constant_or_curve(card, voce.fields.get("sigy"), "sigy", "lcsigy", curves)
    if "cr1" in voce.fields:
        card.cr1 = voce.constant("cr1")
    qr1 = voce.fields.get("qr1")
    if qr1 is None:
        return
    if not qr1.varies:
        card.qr1 = qr1.constant()
        return
    values = qr1.on_own_grid()
    if values[0] == 0.0:
        raise ValueError("The Voce exponential coefficient cannot start from zero.")
    card.qr1 = float(values[0])
    card.lcr = curves.curve(qr1.grid, values / values[0])


def _set_hardening_curves(card, hardening: ModelData, curves: "CurveRegistry") -> None:
    data = hardening.hardening
    if data.temperatures is None:
        card.lcss = curves.curve(*data.curves[0])
    else:
        card.lcss = curves.table(data.temperatures, data.curves)
    card.sigy = data.initial_yield_stress


def build_elastic_viscoplastic_thermal(mid: int, models: Models, curves: "CurveRegistry"):
    """
    Build ``*MAT_106``: temperature-dependent elasticity, expansion and hardening.

    Returns
    -------
    tuple[_DynaKeywordBase, set]
        Keyword card and the material model classes it consumed.
    """
    card = _kwd().Mat106(mid=mid)
    _set_density(card, models)
    elasticity = models[ElasticityIsotropic]
    _set_constant_or_curve(card, elasticity.fields.get("e"), "e", "lce", curves)
    _set_constant_or_curve(card, elasticity.fields.get("pr"), "pr", "lcpr", curves)

    consumed = {
        Density,
        ElasticityIsotropic,
        CoefficientofThermalExpansionIsotropic,
        ZeroThermalStrainReferenceTemperatureIsotropic,
    }
    if IsotropicHardening in models:
        _set_hardening_curves(card, models[IsotropicHardening], curves)
        consumed.add(IsotropicHardening)
    else:
        _set_voce_hardening(card, models[IsotropicHardeningVoceLaw], curves)
        consumed.add(IsotropicHardeningVoceLaw)
    _set_thermal_expansion(card, models, curves)
    return card, consumed


def build_piecewise_linear_plasticity(mid: int, models: Models, curves: "CurveRegistry"):
    """
    Build ``*MAT_024``: constant elasticity with a multilinear hardening curve.

    Returns
    -------
    tuple[_DynaKeywordBase, set]
        Keyword card and the material model classes it consumed.
    """
    card = _kwd().Mat024(mid=mid)
    _set_density(card, models)
    elasticity = models[ElasticityIsotropic]
    card.e = elasticity.constant("e")
    card.pr = elasticity.constant("pr")
    _set_hardening_curves(card, models[IsotropicHardening], curves)
    return card, {Density, ElasticityIsotropic, IsotropicHardening}


def build_temperature_dependent_orthotropic(mid: int, models: Models, curves: "CurveRegistry"):
    """
    Build ``*MAT_023``: orthotropic elasticity and expansion over temperature.

    Returns
    -------
    tuple[_DynaKeywordBase, set]
        Keyword card and the material model classes it consumed.
    """
    import pandas as pd

    sources = [
        models[cls]
        for cls in (ElasticityOrthotropic, CoefficientofThermalExpansionOrthotropic)
        if cls in models
    ]
    grids = [source.grid for source in sources if source.grid is not None]
    common = np.unique(np.concatenate(grids or [[0.0]]))
    # Temperature-point columns are the constant-card names with an "i" suffix.
    table = {"ti": common}
    for source in sources:
        for name, data in source.fields.items():
            table[f"{name}i"] = data.on_grid(common)

    card = _kwd().Mat023(mid=mid)
    _set_density(card, models)
    card.temperature_points = pd.DataFrame(table)
    return card, {Density, ElasticityOrthotropic, CoefficientofThermalExpansionOrthotropic}


def build_temperature_dependent_isotropic(mid: int, models: Models, curves: "CurveRegistry"):
    """
    Build ``*MAT_023`` for isotropic elasticity over temperature.

    All directions share the Young's modulus and the Poisson's ratio, and the shear moduli
    are ``E / (2 (1 + nu))`` at each temperature.

    Returns
    -------
    tuple[_DynaKeywordBase, set]
        Keyword card and the material model classes it consumed.

    Raises
    ------
    ValueError
        If the temperature grid is not set.
    """
    import pandas as pd

    elasticity = models[ElasticityIsotropic]
    if elasticity.grid is None:
        raise ValueError("Temperature-dependent isotropic elasticity requires a temperature grid.")
    grid = np.unique(elasticity.grid)
    youngs_modulus = elasticity.fields["e"].on_grid(grid)
    poissons_ratio = elasticity.fields["pr"].on_grid(grid)
    shear_modulus = youngs_modulus / (2.0 * (1.0 + poissons_ratio))
    table = {"ti": grid}
    for name in ("ea", "eb", "ec"):
        table[f"{name}i"] = youngs_modulus
    for name in ("prba", "prca", "prcb"):
        table[f"{name}i"] = poissons_ratio
    for name in ("gab", "gbc", "gca"):
        table[f"{name}i"] = shear_modulus

    card = _kwd().Mat023(mid=mid)
    _set_density(card, models)
    card.temperature_points = pd.DataFrame(table)
    return card, {Density, ElasticityIsotropic}


def _elastic_card_map() -> dict:
    kwd = _kwd()
    return {
        ElasticityIsotropic: kwd.Mat001,
        ElasticityOrthotropic: kwd.Mat002,
        ElasticityAnisotropic: kwd.Mat002Anis,
    }


def build_constant_elastic(mid: int, models: Models, curves: "CurveRegistry"):
    """
    Build ``*MAT_001`` or ``*MAT_002``: constant elasticity, with its density.

    Returns
    -------
    tuple[_DynaKeywordBase, set]
        Keyword card and the material model classes it consumed.

    Raises
    ------
    ValueError
        If the elasticity model depends on the temperature.
    """
    elasticity_cls = next(cls for cls in _ELASTIC_CLASSES if cls in models)
    elasticity = models[elasticity_cls]
    if elasticity.grid is not None:
        raise ValueError(
            f"LS-DYNA has no purely elastic material that depends on the temperature, "
            f"'{elasticity_cls.__name__}' needs a hardening model."
        )
    target_cls = _elastic_card_map()[elasticity_cls]
    card_attributes = get_model_attributes(target_cls)
    card = target_cls(mid=mid)
    for cls in (Density, elasticity_cls):
        if cls not in models:
            continue
        for name, data in models[cls].fields.items():
            if name in card_attributes:
                setattr(card, name, data.constant())
    return card, {Density, elasticity_cls}


def build_thermal(mid: int, models: Models, curves: "CurveRegistry"):
    """
    Build ``*MAT_THERMAL_(ISOTROPIC|ORTHOTROPIC)``, or their ``_TD_LC`` variants.

    Returns
    -------
    tuple[_DynaKeywordBase, set]
        Keyword card and the material model classes it consumed.
    """
    orthotropic = ThermalConductivityOrthotropic in models
    properties: dict[str, Field] = {}
    for cls in (SpecificHeat, ThermalConductivityIsotropic, ThermalConductivityOrthotropic):
        if cls in models:
            properties.update(models[cls].fields)
    consumed = set(_THERMAL_CLASSES)

    if not any(data.varies for data in properties.values()):
        values = {name: data.constant() for name, data in properties.items()}
        card_cls = _kwd().MatThermalOrthotropic if orthotropic else _kwd().MatThermalIsotropic
        card = card_cls(tmid=mid)
        _assign(card, **values)
        return card, consumed

    grids = [data.grid for data in properties.values() if data.varies]
    span = [min(grid.min() for grid in grids), max(grid.max() for grid in grids)]
    curve_ids = {}
    for name, data in properties.items():
        if data.varies:
            curve_ids[name] = curves.curve(data.grid, data.on_own_grid())
        else:
            # A constant needs two points to be a curve: span the range of the other data.
            curve_ids[name] = curves.curve(span, [data.constant()] * 2)

    if orthotropic:
        card = _kwd().MatThermalOrthotropicTdLc(tmid=mid)
        _assign(
            card,
            lcc=curve_ids.get("hc"),
            lck1=curve_ids.get("k1"),
            lck2=curve_ids.get("k2"),
            lck3=curve_ids.get("k3"),
        )
    else:
        card = _kwd().MatThermalIsotropicTdLc(tmid=mid)
        _assign(card, hclc=curve_ids.get("hc"), tclc=curve_ids.get("tc"))
    return card, consumed


_ELASTIC_CLASSES = (ElasticityIsotropic, ElasticityOrthotropic, ElasticityAnisotropic)
_THERMAL_CLASSES = (SpecificHeat, ThermalConductivityIsotropic, ThermalConductivityOrthotropic)

#: Structural keyword of a material: the builder of the first matching rule is used.
STRUCTURAL_RULES: list[tuple[Callable[[Models], bool], Builder]] = [
    (_thermal_isotropic_plasticity, build_elastic_viscoplastic_thermal),
    (_isotropic_plasticity, build_piecewise_linear_plasticity),
    (_temperature_dependent_orthotropic, build_temperature_dependent_orthotropic),
    (_temperature_dependent_isotropic, build_temperature_dependent_isotropic),
    (_constant_elasticity, build_constant_elastic),
]

#: Thermal keyword of a material: the builder of the first matching rule is used.
THERMAL_RULES: list[tuple[Callable[[Models], bool], Builder]] = [
    (_thermal, build_thermal),
]
