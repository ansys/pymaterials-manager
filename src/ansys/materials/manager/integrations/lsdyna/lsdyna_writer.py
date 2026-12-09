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

"""Writer that converts materials into LS-DYNA material keywords."""

from collections.abc import Callable
from functools import singledispatchmethod
import warnings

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
    Material,
    MaterialModel,
    SpecificHeat,
    ThermalConductivityIsotropic,
    ThermalConductivityOrthotropic,
    ZeroThermalStrainReferenceTemperatureIsotropic,
)
from ...models._common import _DynaDeck, _DynaKeywordBase
from ..base_visitor import BaseVisitor
from ..material_model_writer_visitor import UnsupportedMaterialModelError
from ._ls_dyna_cards import STRUCTURAL_RULES, THERMAL_RULES, CurveRegistry
from ._ls_dyna_model_data import (
    ORTHOTROPIC_MINOR_POISSONS_RATIOS,
    Field,
    InvalidModelData,
    ModelData,
    hardening_curves,
    minor_poissons_ratio,
    model_fields,
    temperatures,
    values_of,
)
from ._ls_dyna_model_map import MATERIAL_MODEL_MAP


class LsDynaWriter(BaseVisitor):
    """
    Write materials to LS-DYNA keyword cards via the visitor pattern.

    Writing happens in two steps, because LS-DYNA merges several material models into one
    keyword:

    1. The ``visit`` handlers translate each material model into LS-DYNA data (values in
       LS-DYNA conventions with their temperature grid), independent of the keyword.
    2. For each material, the first matching card rule of ``_ls_dyna_cards`` selects and fills
       the keyword from the data of all its models.

    The keyword used for a material depends on its models and on whether they depend on the
    temperature:

    * Isotropic elasticity, constant: ``*MAT_ELASTIC``.
    * Orthotropic elasticity, constant: ``*MAT_ORTHOTROPIC_ELASTIC``.
    * Anisotropic elasticity: ``*MAT_ORTHOTROPIC_ELASTIC`` with the anisotropic option.
    * Orthotropic elasticity that depends on the temperature or with thermal expansion:
      ``*MAT_TEMPERATURE_DEPENDENT_ORTHOTROPIC``.
    * Isotropic elasticity that depends on the temperature, without hardening:
      ``*MAT_TEMPERATURE_DEPENDENT_ORTHOTROPIC`` with equal properties in all directions.
    * Isotropic elasticity with multilinear isotropic hardening:
      ``*MAT_PIECEWISE_LINEAR_PLASTICITY``, or ``*MAT_ELASTIC_VISCOPLASTIC_THERMAL`` if
      anything depends on the temperature or the material has a thermal expansion.
    * Isotropic elasticity with Voce hardening: ``*MAT_ELASTIC_VISCOPLASTIC_THERMAL``.
    * Specific heat and thermal conductivity: ``*MAT_THERMAL_ISOTROPIC`` and
      ``*MAT_THERMAL_ORTHOTROPIC``, or their ``_TD_LC`` variants if they depend on the
      temperature.

    Temperature-dependent data are written as ``*DEFINE_CURVE`` and ``*DEFINE_TABLE``
    keywords. Their ids are shared with the load curves of the model, so ``first_curve_id``
    can be used to avoid clashes. Temperature is the only independent parameter supported,
    besides the plastic strain of the hardening. Values are written as given, without unit
    conversion. The major Poisson's ratios of orthotropic elasticity (xy, yz, xz) are converted
    to the minor ones expected by LS-DYNA (PRBA, PRCB, PRCA), e.g. PRBA = nu_xy * E_y / E_x.

    Parameters
    ----------
    materials : list[Material]
        Materials to write.
    first_curve_id : int, default: 1
        First id used for the generated ``*DEFINE_CURVE`` and ``*DEFINE_TABLE`` keywords.
    """

    def __init__(self, materials: list[Material], first_curve_id: int = 1):
        """Initialize the ls dyna writer."""
        super().__init__(materials=materials, model_map=MATERIAL_MODEL_MAP)
        self._models_per_material: dict[str, dict[type, ModelData | InvalidModelData]] = {
            material.name: {} for material in materials
        }
        self._curves = CurveRegistry(first_id=first_curve_id)
        self.visit_materials()

    def _store(
        self,
        material_name: str,
        material_model: MaterialModel,
        translate: Callable[[MaterialModel], ModelData],
    ) -> None:
        """
        Translate a model and store its data for the card selection.

        A model that LS-DYNA cannot represent is stored as invalid: its error is raised only if
        a keyword uses it, otherwise the model is reported as ignored.
        """
        model = material_model.flatten_parameter_grids()
        try:
            data = translate(model)
        except ValueError as error:
            data = InvalidModelData(error)
        self._models_per_material[material_name][type(material_model)] = data

    def _mapped_fields(self, model: MaterialModel, grid: np.ndarray | None) -> dict[str, Field]:
        info = MATERIAL_MODEL_MAP[type(model)]
        return model_fields(model, info.labels, info.attributes, grid)

    @singledispatchmethod
    def visit(self, material_model: MaterialModel, *, material_name: str) -> None:
        """
        Translate a material model into LS-DYNA data, dispatched by model type.

        Raises
        ------
        UnsupportedMaterialModelError
            If no visit handler exists for the model type.
        """
        raise UnsupportedMaterialModelError(
            f"{type(self).__name__} has no visit handler for {material_model.__class__.__name__}"
        )

    @visit.register(Density)
    @visit.register(ZeroThermalStrainReferenceTemperatureIsotropic)
    def _visit_constant(self, material_model: MaterialModel, *, material_name: str) -> None:
        """Translate a model that LS-DYNA only accepts as a constant."""
        self._store(
            material_name,
            material_model,
            lambda model: ModelData(fields=self._mapped_fields(model, None)),
        )

    @visit.register(ElasticityIsotropic)
    @visit.register(ElasticityAnisotropic)
    @visit.register(CoefficientofThermalExpansionOrthotropic)
    @visit.register(SpecificHeat)
    @visit.register(ThermalConductivityIsotropic)
    @visit.register(ThermalConductivityOrthotropic)
    def _visit_temperature_dependent(
        self, material_model: MaterialModel, *, material_name: str
    ) -> None:
        """Translate a model whose fields map one to one to LS-DYNA, over temperature."""

        def translate(model):
            grid = temperatures(model)
            return ModelData(grid, self._mapped_fields(model, grid))

        self._store(material_name, material_model, translate)

    @visit.register(ElasticityOrthotropic)
    def _visit_orthotropic_elasticity(
        self, material_model: ElasticityOrthotropic, *, material_name: str
    ) -> None:
        """Translate orthotropic elasticity, with the minor Poisson's ratios of LS-DYNA."""

        def translate(model):
            grid = temperatures(model)
            fields = self._mapped_fields(model, grid)
            for name in ORTHOTROPIC_MINOR_POISSONS_RATIOS:
                values = minor_poissons_ratio(model, name)
                if values is not None:
                    fields[name] = Field(type(model).__name__, name, values, grid)
            return ModelData(grid, fields)

        self._store(material_name, material_model, translate)

    @visit.register(CoefficientofThermalExpansionIsotropic)
    def _visit_isotropic_expansion(
        self, material_model: CoefficientofThermalExpansionIsotropic, *, material_name: str
    ) -> None:
        """Translate isotropic thermal expansion, secant or instantaneous."""

        def translate(model):
            grid = temperatures(model)
            secant = any(
                qualifier.name == "Definition" and qualifier.value == "Secant"
                for qualifier in model.model_qualifiers
            )
            return ModelData(grid, self._mapped_fields(model, grid), secant=secant)

        self._store(material_name, material_model, translate)

    @visit.register(IsotropicHardening)
    def _visit_isotropic_hardening(
        self, material_model: IsotropicHardening, *, material_name: str
    ) -> None:
        """Translate multilinear isotropic hardening into stress-strain curves."""
        self._store(
            material_name,
            material_model,
            lambda model: ModelData(hardening=hardening_curves(model)),
        )

    @visit.register(IsotropicHardeningVoceLaw)
    def _visit_voce_hardening(
        self, material_model: IsotropicHardeningVoceLaw, *, material_name: str
    ) -> None:
        """
        Translate the Voce law into the ``SIGY``, ``QR1`` and ``CR1`` terms of LS-DYNA.

        A law with a linear term or a saturation parameter varying with the temperature
        cannot be represented, its error is raised if a keyword uses it.
        """

        def translate(model):
            linear = values_of(model.linear_coefficient)
            if linear is not None and np.any(linear != 0.0):
                raise ValueError(
                    "LS-DYNA has no linear term in its Voce law, "
                    "the linear coefficient must be zero."
                )
            grid = temperatures(model)
            fields = self._mapped_fields(model, grid)
            saturation = fields.get("cr1")
            if saturation is not None and not np.all(saturation.values == saturation.values[0]):
                raise ValueError(
                    "LS-DYNA cannot vary the Voce saturation parameter with the temperature."
                )
            return ModelData(grid, fields)

        self._store(material_name, material_model, translate)

    def _to_material_models(self) -> list[_DynaKeywordBase]:
        """
        Select and fill the keywords of each material from the data of its models.

        Returns
        -------
        list[_DynaKeywordBase]
            LS-DYNA keyword cards of the materials, with their curves and tables.
        """
        keywords = []
        for material_name, models in self._models_per_material.items():
            mid = self.get_material_id(material_name)
            consumed: set[type] = set()
            for rules in (STRUCTURAL_RULES, THERMAL_RULES):
                builder = next((build for matches, build in rules if matches(models)), None)
                if builder is None:
                    continue
                card, card_models = builder(mid, models, self._curves)
                keywords.append(card)
                consumed |= card_models
            ignored = set(models) - consumed
            if ignored:
                warnings.warn(
                    f"LS-DYNA writer ignores {sorted(cls.__name__ for cls in ignored)} of "
                    f"material '{material_name}'.",
                    stacklevel=3,
                )
            keywords.extend(self._curves.drain())
        return keywords

    def write(self, deck: _DynaDeck | None = None) -> list[_DynaKeywordBase] | None:
        """
        Write models to deck.

        Parameters
        ----------
        deck : Deck | None
            Deck to write to. If None, return the material keywords.

        Returns
        -------
        list[KeywordBase] | None
            List of material keywords if deck is None, else None.
        """
        mat_kwds = self._to_material_models()
        if deck is not None:
            deck.extend(mat_kwds)
        else:
            return mat_kwds
