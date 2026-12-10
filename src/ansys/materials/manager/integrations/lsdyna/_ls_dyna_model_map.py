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
from .._common import ModelInfo

MATERIAL_MODEL_MAP = {
    # Labels are the LS-DYNA field names of the constant keywords, used as keys of the
    # translated model data. Temperature tables add an "i" suffix (e.g. ``*MAT_023``).
    Density: ModelInfo(labels=["ro"], attributes=["density"]),
    ZeroThermalStrainReferenceTemperatureIsotropic: ModelInfo(
        labels=["tref"], attributes=["zero_thermal_strain_reference_temperature"]
    ),
    CoefficientofThermalExpansionIsotropic: ModelInfo(
        labels=["alpha"], attributes=["coefficient_of_thermal_expansion"]
    ),
    CoefficientofThermalExpansionOrthotropic: ModelInfo(
        labels=["aa", "ab", "ac"],
        attributes=[
            "coefficient_of_thermal_expansion_x",
            "coefficient_of_thermal_expansion_y",
            "coefficient_of_thermal_expansion_z",
        ],
    ),
    SpecificHeat: ModelInfo(labels=["hc"], attributes=["specific_heat"]),
    ThermalConductivityIsotropic: ModelInfo(labels=["tc"], attributes=["thermal_conductivity"]),
    ThermalConductivityOrthotropic: ModelInfo(
        labels=["k1", "k2", "k3"],
        attributes=[
            "thermal_conductivity_x",
            "thermal_conductivity_y",
            "thermal_conductivity_z",
        ],
    ),
    IsotropicHardeningVoceLaw: ModelInfo(
        labels=["sigy", "qr1", "cr1"],
        attributes=[
            "initial_yield_stress",
            "exponential_coefficient",
            "exponential_saturation_parameter",
        ],
    ),
    # Stress-strain curves, translated by a dedicated visit handler.
    IsotropicHardening: ModelInfo(),
    ElasticityIsotropic: ModelInfo(
        labels=["e", "pr"], attributes=["youngs_modulus", "poissons_ratio"]
    ),
    # The minor Poisson's ratios (prba, prcb, prca) are derived by the visit handler.
    ElasticityOrthotropic: ModelInfo(
        labels=[
            "ea",
            "eb",
            "ec",
            "gab",
            "gbc",
            "gca",
        ],
        attributes=[
            "youngs_modulus_x",
            "youngs_modulus_y",
            "youngs_modulus_z",
            "shear_modulus_xy",
            "shear_modulus_yz",
            "shear_modulus_xz",
        ],
    ),
    ElasticityAnisotropic: ModelInfo(
        labels=[
            "c11",
            "c12",
            "c13",
            "c14",
            "c15",
            "c16",
            "c22",
            "c23",
            "c24",
            "c25",
            "c26",
            "c33",
            "c34",
            "c35",
            "c36",
            "c44",
            "c45",
            "c46",
            "c55",
            "c56",
            "c66",
        ],
        attributes=[
            "c_11",
            "c_12",
            "c_13",
            "c_14",
            "c_15",
            "c_16",
            "c_22",
            "c_23",
            "c_24",
            "c_25",
            "c_26",
            "c_33",
            "c_34",
            "c_35",
            "c_36",
            "c_44",
            "c_45",
            "c_46",
            "c_55",
            "c_56",
            "c_66",
        ],
    ),
}
