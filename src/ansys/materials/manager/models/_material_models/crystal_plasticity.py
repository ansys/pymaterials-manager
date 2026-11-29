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

"""Crystal plasticity material models (MAPDL ``TB,XTAL``).

One MatML property, ``Crystal Plasticity``, with the ``Behavior`` qualifier selecting the
crystal structure, so the MatML reader resolves the class from the name like the other
models (``Crystal Plasticity`` + ``FCC`` -> ``CrystalPlasticityFCC``).

What belongs to the material (crystal structure, hardening, flow) is stored as ``Quantity``
fields so it can be temperature dependent through ``independent_parameters``. The crystal
orientation and grain ID are not material properties: they differ for every grain of a
microstructure and are given when writing the material to a solver (see
``MapdlWriter.write(crystal_orientations=..., grain_ids=...)``).

Option flags of ``TB,XTAL`` are string model qualifiers:

- ``Formulation``: ``Power Law`` (FORM 1) or ``Exponential`` (FORM 2)
- ``Slip Family Hardening``: ``Yes`` (XPARAM C5 = 0) or ``No`` (C5 = 1)
- ``Active Slip Families``: comma separated 0/1 flags, one per slip family
- ``Orientation Transformation``: ``Straight`` (XPARAM C2 = 0) or ``Transformed`` (C2 = 1)

Elastic constants and thermal expansion are not part of this model; use the elasticity and
coefficient of thermal expansion models of the same material (written by MAPDL as
``TB,ELASTIC`` and ``TB,CTE`` when the material contains a crystal plasticity model).
"""

from typing import ClassVar, Dict, Literal

from ansys.units import Quantity
from pydantic import Field, model_validator

from .._common import (
    MaterialModel,
    QualifierType,
    validate_and_initialize_model_qualifiers,
)


class CrystalPlasticity(MaterialModel):
    """Common part of the crystal plasticity models; use one of the subclasses."""

    name: Literal["Crystal Plasticity"] = Field(
        default="Crystal Plasticity", repr=False, frozen=True
    )

    # MAPDL TB,XTAL constants that depend only on the crystal structure
    CRYSTAL_STRUCTURE: ClassVar[str] = ""
    CRYSTAL_INDEX: ClassVar[int] = 0  # XPARAM C1
    NUMBER_OF_SLIP_FAMILIES: ClassVar[int] = 0  # NSLFAM
    NUMBER_OF_SLIP_SYSTEMS: ClassVar[int] = 0  # XPARAM C4
    FLOW_TBOPT: ClassVar[str] = ""  # FLFCC / FLHCP / FLBCC
    FLOW_ATTRIBUTES: ClassVar[list[str]] = []  # in TBDATA order

    # --- hardness, shared by all slip families (TB,XTAL HARD, last three constants) ------
    hardness_modulus_exponent: Quantity | None = Field(
        default=None, description="Power dependence of the hardness moduli (Eq. 4-74)."
    )
    saturation_hardness_exponent: Quantity | None = Field(
        default=None, description="Power dependence of the saturation hardness (Eq. 4-76)."
    )
    cross_hardness_parameter: Quantity | None = Field(
        default=None, description="Cross hardness parameter (Eq. 4-73)."
    )

    @model_validator(mode="before")
    def _initialize_qualifiers(cls, values) -> Dict:
        expected_qualifiers = {
            "Behavior": [cls.CRYSTAL_STRUCTURE, QualifierType.STRICT],
            "Formulation": ["Power Law", QualifierType.RANGE, ["Power Law", "Exponential"]],
            "Slip Family Hardening": ["Yes", QualifierType.RANGE, ["Yes", "No"]],
            "Active Slip Families": [
                ",".join(["1"] * cls.NUMBER_OF_SLIP_FAMILIES),
                QualifierType.FREE,
            ],
            "Orientation Transformation": [
                "Straight",
                QualifierType.RANGE,
                ["Straight", "Transformed"],
            ],
        }
        values["model_qualifiers"] = validate_and_initialize_model_qualifiers(
            values, expected_qualifiers
        )
        return values

    def get_qualifier(self, name: str) -> str:
        """Value of a model qualifier."""
        return next(q.value for q in self.model_qualifiers if q.name == name)

    def active_slip_families(self) -> list[int]:
        """Active (1) / inactive (0) flag of every slip family."""
        flags = [int(v) for v in self.get_qualifier("Active Slip Families").split(",")]
        if len(flags) != self.NUMBER_OF_SLIP_FAMILIES or any(f not in (0, 1) for f in flags):
            raise ValueError(
                f"'Active Slip Families' must have {self.NUMBER_OF_SLIP_FAMILIES} comma "
                f"separated 0/1 values for {self.CRYSTAL_STRUCTURE}, got {flags}."
            )
        return flags

    def hardness_attributes(self) -> list[str]:
        """Field names of the TB,XTAL HARD constants, in TBDATA order."""
        families = range(1, self.NUMBER_OF_SLIP_FAMILIES + 1)
        return (
            [f"initial_hardness_{i}" for i in families]
            + [f"hardness_modulus_{i}" for i in families]
            + [f"saturation_hardness_{i}" for i in families]
            + [
                "hardness_modulus_exponent",
                "saturation_hardness_exponent",
                "cross_hardness_parameter",
            ]
        )


class CrystalPlasticityFCC(CrystalPlasticity):
    """Crystal plasticity, face-centered cubic crystal (1 slip family, 12 slip systems)."""

    CRYSTAL_STRUCTURE: ClassVar[str] = "FCC"
    CRYSTAL_INDEX: ClassVar[int] = 1
    NUMBER_OF_SLIP_FAMILIES: ClassVar[int] = 1
    NUMBER_OF_SLIP_SYSTEMS: ClassVar[int] = 12
    FLOW_TBOPT: ClassVar[str] = "FLFCC"
    FLOW_ATTRIBUTES: ClassVar[list[str]] = [
        "slip_pre_exponential",
        "slip_exponent_p",
        "slip_exponent_q",
        "thermal_to_athermal_ratio",
        "activation_energy",
        "lattice_c_over_a",
    ]

    initial_hardness_1: Quantity | None = Field(default=None, description="Initial hardness.")
    hardness_modulus_1: Quantity | None = Field(default=None, description="Hardness modulus.")
    saturation_hardness_1: Quantity | None = Field(default=None, description="Saturation hardness.")
    slip_pre_exponential: Quantity | None = Field(
        default=None, description="Slip pre-exponential, inverse time (FLFCC C1)."
    )
    slip_exponent_p: Quantity | None = Field(
        default=None, description="Slip power dependence p (Eq. 4-69, FLFCC C2)."
    )
    slip_exponent_q: Quantity | None = Field(
        default=None, description="Slip power dependence q (Eq. 4-69, FLFCC C3)."
    )
    thermal_to_athermal_ratio: Quantity | None = Field(
        default=None,
        description="Initial ratio of thermal to athermal slip resistance (FLFCC C4).",
    )
    activation_energy: Quantity | None = Field(
        default=None, description="Activation energy (FLFCC C5)."
    )
    lattice_c_over_a: Quantity | None = Field(
        default=None, description="Lattice c/a ratio (FLFCC C6)."
    )


class CrystalPlasticityBCC(CrystalPlasticity):
    """Crystal plasticity, body-centered cubic crystal (3 slip families, 48 slip systems)."""

    CRYSTAL_STRUCTURE: ClassVar[str] = "BCC"
    CRYSTAL_INDEX: ClassVar[int] = 3
    NUMBER_OF_SLIP_FAMILIES: ClassVar[int] = 3
    NUMBER_OF_SLIP_SYSTEMS: ClassVar[int] = 48
    FLOW_TBOPT: ClassVar[str] = "FLBCC"
    FLOW_ATTRIBUTES: ClassVar[list[str]] = CrystalPlasticityFCC.FLOW_ATTRIBUTES

    initial_hardness_1: Quantity | None = Field(default=None, description="Family 1.")
    initial_hardness_2: Quantity | None = Field(default=None, description="Family 2.")
    initial_hardness_3: Quantity | None = Field(default=None, description="Family 3.")
    hardness_modulus_1: Quantity | None = Field(default=None, description="Family 1.")
    hardness_modulus_2: Quantity | None = Field(default=None, description="Family 2.")
    hardness_modulus_3: Quantity | None = Field(default=None, description="Family 3.")
    saturation_hardness_1: Quantity | None = Field(default=None, description="Family 1.")
    saturation_hardness_2: Quantity | None = Field(default=None, description="Family 2.")
    saturation_hardness_3: Quantity | None = Field(default=None, description="Family 3.")
    slip_pre_exponential: Quantity | None = Field(
        default=None, description="Slip pre-exponential, inverse time (FLBCC C1)."
    )
    slip_exponent_p: Quantity | None = Field(default=None, description="FLBCC C2.")
    slip_exponent_q: Quantity | None = Field(default=None, description="FLBCC C3.")
    thermal_to_athermal_ratio: Quantity | None = Field(
        default=None,
        description="Constant ratio of thermal to athermal slip resistance (FLBCC C4).",
    )
    activation_energy: Quantity | None = Field(default=None, description="FLBCC C5.")
    lattice_c_over_a: Quantity | None = Field(default=None, description="FLBCC C6.")


class CrystalPlasticityHCP(CrystalPlasticity):
    """Crystal plasticity, hexagonal close-packed crystal (5 slip families, 30 slip systems)."""

    CRYSTAL_STRUCTURE: ClassVar[str] = "HCP"
    CRYSTAL_INDEX: ClassVar[int] = 2
    NUMBER_OF_SLIP_FAMILIES: ClassVar[int] = 5
    NUMBER_OF_SLIP_SYSTEMS: ClassVar[int] = 30
    FLOW_TBOPT: ClassVar[str] = "FLHCP"
    FLOW_ATTRIBUTES: ClassVar[list[str]] = [
        "slip_pre_exponential",
        "slip_exponent_m",
        "lattice_c_over_a",
    ]

    initial_hardness_1: Quantity | None = Field(default=None, description="Family 1.")
    initial_hardness_2: Quantity | None = Field(default=None, description="Family 2.")
    initial_hardness_3: Quantity | None = Field(default=None, description="Family 3.")
    initial_hardness_4: Quantity | None = Field(default=None, description="Family 4.")
    initial_hardness_5: Quantity | None = Field(default=None, description="Family 5.")
    hardness_modulus_1: Quantity | None = Field(default=None, description="Family 1.")
    hardness_modulus_2: Quantity | None = Field(default=None, description="Family 2.")
    hardness_modulus_3: Quantity | None = Field(default=None, description="Family 3.")
    hardness_modulus_4: Quantity | None = Field(default=None, description="Family 4.")
    hardness_modulus_5: Quantity | None = Field(default=None, description="Family 5.")
    saturation_hardness_1: Quantity | None = Field(default=None, description="Family 1.")
    saturation_hardness_2: Quantity | None = Field(default=None, description="Family 2.")
    saturation_hardness_3: Quantity | None = Field(default=None, description="Family 3.")
    saturation_hardness_4: Quantity | None = Field(default=None, description="Family 4.")
    saturation_hardness_5: Quantity | None = Field(default=None, description="Family 5.")
    slip_pre_exponential: Quantity | None = Field(
        default=None, description="Slip pre-exponential, inverse time (FLHCP C1)."
    )
    slip_exponent_m: Quantity | None = Field(
        default=None, description="Slip power dependence m (Eq. 4-68, FLHCP C2)."
    )
    lattice_c_over_a: Quantity | None = Field(
        default=None, description="Lattice c/a ratio (FLHCP C3)."
    )
