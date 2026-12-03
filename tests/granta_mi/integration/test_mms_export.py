# Copyright (C) 2022 - 2026 ANSYS, Inc. and/or its affiliates.
# SPDX-License-Identifier: MIT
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

import math

import pytest

from ansys.materials.manager._models._common.tabular_quantity import TabularQuantity
from ansys.materials.manager._models._material_models.density import Density
from ansys.materials.manager._models._material_models.elasticity_isotropic import (
    ElasticityIsotropic,
)
from ansys.materials.manager._models.material import Material
from ansys.materials.manager.parsers.granta_mi.granta_material_reader import GrantaMaterialReader

DATABASE_KEY = "MI_Training"
RECORD_HISTORY_GUID = "d0237d48-ddd2-4916-b24c-86ba51f25b52"
PACKAGE_NAME = "Workbench"


@pytest.mark.integration
def test_export_material_by_record_history_guid(grantami_mms_client):
    export = grantami_mms_client.export_models(
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_HISTORY_GUID,
        package_name=PACKAGE_NAME,
        unit_system="SI (Consistent)",
    )

    materials = GrantaMaterialReader(export).convert_materials()
    assert set(materials) == {RECORD_HISTORY_GUID}
    material = materials[RECORD_HISTORY_GUID]
    assert material.name == "250 maraging steel, maraged at 900F"
    assert isinstance(material, Material)
    assert material.mat_id == 1
    assert material.guid == RECORD_HISTORY_GUID

    density = material.get_model_by_name("Density")
    assert isinstance(density, Density)
    assert density.density.value[0] == pytest.approx(7916.3510550063405)
    assert density.density.unit == "kg m^-3"

    elasticity = material.get_model_by_name("Elasticity")
    assert isinstance(elasticity, ElasticityIsotropic)
    modulus = elasticity.youngs_modulus
    ratio = elasticity.poissons_ratio
    assert isinstance(modulus, TabularQuantity)
    assert isinstance(ratio, TabularQuantity)
    assert modulus.unit == "Pa"
    assert ratio.unit == ""
    assert len(modulus.independent_parameters) == len(ratio.independent_parameters) == 1
    modulus_temperature = modulus.independent_parameters[0]
    ratio_temperature = ratio.independent_parameters[0]
    assert modulus_temperature.name == ratio_temperature.name == "Temperature"
    assert modulus_temperature.values is not None
    assert ratio_temperature.values is not None
    assert modulus_temperature.values.unit == ratio_temperature.values.unit == "C"
    temperatures = modulus_temperature.values.value
    assert len(temperatures) == len(modulus.value) == len(ratio.value) == 8
    assert list(ratio_temperature.values.value) == pytest.approx(temperatures)
    assert all(
        math.isfinite(temperature)
        and math.isfinite(youngs_modulus)
        and math.isfinite(poisson_ratio)
        for temperature, youngs_modulus, poisson_ratio in zip(
            temperatures, modulus.value, ratio.value
        )
    )
    assert temperatures[0] == pytest.approx(-75.08600610351561)
    assert modulus.value[0] == pytest.approx(194782103921.27917)
    assert ratio.value[0] == pytest.approx(0.31626325723752235)


@pytest.mark.integration
@pytest.mark.parametrize(
    "unit_system,expected_density,expected_unit",
    [
        ("SI (Consistent)", 7916.3510550063405, "kg/m^3"),
        ("US Customary", 0.2859963261393846, "lb/in^3"),
    ],
)
def test_export_material_in_unit_system(
    grantami_mms_client, unit_system, expected_density, expected_unit
):
    export = grantami_mms_client.export_models(
        database_key=DATABASE_KEY,
        record_history_guids=RECORD_HISTORY_GUID,
        package_name=PACKAGE_NAME,
        unit_system=unit_system,
    )

    assert len(export.materials) == 1
    material = export.materials[0]
    assert material.material_id == RECORD_HISTORY_GUID

    models = {model.model_id: model for model in material.models}
    density = models["density"].properties[0]
    assert density.numeric_value == pytest.approx(expected_density)
    assert density.unit == expected_unit

    converted = GrantaMaterialReader(export).convert_materials()[RECORD_HISTORY_GUID]
    converted_density = converted.get_model_by_name("Density").density
    assert converted_density.value[0] == pytest.approx(expected_density)
    assert converted_density.to("kg m^-3").value[0] == pytest.approx(7916.3510550063405)
    elasticity = converted.get_model_by_name("Elasticity")
    assert isinstance(elasticity.youngs_modulus, TabularQuantity)
    assert elasticity.youngs_modulus.values.to("Pa").value[0] == pytest.approx(194782103921.27917)
    assert elasticity.poissons_ratio.value[0] == pytest.approx(0.31626325723752235)


@pytest.mark.integration
def test_leather_export_has_no_temperature_dependent_models(grantami_mms_client):
    export = grantami_mms_client.export_models(
        database_key=DATABASE_KEY,
        record_history_guids="220d1e78-e642-4a3f-b26e-0caa0867b1d2",
        package_name=PACKAGE_NAME,
        unit_system="SI (Consistent)",
    )

    assert len(export.materials) == 1
    material = export.materials[0]
    assert material.material_name == "Leather"
    assert material.models
    temperature_dependent_models = [
        model.model_id
        for model in material.models
        if isinstance(model.properties, list)
        for prop in model.properties
        if isinstance(prop.columns, list)
        for column in prop.columns
        if column.name == "Temperature" and column.is_free_parameter is True
    ]
    assert not temperature_dependent_models
