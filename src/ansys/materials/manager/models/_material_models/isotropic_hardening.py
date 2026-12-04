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


class IsotropicHardening(MaterialModel):
    """Represents an isotropic hardening material model."""

    name: Literal["Isotropic Hardening"] = Field(
        default="Isotropic Hardening", repr=False, frozen=True
    )

    stress: Quantity | None = Field(
        default=None,
        description="Stress values for the material.",
    )

    @model_validator(mode="before")
    def _initialize_qualifiers(cls, values) -> dict:
        expected_qualifiers = {"Definition": ["Multilinear", QualifierType.STRICT]}
        values["model_qualifiers"] = validate_and_initialize_model_qualifiers(
            values, expected_qualifiers
        )
        return values

    def validate_model(self):
        """Override the validate_model implementation from the baseclass.

        Raises
        ------
        Exception
            If the plastic strain independent parameter has not been provided.
        """
        is_plastic_strain = [
            True if ind_par.name == "Plastic Strain" else False
            for ind_par in self.independent_parameters
        ]
        if not any(is_plastic_strain):
            raise Exception(
                "Plastic Strain has not been provided for the isotropic hardening model."
            )
        super().validate_model()
