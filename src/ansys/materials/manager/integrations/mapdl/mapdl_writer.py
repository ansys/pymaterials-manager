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

"""Writer that converts materials into MAPDL commands."""

from functools import singledispatchmethod

import numpy as np

from ...models import (
    CrystalPlasticity,
    Density,
    ElasticityAnisotropic,
    HillYieldCriterion,
    IsotropicHardening,
    IsotropicHardeningVoceLaw,
    Material,
    MaterialModel,
)
from ...models._common import _MapdlCore
from ..base_visitor import BaseVisitor
from ..material_model_writer_visitor import UnsupportedMaterialModelError
from ._mapdl_commands_parser import (
    TABLE_LABELS,
    TABLE_TBOPT,
    get_table_label,
    get_tbopt,
    write_constant_properties,
    write_interpolation_options,
    write_table_dep_values,
    write_table_value_per_temperature,
    write_table_values,
    write_tb_points_for_temperature,
    write_temperature_reference_value,
    write_temperature_table_values,
)
from ._mapdl_crystal_plasticity import (
    CRYSTAL_PLASTICITY_COMPANION_MODELS,
    fill_grain_placeholders,
    get_crystal_plasticity_model,
    write_crystal_plasticity_material,
)
from ._mapdl_model_map import MATERIAL_MODEL_MAP


class MapdlWriter(BaseVisitor):
    """Write materials to MAPDL APDL command strings via the visitor pattern."""

    def __init__(self, materials: list[Material]):
        """Initialize the Mapdl visitor."""
        super().__init__(materials=materials, model_map=MATERIAL_MODEL_MAP)
        self.visit_materials()

    def _write_standard(self, material_model: MaterialModel) -> str:
        """
        Write standard properties.

        Returns
        -------
        str
            MAPDL command lines for the model.
        """
        aligned_model = material_model.flatten_parameter_grids()
        dependent_parameters_dict = self._populate_dependent_parameters(aligned_model)
        dependent_parameters_labels = list(dependent_parameters_dict.keys())
        dependent_parameters_value = []
        dependent_parameters_units = []
        for quantity in dependent_parameters_dict.values():
            dependent_parameters_value.append(quantity.value.tolist())
            dependent_parameters_units.append(quantity.unit)
        material_string = ""
        if not aligned_model.independent_parameters:
            material_string += write_constant_properties(
                labels=dependent_parameters_labels,
                properties=dependent_parameters_value,
                property_units=dependent_parameters_units,
                material_id=None,
            )
            return material_string
        else:
            if (
                len(aligned_model.independent_parameters) == 1
                and aligned_model.independent_parameters[0].name.lower() == "temperature"
            ):
                if len(aligned_model.independent_parameters[0].values.value) == 1:
                    material_string += write_constant_properties(
                        labels=dependent_parameters_labels,
                        properties=dependent_parameters_value,
                        property_units=dependent_parameters_units,
                        material_id=None,
                    )
                    return material_string
                else:
                    material_string += write_temperature_table_values(
                        labels=dependent_parameters_labels,
                        dependent_parameters=dependent_parameters_value,
                        dependent_parameters_unit=dependent_parameters_units,
                        material_id=None,
                        temperature_parameter=aligned_model.independent_parameters[0],
                    )
                    return material_string
            else:
                table_label = get_table_label(material_model.__class__.__name__)
                tb_opt = get_tbopt(material_model.__class__.__name__)
                parameters_str, table_str = write_table_values(
                    label=table_label,
                    dependent_parameters=dependent_parameters_value,
                    material_id=None,
                    independent_parameters=aligned_model.independent_parameters,
                    tb_opt=tb_opt,
                )
                material_string += parameters_str + "\n" + table_str
                return material_string

    def visit_standard(self, material_model: Density) -> str:
        """
        Visit standard.

        Returns
        -------
        str
            MAPDL command lines, including interpolation options if present.
        """
        material_string = self._write_standard(material_model)
        if material_model.interpolation_options:
            interpolation_string = write_interpolation_options(
                interpolation_options=material_model.interpolation_options,
                independent_parameters=material_model.independent_parameters,
            )
            material_string += "\n" + interpolation_string
        return material_string

    def visit_anisotropic(self, material_model: ElasticityAnisotropic) -> str:
        """
        Visit anisotropic.

        Returns
        -------
        str
            MAPDL ``TB`` and ``TBDATA`` command lines.
        """
        dependent_parameters_dict = self._populate_dependent_parameters(material_model)
        material_string = write_table_dep_values(
            material_id=None,
            label="ELASTIC",
            dependent_values=dependent_parameters_dict["lower_triangular"],
            tb_opt="AELS",
        )
        return material_string

    def visit_hill_yield_criterion(self, material_model: HillYieldCriterion) -> str:
        """
        Visit hill yield criterion.

        Returns
        -------
        str
            MAPDL command lines, including interpolation options if present.
        """
        label = "HILL"
        dependent_parameters_dict = self._populate_dependent_parameters(material_model)
        dependent_values = next(iter(dependent_parameters_dict.values()))
        tb_opt = next(iter(dependent_parameters_dict.keys()))
        if not material_model.independent_parameters:
            dependent_values = [
                dep_val[0] for dep_val in dependent_values if isinstance(dep_val, np.ndarray)
            ]
            material_string = write_table_dep_values(
                material_id=None,
                label=label,
                dependent_values=dependent_values,
                tb_opt=tb_opt,
            )
            return material_string
        elif (
            len(material_model.independent_parameters) == 1
            and material_model.independent_parameters[0].name == "Temperature"
        ):
            if len(material_model.independent_parameters[0].values.value) == 1:
                material_string = write_table_dep_values(
                    material_id=None,
                    label=label,
                    dependent_values=dependent_values,
                    tb_opt=tb_opt,
                )
            else:
                material_string = write_table_value_per_temperature(
                    label=label,
                    material_id=None,
                    dependent_parameters=dependent_values,
                    temperature_parameter=material_model.independent_parameters[0],
                    tb_opt=tb_opt,
                )
            return material_string
        else:
            parameters_str, table_str = write_table_values(
                label=label,
                dependent_parameters=dependent_values,
                material_id=None,
                independent_parameters=material_model.independent_parameters,
                tb_opt=tb_opt,
            )
            material_string = parameters_str + "\n" + table_str

        if material_model.interpolation_options:
            interpolation_string = write_interpolation_options(
                interpolation_options=material_model.interpolation_options,
                independent_parameters=material_model.independent_parameters,
            )
            material_string += "\n" + interpolation_string

        return material_string

    def visit_isotropic_harderning(self, material_model: IsotropicHardening) -> str:
        """
        Write isotropic hardening.

        Returns
        -------
        str
            MAPDL command lines, including interpolation options if present.

        Raises
        ------
        Exception
            If the model depends on variables other than temperature.
        """
        plastic_strain = next(
            ind_param.values.value.tolist()
            for ind_param in material_model.independent_parameters
            if ind_param.name == "Plastic Strain"
        )
        temperature = [
            ind_param.values.value.tolist()
            for ind_param in material_model.independent_parameters
            if ind_param.name == "Temperature"
        ]
        table_parameters = [
            plastic_strain,
            material_model.stress.value.tolist(),
        ]
        table_label = TABLE_LABELS[material_model.__class__.__name__]
        table_tbopt = TABLE_TBOPT[material_model.__class__.__name__]
        if len(material_model.independent_parameters) == 1:
            temperature_parameter = len(table_parameters[0]) * [0]
            material_string = write_tb_points_for_temperature(
                label=table_label,
                table_parameters=table_parameters,
                material_id=None,
                temperature_parameter=temperature_parameter,
                tb_opt=table_tbopt,
            )

        elif len(material_model.independent_parameters) == 2 and len(temperature) == 1:
            material_string = write_tb_points_for_temperature(
                label=table_label,
                table_parameters=table_parameters,
                material_id=None,
                temperature_parameter=temperature[0],
                tb_opt=table_tbopt,
            )
        else:
            raise Exception("Only variable supported at the moment is temperature")

        if material_model.interpolation_options:
            interpolation_string = write_interpolation_options(
                interpolation_options=material_model.interpolation_options,
                independent_parameters=material_model.independent_parameters,
            )
            material_string += "\n" + interpolation_string

        return material_string

    def visit_isotropic_hardening_voce_law(self, material_model: IsotropicHardeningVoceLaw) -> str:
        """
        Write isotropic hardening with the Voce law.

        Returns
        -------
        str
            MAPDL command lines for the Voce hardening law.

        Raises
        ------
        ValueError
            If a Voce coefficient is missing, if the independent parameters are not a single
            temperature, or if coefficient and temperature lengths differ.
        """
        coefficients = [
            material_model.initial_yield_stress,
            material_model.linear_coefficient,
            material_model.exponential_coefficient,
            material_model.exponential_saturation_parameter,
        ]
        if any(coefficient is None for coefficient in coefficients):
            raise ValueError("All four Voce hardening coefficients are required for MAPDL.")

        dependent_parameters = [coefficient.value.tolist() for coefficient in coefficients]
        if not material_model.independent_parameters:
            return write_table_dep_values(
                material_id=None,
                label="NLISO",
                dependent_values=[values[0] for values in dependent_parameters],
                tb_opt="VOCE",
            )

        if (
            len(material_model.independent_parameters) != 1
            or material_model.independent_parameters[0].name != "Temperature"
        ):
            raise ValueError("Only temperature-dependent Voce hardening is supported by MAPDL.")

        temperature_parameter = material_model.independent_parameters[0]
        if any(
            len(values) != len(temperature_parameter.values.value)
            for values in dependent_parameters
        ):
            raise ValueError("Voce coefficient values must match the temperature values.")

        return write_table_value_per_temperature(
            label="NLISO",
            material_id=None,
            dependent_parameters=dependent_parameters,
            temperature_parameter=temperature_parameter,
            tb_opt="VOCE",
        )

    @singledispatchmethod
    def visit(self, material_model: MaterialModel, *, material_name: str) -> None:
        """
        Dispatch MAPDL serialization by model type.

        Raises
        ------
        UnsupportedMaterialModelError
            If no handler is registered for the type of ``material_model``.
        """
        raise UnsupportedMaterialModelError(
            f"{type(self).__name__} has no visit handler for {material_model.__class__.__name__}"
        )

    @visit.register(MaterialModel)
    def _visit_standard_model(self, material_model: MaterialModel, *, material_name: str) -> None:
        """Visit standard MAPDL material models."""
        if isinstance(
            material_model, CRYSTAL_PLASTICITY_COMPANION_MODELS
        ) and self._has_crystal_plasticity(material_name):
            return  # written as TB,ELASTIC / TB,CTE together with TB,XTAL
        model = self.visit_standard(material_model)
        self._material_repr[material_name].append(model)

    @visit.register(CrystalPlasticity)
    def _visit_crystal_plasticity_model(
        self, material_model: CrystalPlasticity, *, material_name: str
    ) -> None:
        """Visit crystal plasticity: TB,ELASTIC, TB,CTE and the TB,XTAL tables."""
        material = next(m for m in self._materials if m.name == material_name)
        self._material_repr[material_name].append(write_crystal_plasticity_material(material))

    def _has_crystal_plasticity(self, material_name: str) -> bool:
        material = next((m for m in self._materials if m.name == material_name), None)
        return material is not None and get_crystal_plasticity_model(material) is not None

    @visit.register(ElasticityAnisotropic)
    def _visit_anisotropic_model(
        self, material_model: ElasticityAnisotropic, *, material_name: str
    ) -> None:
        """Visit anisotropic elasticity."""
        model = self.visit_anisotropic(material_model)
        self._material_repr[material_name].append(model)

    @visit.register(HillYieldCriterion)
    def _visit_hill_yield_model(
        self, material_model: HillYieldCriterion, *, material_name: str
    ) -> None:
        """Visit Hill yield criterion."""
        model = self.visit_hill_yield_criterion(material_model)
        self._material_repr[material_name].append(model)

    @visit.register(IsotropicHardening)
    def _visit_isotropic_hardening_model(
        self, material_model: IsotropicHardening, *, material_name: str
    ) -> None:
        """Visit isotropic hardening."""
        model = self.visit_isotropic_harderning(material_model)
        self._material_repr[material_name].append(model)

    @visit.register(IsotropicHardeningVoceLaw)
    def _visit_isotropic_hardening_voce_law_model(
        self, material_model: IsotropicHardeningVoceLaw, *, material_name: str
    ) -> None:
        """Visit Voce-law isotropic hardening."""
        model = self.visit_isotropic_hardening_voce_law(material_model)
        self._material_repr[material_name].append(model)

    def write(
        self,
        client: _MapdlCore | None = None,
        material_names: list[str] | None = None,
        material_ids: list[int] | None = None,
        reference_temperatures: list[float] | None = None,
        crystal_orientations: list[tuple[float, float, float] | None] | None = None,
        grain_ids: list[int | None] | None = None,
    ) -> list[str] | None:
        """
        Write the materials into MAPDL representation.

        The same material can be written several times under different IDs by repeating its
        name in ``material_names``, e.g. one MAPDL material per grain of a polycrystal.

        Parameters
        ----------
        client : _MapdlCore | None
            MAPDL client to write to. If None, return the material strings.
        material_names : list[str] | None
            List of material names to write. If None, write all materials.
        material_ids : list[int] | None
            List of material ids to write. If None, get the ids from the materials.
        reference_temperatures : list[float] | None
            List of reference temperatures to write. If None, use default values.
        crystal_orientations : list[tuple[float, float, float] | None] | None
            Crystal plasticity only: Bunge Euler angles (phi1, Phi, phi2) in degrees of each
            written material (TB,XTAL ORIE). None entries or None: 0, 0, 0.
        grain_ids : list[int | None] | None
            Crystal plasticity only: grain ID of each written material (TB,XTAL XPARAM).
            None entries or None: the material ID.

        Returns
        -------
        list[str] | None
            List of material strings if client is None, else None.
        """
        if material_names is None:
            material_names = []
            for material in self._materials:
                material_names.append(material.name)
        if material_ids is None:
            material_ids = []
            for material in material_names:
                material_ids.append(self.get_material_id(material))
        for argument_name, argument in (
            ("crystal_orientations", crystal_orientations),
            ("grain_ids", grain_ids),
        ):
            if argument is None:
                continue
            if len(argument) != len(material_names):
                raise ValueError(
                    f"{argument_name} must have one entry per written material "
                    f"({len(material_names)}), got {len(argument)}."
                )
            for name, value in zip(material_names, argument):
                if value is not None and not self._has_crystal_plasticity(name):
                    raise ValueError(
                        f"{argument_name} given for material '{name}', which has no crystal "
                        "plasticity model."
                    )

        materials = []
        for idx, material_name in enumerate(material_names):
            ref_temp_string = None
            if reference_temperatures:
                ref_temp_string = write_temperature_reference_value(
                    material_ids[idx], reference_temperatures[idx]
                )
            if ref_temp_string is None:
                models = self._material_repr[material_name]
            else:
                models = [ref_temp_string] + self._material_repr[material_name]

            merged_models = "".join(s.replace("None", str(material_ids[idx])) for s in models)
            merged_models = fill_grain_placeholders(
                merged_models,
                material_id=material_ids[idx],
                orientation=crystal_orientations[idx] if crystal_orientations else None,
                grain_id=grain_ids[idx] if grain_ids else None,
            )
            materials.append(merged_models)

        if client is None:
            return materials
        else:
            client.prep7()
            for material in materials:
                client.input_strings(material)
        return
