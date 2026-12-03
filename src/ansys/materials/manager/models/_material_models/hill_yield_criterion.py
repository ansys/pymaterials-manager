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

from typing import Literal

from ansys.units import Quantity
from pydantic import Field, model_validator

from .._common import (
    MaterialModel,
    QualifierType,
    validate_and_initialize_model_qualifiers,
)

SEPARATED_CREEP_QUALIFIER = "Separated Hill Potentials for Plasticity and Creep"


class HillYieldCriterion(MaterialModel):
    """Represents a Hill yield criterion material model."""

    name: Literal["Hill Yield Criterion"] = Field(
        default="Hill Yield Criterion", repr=False, frozen=True
    )
    yield_stress_ratio_x: Quantity | None = Field(
        default=None,
        description="The yield stress ratio in the x direction.",
    )
    yield_stress_ratio_y: Quantity | None = Field(
        default=None,
        description="The yield stress ratio in the y direction.",
    )
    yield_stress_ratio_z: Quantity | None = Field(
        default=None,
        description="The yield stress ratio in the z direction.",
    )
    yield_stress_ratio_xy: Quantity | None = Field(
        default=None,
        description="The yield stress ratio in the xy direction.",
    )
    yield_stress_ratio_xz: Quantity | None = Field(
        default=None,
        description="The yield stress ratio in the xz direction.",
    )
    yield_stress_ratio_yz: Quantity | None = Field(
        default=None,
        description="The yield stress ratio in the yz direction.",
    )
    creep_stress_ratio_x: Quantity | None = Field(
        default=None,
        description="The creep stress ratio in the x direction.",
    )
    creep_stress_ratio_y: Quantity | None = Field(
        default=None,
        description="The creep stress ratio in the y direction.",
    )
    creep_stress_ratio_z: Quantity | None = Field(
        default=None,
        description="The creep stress ratio in the z direction.",
    )
    creep_stress_ratio_xy: Quantity | None = Field(
        default=None,
        description="The creep stress ratio in the xy direction.",
    )
    creep_stress_ratio_xz: Quantity | None = Field(
        default=None,
        description="The creep stress ratio in the xz direction.",
    )
    creep_stress_ratio_yz: Quantity | None = Field(
        default=None,
        description="The creep stress ratio in the yz direction.",
    )

    @model_validator(mode="before")
    def _initialize_qualifiers(cls, values) -> dict:
        expected_qualifiers = {
            SEPARATED_CREEP_QUALIFIER: [
                "No",
                QualifierType.RANGE,
                ["Yes", "No"],
            ]
        }
        values["model_qualifiers"] = validate_and_initialize_model_qualifiers(
            values, expected_qualifiers
        )
        return values

    def _dependent_parameter_names(self) -> list[str]:
        """Exclude the creep stress ratios unless separated creep potentials are used.

        Returns
        -------
        list[str]
            Names of the dependent parameters.
        """
        dependent_parameters = super()._dependent_parameter_names()
        if self._has_separated_creep_potentials():
            return dependent_parameters
        return [name for name in dependent_parameters if not name.startswith("creep_")]

    def _has_separated_creep_potentials(self) -> bool:
        return any(
            qualifier.name == SEPARATED_CREEP_QUALIFIER and qualifier.value == "Yes"
            for qualifier in self.model_qualifiers
        )
