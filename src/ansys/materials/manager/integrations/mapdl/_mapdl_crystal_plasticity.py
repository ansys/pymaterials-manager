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

"""MAPDL commands of the crystal plasticity model (``TB,ELASTIC``, ``TB,CTE``, ``TB,XTAL``).

Written for one material, in this order::

    TB,ELASTIC,<mat>,,,OELM        ! 9 orthotropic constants, crystal frame
    TB,CTE,<mat>                   ! alpha x, y, z, global frame (if the material has a CTE)
    TB,XTAL,<mat>,,,ORIE           ! Bunge Euler angles phi1, Phi, phi2 (degrees)
    TB,XTAL,<mat>,,,NSLFAM         ! number of slip families
    TB,XTAL,<mat>,,,FORM           ! 1 power law, 2 exponential
    TB,XTAL,<mat>,,,XPARAM         ! crystal index, transform flag, grain ID, slip systems,
                                   ! family hardening flag, active flag per family
    TB,XTAL,<mat>,,,HARD           ! hardness, TBFIELD,TEMP rows if temperature dependent
    TB,XTAL,<mat>,,,FLFCC|FLHCP|FLBCC

``<mat>`` is written as ``None`` and replaced by the material ID in ``MapdlWriter.write``, like
for the other models. The orientation and grain ID are not material properties: they are
placeholders filled per written material from ``MapdlWriter.write(crystal_orientations=...,
grain_ids=...)`` (default orientation 0, 0, 0 and grain ID = material ID).
"""

from typing import Sequence

from ansys.units import Quantity

from ...models import (
    CoefficientofThermalExpansionIsotropic,
    CoefficientofThermalExpansionOrthotropic,
    CrystalPlasticity,
    ElasticityIsotropic,
    ElasticityOrthotropic,
    IndependentParameter,
    Material,
    MaterialModel,
)
from ._mapdl_commands_parser import write_table_dep_values, write_table_values

ORIENTATION_PLACEHOLDER = "<CRYSTAL_ORIENTATION>"
"""Replaced by ``phi1,Phi,phi2`` in ``fill_grain_placeholders``."""
GRAIN_ID_PLACEHOLDER = "<GRAIN_ID>"
"""Replaced by the grain ID in ``fill_grain_placeholders``."""


def fill_grain_placeholders(
    text: str,
    material_id: int,
    orientation: Sequence[float] | None = None,
    grain_id: int | None = None,
) -> str:
    """Fill the crystal orientation (Bunge, degrees) and grain ID of one written material."""
    phi1, big_phi, phi2 = (0.0, 0.0, 0.0) if orientation is None else orientation
    return text.replace(
        f"{ORIENTATION_PLACEHOLDER},,,,,",
        f"{float(phi1)},{float(big_phi)},{float(phi2)},,,",
    ).replace(GRAIN_ID_PLACEHOLDER, str(material_id if grain_id is None else int(grain_id)))


CRYSTAL_PLASTICITY_COMPANION_MODELS = (
    ElasticityIsotropic,
    ElasticityOrthotropic,
    CoefficientofThermalExpansionIsotropic,
    CoefficientofThermalExpansionOrthotropic,
)
"""Models written by the crystal plasticity writer as TB tables instead of MP commands."""


def get_crystal_plasticity_model(material: Material) -> CrystalPlasticity | None:
    """Crystal plasticity model of a material, if any."""
    return next((m for m in material.models if isinstance(m, CrystalPlasticity)), None)


def _values(quantity: Quantity | None, n_rows: int, name: str) -> list[float]:
    """Values of a dependent quantity, one per row of the independent parameters."""
    if quantity is None:
        raise ValueError(f"Crystal plasticity parameter '{name}' is required for MAPDL.")
    values = [float(v) for v in quantity.value.ravel()]
    if len(values) == 1 and n_rows > 1:
        return values * n_rows
    if len(values) != n_rows:
        raise ValueError(
            f"Crystal plasticity parameter '{name}' has {len(values)} values, "
            f"expected {n_rows} (one per independent parameter value)."
        )
    return values


def _write_table(
    label: str,
    tb_opt: str,
    columns: list[list[float]],
    independent_parameters: list[IndependentParameter] | None,
) -> str:
    """One TB table: constant (TBDATA) or field dependent (TBFIELD rows + TBDATA)."""
    if not independent_parameters or len(columns[0]) == 1:
        return write_table_dep_values(
            material_id=None, label=label, dependent_values=[c[0] for c in columns], tb_opt=tb_opt
        )
    parameters_str, table_str = write_table_values(
        label=label,
        dependent_parameters=columns,
        material_id=None,
        independent_parameters=independent_parameters,
        tb_opt=tb_opt,
    )
    return parameters_str + "\n" + table_str


def _n_rows(model: MaterialModel) -> int:
    if not model.independent_parameters:
        return 1
    return len(model.independent_parameters[0].values.value)


def write_crystal_elasticity(model: ElasticityIsotropic | ElasticityOrthotropic) -> str:
    """TB,ELASTIC,,,,OELM in the crystal frame (isotropic constants expanded).

    Constant order follows MAPDL OELM: EX, EY, EZ, GXY, GYZ, GXZ, PRXY, PRYZ, PRXZ.

    Crystal plasticity only: with TB,XTAL, C4-C6 are 2x the shear moduli (theory manual
    4.9.2.1; isotropic: E / (1 + nu)). Verified with one-element MAPDL tests against the same
    material written as MP / standard OELM in a rotated ESYS: plain G is right only for crystal
    axes aligned with the load (up to ~40 % too soft otherwise), 2G matches for every
    orientation. A standard TB,ELASTIC OELM table without TB,XTAL takes plain G.
    """
    n = _n_rows(model)
    if isinstance(model, ElasticityIsotropic):
        e = _values(model.youngs_modulus, n, "youngs_modulus")
        nu = _values(model.poissons_ratio, n, "poissons_ratio")
        g = [ei / (2.0 * (1.0 + ni)) for ei, ni in zip(e, nu)]
        columns = [e, e, e, g, g, g, nu, nu, nu]
    else:
        names = [
            "youngs_modulus_x",
            "youngs_modulus_y",
            "youngs_modulus_z",
            "shear_modulus_xy",
            "shear_modulus_yz",
            "shear_modulus_xz",
            "poissons_ratio_xy",
            "poissons_ratio_yz",
            "poissons_ratio_xz",
        ]
        columns = [_values(getattr(model, name), n, name) for name in names]
    columns[3:6] = [[2.0 * g for g in column] for column in columns[3:6]]  # TB,XTAL: 2G
    return _write_table("ELASTIC", "OELM", columns, model.independent_parameters)


def write_crystal_thermal_expansion(
    model: CoefficientofThermalExpansionIsotropic | CoefficientofThermalExpansionOrthotropic,
) -> str:
    """TB,CTE with alpha x, y, z (global frame)."""
    n = _n_rows(model)
    if isinstance(model, CoefficientofThermalExpansionIsotropic):
        alpha = _values(model.coefficient_of_thermal_expansion, n, "coefficient")
        columns = [alpha, alpha, alpha]
    else:
        columns = [
            _values(getattr(model, f"coefficient_of_thermal_expansion_{axis}"), n, axis)
            for axis in ("x", "y", "z")
        ]
    return _write_table("CTE", "", columns, model.independent_parameters)


def write_crystal_plasticity(model: CrystalPlasticity) -> str:
    """All TB,XTAL tables of one crystal plasticity model.

    The orientation and grain ID are written as the placeholders ``ORIENTATION_PLACEHOLDER``
    and ``GRAIN_ID_PLACEHOLDER``, filled per written material by ``fill_grain_placeholders``.
    """
    if not model.NUMBER_OF_SLIP_FAMILIES:
        raise ValueError("Use CrystalPlasticityFCC, CrystalPlasticityBCC or CrystalPlasticityHCP.")

    formulation = 1 if model.get_qualifier("Formulation") == "Power Law" else 2
    xparam = [
        model.CRYSTAL_INDEX,
        0 if model.get_qualifier("Orientation Transformation") == "Straight" else 1,
        GRAIN_ID_PLACEHOLDER,
        model.NUMBER_OF_SLIP_SYSTEMS,
        0 if model.get_qualifier("Slip Family Hardening") == "Yes" else 1,
        *model.active_slip_families(),
    ]

    n = _n_rows(model)
    hardness = [_values(getattr(model, a), n, a) for a in model.hardness_attributes()]
    flow = [_values(getattr(model, a), n, a) for a in model.FLOW_ATTRIBUTES]

    text = write_table_dep_values(None, "XTAL", [ORIENTATION_PLACEHOLDER], "ORIE")
    text += write_table_dep_values(None, "XTAL", [model.NUMBER_OF_SLIP_FAMILIES], "NSLFAM")
    text += write_table_dep_values(None, "XTAL", [formulation], "FORM")
    text += write_table_dep_values(None, "XTAL", xparam, "XPARAM")
    text += _write_table("XTAL", "HARD", hardness, model.independent_parameters)
    text += _write_table("XTAL", model.FLOW_TBOPT, flow, model.independent_parameters)
    return text


def write_crystal_plasticity_material(material: Material) -> str:
    """Elasticity, thermal expansion and crystal plasticity tables of one material."""
    model = get_crystal_plasticity_model(material)
    assert model is not None
    text = ""
    elasticity = [
        m for m in material.models if isinstance(m, (ElasticityIsotropic, ElasticityOrthotropic))
    ]
    if not elasticity:
        raise ValueError(
            f"Material '{material.name}' has a crystal plasticity model but no isotropic or "
            "orthotropic elasticity."
        )
    text += write_crystal_elasticity(elasticity[0])
    for cte in material.models:
        if isinstance(
            cte,
            (CoefficientofThermalExpansionIsotropic, CoefficientofThermalExpansionOrthotropic),
        ):
            text += write_crystal_thermal_expansion(cte)
    text += write_crystal_plasticity(model)
    return text
