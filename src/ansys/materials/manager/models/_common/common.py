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

from enum import Enum

import numpy as np

from .independent_parameter import IndependentParameter
from .model_qualifier import ModelQualifier


class Interpolator(str, Enum):
    """Enum for interpolator types in material models."""

    GIL_INTERPOLATOR = "gil"


class QualifierType(str, Enum):
    """Enum for qualifier types in material models."""

    STRICT = "strict"
    RANGE = "range"
    FREE = "free"


class GILInterpolationAlgorithms(str, Enum):
    """Enum for interpolation algorithms available in GIL."""

    NEAREST_NEIGHBOR = "nearest_neighbor"
    LINEAR = "linear"
    RADIAL_BASIS = "radial_basis"
    LINEAR_2D = "linear_2d"
    LINEAR_TRIANGULATION = "linear_triangulation"
    LINEAR_QHULL = "linear_qhull"
    WEIGHTED_NEAREST_NEIGHBOR = "weighted_nearest_neighbor"
    LINEAR_ND = "linear_nd"


MATML_TO_GIL_ALGORITHM_MAPPING = {
    "Linear Multivariate": GILInterpolationAlgorithms.LINEAR_TRIANGULATION,
    "Linear Multivariate (Qhull)": GILInterpolationAlgorithms.LINEAR_QHULL,
    "Radial Basis": GILInterpolationAlgorithms.RADIAL_BASIS,
    "Nearest Neighbor": GILInterpolationAlgorithms.NEAREST_NEIGHBOR,
}


def validate_and_initialize_model_qualifiers(
    values: dict, expected_values: dict
) -> list[ModelQualifier]:
    """Validate and initialize model qualifiers based on expected values.

    Parameters
    ----------
    values : dict
        Model values, optionally containing a ``model_qualifiers`` entry.
    expected_values : dict
        Expected qualifiers, mapping each name to its default value, qualifier type and,
        for range qualifiers, the allowed values.

    Returns
    -------
    list[ModelQualifier]
        The validated qualifiers, with any missing qualifiers added with default values.

    Raises
    ------
    ValueError
        If a qualifier value is not allowed or its qualifier type is unknown.
    """
    if "model_qualifiers" in values:
        inputed_qualifiers = values["model_qualifiers"]
    else:
        inputed_qualifiers = []
    if len(inputed_qualifiers) == 0:
        for key, value in expected_values.items():
            inputed_qualifiers.append(ModelQualifier(name=key, value=value[0]))
        return inputed_qualifiers

    qualifier_dict = {}
    for qualifier in values["model_qualifiers"]:
        if isinstance(qualifier, dict):
            qualifier_dict[qualifier["name"]] = qualifier["value"]
        else:
            qualifier_dict[qualifier.name] = qualifier.value

    missing_qualifiers = []

    for key, value in expected_values.items():
        if key in qualifier_dict.keys():
            if value[1] == QualifierType.STRICT:
                if not qualifier_dict[key] == value[0]:
                    raise ValueError(f"{key} must be {value[0]}, but got {qualifier_dict[key]}.")
            elif value[1] == QualifierType.RANGE:
                if not qualifier_dict[key] in value[2]:
                    raise ValueError(
                        f"{key} must be one of {value[2]}, but got {qualifier_dict[key]}."
                    )
            elif value[1] == QualifierType.FREE:
                pass
            else:
                raise ValueError(f"Unknown qualifier type: {value[1]}")
        else:
            missing_qualifiers.append(ModelQualifier(name=key, value=value[0]))

    return missing_qualifiers + inputed_qualifiers


def is_variable(value):
    """Check if variable.

    Parameters
    ----------
    value : float | int | numpy.ndarray
        Value to check.

    Returns
    -------
    bool
        ``False`` if the value is a scalar or an empty array, ``True`` otherwise.
    """
    if isinstance(value, (float, int)):
        return False
    if isinstance(value, np.ndarray):
        if len(value) < 1:
            return False
    return True


def validate_parameters(
    dependent_name: str,
    dependent_quantity: float | int | np.ndarray,
    independent_parameters: list[IndependentParameter] | None,
) -> None:
    """Validate the parameters.

    Parameters
    ----------
    dependent_name : str
        Name of the dependent quantity.
    dependent_quantity : float | int | numpy.ndarray
        Values of the dependent quantity.
    independent_parameters : list[IndependentParameter] | None
        Independent parameters the dependent quantity varies with.

    Raises
    ------
    Exception
        If the dependent quantity has no values, or if it is variable and the independent
        parameters are missing or do not match its number of values.
    """
    if is_variable(dependent_quantity):
        if len(dependent_quantity) == 0:
            raise Exception(f"{dependent_name} has no values.")
        if len(dependent_quantity) > 1:
            if independent_parameters is None:
                raise Exception(
                    f"{dependent_name} is variable but no independent parameters have been defined."
                )
            if len(independent_parameters) == 0:
                raise Exception(
                    f"{dependent_name} is variable but no independent parameters have been defined."
                )
            n_dep_param = len(dependent_quantity)
            for independent_parameter in independent_parameters:
                if is_variable(independent_parameter.values.value):
                    if len(independent_parameter.values.value) != n_dep_param:
                        raise Exception(
                            f"The number independent parameters {independent_parameter.name} and dependent parameters {dependent_name} do not match."  # noqa: E501
                        )
                else:
                    if n_dep_param != 1:
                        raise Exception(
                            f"The number independent parameters {independent_parameter.name} and dependent parameters {dependent_name} do not match."  # noqa: E501
                        )
        if len(dependent_quantity) == 1 and not independent_parameters is None:
            for independent_parameter in independent_parameters:
                if is_variable(independent_parameter.values.value):
                    if len(independent_parameter.values.value) != 1:
                        raise Exception(
                            f"The number independent parameters {independent_parameter.name} and dependent parameters {dependent_name} do not match."  # noqa: E501
                        )
    else:
        if independent_parameters:
            for independent_parameter in independent_parameters:
                if isinstance(independent_parameter.values.value, np.ndarray):
                    if len(independent_parameter.values.value) != 1:
                        raise Exception(
                            f"The number independent parameters {independent_parameter.name} and dependent parameters {dependent_name} do not match."  # noqa: E501
                        )
