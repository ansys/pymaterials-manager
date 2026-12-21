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
LS-DYNA data of a single material model, as produced by the visit handlers of the writer.

A visit handler translates one material model into a :class:`ModelData`: its values keyed
by LS-DYNA field name, in LS-DYNA conventions, with the temperature grid they are defined
on. The data are independent of the keyword they end up in, which is selected afterwards
from all the models of a material (see ``_ls_dyna_cards``).
"""

from dataclasses import dataclass, field

import numpy as np

from ...models import MaterialModel

TEMPERATURE = "Temperature"
PLASTIC_STRAIN = "Plastic Strain"

# LS-DYNA orthotropic cards take the minor Poisson's ratios PRBA, PRCB and PRCA, while the
# material models store the major ones (xy, yz, xz, Ansys convention). Each entry maps the
# LS-DYNA field to the major Poisson's ratio and the Young's moduli of the reciprocal relation
# nu_ba = nu_ab * E_b / E_a.
ORTHOTROPIC_MINOR_POISSONS_RATIOS = {
    "prba": ("poissons_ratio_xy", "youngs_modulus_y", "youngs_modulus_x"),
    "prcb": ("poissons_ratio_yz", "youngs_modulus_z", "youngs_modulus_y"),
    "prca": ("poissons_ratio_xz", "youngs_modulus_z", "youngs_modulus_x"),
}


def values_of(quantity) -> np.ndarray | None:
    """
    Convert the values of a quantity.

    Returns
    -------
    np.ndarray | None
        Values as a 1D float array, or ``None`` if the quantity is not set.
    """
    if quantity is None:
        return None
    return np.atleast_1d(np.asarray(quantity.value, dtype=float))


def temperatures(model: MaterialModel) -> np.ndarray | None:
    """
    Return the temperature grid of a model, or ``None`` if its data are constant.

    Returns
    -------
    np.ndarray | None
        Temperature of each data point, or ``None`` if the model has a single data point.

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
    grid = values_of(parameters[0].values)
    return grid if grid is not None and grid.size > 1 else None


@dataclass(frozen=True)
class Field:
    """
    Values of one LS-DYNA field, constant or defined on a temperature grid.

    Parameters
    ----------
    owner : str
        Name of the material model class, for error messages.
    name : str
        Name of the quantity, for error messages.
    values : np.ndarray
        One value, or one value per data point of ``grid``.
    grid : np.ndarray | None
        Temperatures of the data points, or ``None`` if the values do not depend on them.
    """

    owner: str
    name: str
    values: np.ndarray
    grid: np.ndarray | None = None

    @property
    def varies(self) -> bool:
        """Whether the field is defined on a temperature grid."""
        return self.grid is not None

    def constant(self) -> float:
        """
        Return the value of a field that does not vary.

        Returns
        -------
        float
            Common value of the data points.

        Raises
        ------
        ValueError
            If the values differ.
        """
        if not np.all(self.values == self.values[0]):
            raise ValueError(
                f"LS-DYNA cannot represent a varying '{self.name}' for '{self.owner}'."
            )
        return float(self.values[0])

    def on_own_grid(self) -> np.ndarray:
        """
        Return the values of a field that varies, one per point of its grid.

        Returns
        -------
        np.ndarray
            Values at the temperatures of ``grid``.

        Raises
        ------
        ValueError
            If the number of values and temperatures differ.
        """
        if self.values.size != self.grid.size:
            raise ValueError(
                f"'{self.name}' of '{self.owner}' has {self.values.size} values "
                f"but {self.grid.size} temperatures."
            )
        return self.values

    def on_grid(self, common: np.ndarray) -> np.ndarray:
        """
        Return the values on another temperature grid, linearly interpolated.

        Returns
        -------
        np.ndarray
            Values at the temperatures of ``common``.
        """
        if self.grid is None:
            return np.full(common.shape, self.constant())
        order = np.argsort(self.grid)
        return np.interp(common, self.grid[order], self.values[order])


@dataclass(frozen=True)
class HardeningCurves:
    """
    Stress against plastic strain, one curve per temperature.

    Parameters
    ----------
    curves : list[tuple[np.ndarray, np.ndarray]]
        ``(plastic_strain, stress)`` of each curve.
    temperatures : np.ndarray | None
        Temperature of each curve, or ``None`` for a single curve.
    initial_yield_stress : float
        Stress at the lowest plastic strain of the first curve.
    """

    curves: list
    temperatures: np.ndarray | None
    initial_yield_stress: float


@dataclass
class ModelData:
    """
    LS-DYNA data of a material model.

    Parameters
    ----------
    grid : np.ndarray | None
        Temperature grid of the model, ``None`` if it does not depend on the temperature.
    fields : dict[str, Field]
        Values keyed by LS-DYNA field name (constant-card names, e.g. ``"e"``, ``"prba"``).
    secant : bool
        Whether a thermal expansion coefficient is secant rather than instantaneous.
    hardening : HardeningCurves | None
        Hardening curves of a multilinear isotropic hardening.
    """

    grid: np.ndarray | None = None
    fields: dict[str, Field] = field(default_factory=dict)
    secant: bool = False
    hardening: HardeningCurves | None = None

    def constant(self, name: str) -> float | None:
        """
        Give the constant value of a field.

        Returns
        -------
        float | None
            Value of the field, or ``None`` if it is not set.
        """
        return self.fields[name].constant() if name in self.fields else None


class InvalidModelData:
    """
    Placeholder of a material model that LS-DYNA cannot represent.

    The translation error is deferred: it is raised when a card rule or builder reads the
    data, so a model that no keyword uses is only reported as ignored.

    Parameters
    ----------
    error : ValueError
        Error raised by the translation of the model.
    """

    def __init__(self, error: ValueError):
        self._error = error

    def __getattr__(self, name: str):
        """
        Raise the deferred translation error on any data access.

        Raises
        ------
        ValueError
            The translation error of the model.
        """
        raise self._error


def model_fields(
    model: MaterialModel, labels: list[str], attributes: list[str], grid: np.ndarray | None
) -> dict[str, Field]:
    """
    Translate the set attributes of a model into fields.

    Returns
    -------
    dict[str, Field]
        Fields keyed by their LS-DYNA labels.
    """
    fields = {}
    for label, attribute in zip(labels, attributes, strict=True):
        values = values_of(getattr(model, attribute))
        if values is not None:
            fields[label] = Field(model.__class__.__name__, attribute, values, grid)
    return fields


def minor_poissons_ratio(model: MaterialModel, field_name: str) -> np.ndarray | None:
    """
    Return the LS-DYNA minor Poisson's ratio ``field_name`` of an orthotropic elasticity model.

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
    major, numerator, denominator = ORTHOTROPIC_MINOR_POISSONS_RATIOS[field_name]
    nu = values_of(getattr(model, major))
    if nu is None:
        return None
    e_numerator = values_of(getattr(model, numerator))
    e_denominator = values_of(getattr(model, denominator))
    if e_numerator is None or e_denominator is None:
        raise ValueError(
            f"Converting '{major}' to the LS-DYNA minor Poisson's ratio '{field_name}' needs "
            f"'{numerator}' and '{denominator}'."
        )
    return nu * e_numerator / e_denominator


def hardening_curves(model: MaterialModel) -> HardeningCurves:
    """
    Split a multilinear isotropic hardening into one stress-strain curve per temperature.

    Returns
    -------
    HardeningCurves
        Curves of the hardening, with their temperatures if they depend on it.

    Raises
    ------
    ValueError
        If the independent parameters or the number of points are not consistent.
    """
    parameters = {
        parameter.name: values_of(parameter.values)
        for parameter in model.independent_parameters or []
    }
    if PLASTIC_STRAIN not in parameters or set(parameters) - {PLASTIC_STRAIN, TEMPERATURE}:
        raise ValueError(
            f"LS-DYNA multilinear isotropic hardening needs '{PLASTIC_STRAIN}' and optionally "
            f"'{TEMPERATURE}' as independent parameters, got {list(parameters)}."
        )
    strain = parameters[PLASTIC_STRAIN]
    stress = values_of(model.stress)
    if strain is None or stress is None:
        raise ValueError("Plastic strain and stress values must be set.")
    if strain.shape != stress.shape:
        raise ValueError("Plastic strain and stress must have the same number of points.")

    grid = parameters.get(TEMPERATURE)
    if grid is None or len(np.unique(grid)) == 1:
        return HardeningCurves([(strain, stress)], None, float(stress[np.argmin(strain)]))
    if grid.shape != strain.shape:
        raise ValueError("Temperature and plastic strain must have the same number of points.")

    unique_temperatures = np.unique(grid)
    curves = [(strain[grid == value], stress[grid == value]) for value in unique_temperatures]
    first_strain, first_stress = curves[0]
    return HardeningCurves(
        curves, unique_temperatures, float(first_stress[np.argmin(first_strain)])
    )
