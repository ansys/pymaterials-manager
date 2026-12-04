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

from functools import singledispatchmethod
import warnings

import numpy as np

from ...models import (
    CoefficientofThermalExpansionOrthotropic,
    Density,
    ElasticityAnisotropic,
    ElasticityIsotropic,
    ElasticityOrthotropic,
    IsotropicHardening,
    IsotropicHardeningVoceLaw,
    Material,
    MaterialModel,
)
from ...models._common import _DynaDeck, _DynaKeywordBase
from .._common import get_model_attributes
from ..base_visitor import BaseVisitor
from ..material_model_writer_visitor import UnsupportedMaterialModelError
from ._ls_dyna_builders import (
    ORTHOTROPIC_MINOR_POISSONS_RATIOS,
    CurveRegistry,
    build_elastic_viscoplastic_thermal,
    build_piecewise_linear_plasticity,
    build_temperature_dependent_orthotropic,
    build_thermal_keywords,
    constant,
    minor_poissons_ratio,
    needs_elastic_viscoplastic_thermal,
    temperatures,
)
from ._ls_dyna_model_map import MATERIAL_MODEL_MAP

_ELASTIC_CARD_MAP = None


def _get_elastic_card_map():
    """
    Return the constant elasticity cards, loading dyna-core on first use.

    Returns
    -------
    dict
        Mapping of elasticity model classes to LS-DYNA keyword card classes.
    """
    global _ELASTIC_CARD_MAP  # noqa: PLW0603
    if _ELASTIC_CARD_MAP is None:
        from ansys.dyna.core import keywords as kwd

        _ELASTIC_CARD_MAP = {
            ElasticityIsotropic: kwd.Mat001,
            ElasticityOrthotropic: kwd.Mat002,
            ElasticityAnisotropic: kwd.Mat002Anis,
        }
    return _ELASTIC_CARD_MAP


class LsDynaWriter(BaseVisitor):
    """
    Write materials to LS-DYNA keyword cards via the visitor pattern.

    The keyword used for a material depends on its models and on whether they depend on the
    temperature:

    * Isotropic elasticity, constant: ``*MAT_ELASTIC``.
    * Orthotropic elasticity, constant: ``*MAT_ORTHOTROPIC_ELASTIC``.
    * Anisotropic elasticity: ``*MAT_ORTHOTROPIC_ELASTIC`` with the anisotropic option.
    * Orthotropic elasticity that depends on the temperature or with thermal expansion:
      ``*MAT_TEMPERATURE_DEPENDENT_ORTHOTROPIC``.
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
        self._models_per_material: dict[str, dict[type, MaterialModel]] = {
            material.name: {} for material in materials
        }
        self._curves = CurveRegistry(first_id=first_curve_id)
        self.visit_materials()

    @singledispatchmethod
    def visit(self, material_model: MaterialModel, *, material_name: str) -> None:
        """
        Dispatch LS-DYNA parameter collection by model type.

        Raises
        ------
        UnsupportedMaterialModelError
            If no visit handler exists for the model type.
        """
        raise UnsupportedMaterialModelError(
            f"{type(self).__name__} has no visit handler for {material_model.__class__.__name__}"
        )

    @visit.register(MaterialModel)
    def _visit_material_model(self, material_model: MaterialModel, *, material_name: str) -> None:
        """Collect the models of a material, with their parameter grids flattened."""
        self._models_per_material[material_name][type(material_model)] = (
            material_model.flatten_parameter_grids()
        )

    def _constant_elastic_keyword(self, mid: int, models: dict):
        """
        Build the keyword of a constant elasticity model, with its density.

        Returns
        -------
        tuple
            Keyword card and the set of model classes it covers.

        Raises
        ------
        ValueError
            If the elasticity model depends on the temperature.
        """
        elasticity_cls = next(cls for cls in _get_elastic_card_map() if cls in models)
        if temperatures(models[elasticity_cls]) is not None:
            raise ValueError(
                f"LS-DYNA has no purely elastic material that depends on the temperature, "
                f"'{elasticity_cls.__name__}' needs a hardening model."
            )
        target_cls = _get_elastic_card_map()[elasticity_cls]
        cls_attributes = get_model_attributes(target_cls)
        card = target_cls(mid=mid)
        for cls in (Density, elasticity_cls):
            if cls not in models:
                continue
            info = MATERIAL_MODEL_MAP[cls]
            for label, attribute in zip(info.labels, info.attributes, strict=True):
                if label in ORTHOTROPIC_MINOR_POISSONS_RATIOS:
                    continue
                if label in cls_attributes and getattr(models[cls], attribute) is not None:
                    setattr(card, label, constant(models[cls], attribute))
        if elasticity_cls is ElasticityOrthotropic:
            for label in ORTHOTROPIC_MINOR_POISSONS_RATIOS:
                values = minor_poissons_ratio(models[elasticity_cls], label)
                if values is not None:
                    if not np.all(values == values[0]):
                        raise ValueError(
                            f"LS-DYNA cannot represent a varying '{label}' for "
                            f"'{elasticity_cls.__name__}'."
                        )
                    setattr(card, label, float(values[0]))
        return card, {Density, elasticity_cls}

    def _structural_keyword(self, mid: int, models: dict):
        """
        Return the structural keyword of a material and the model classes it covers.

        Returns
        -------
        tuple
            Keyword card, or None, and the set of model classes it covers.
        """
        isotropic = ElasticityIsotropic in models
        hardened = IsotropicHardening in models or IsotropicHardeningVoceLaw in models
        if isotropic and hardened:
            if needs_elastic_viscoplastic_thermal(models):
                return build_elastic_viscoplastic_thermal(mid, models, self._curves)
            return build_piecewise_linear_plasticity(mid, models, self._curves)
        if ElasticityOrthotropic in models and (
            temperatures(models[ElasticityOrthotropic]) is not None
            or CoefficientofThermalExpansionOrthotropic in models
        ):
            return build_temperature_dependent_orthotropic(mid, models)
        if any(cls in models for cls in _get_elastic_card_map()):
            return self._constant_elastic_keyword(mid, models)
        return None, set()

    def _to_material_models(self) -> list[_DynaKeywordBase]:
        """
        Bring to material models.

        Returns
        -------
        list[_DynaKeywordBase]
            LS-DYNA keyword cards of the materials, with their curves and tables.
        """
        keywords = []
        for material_name, models in self._models_per_material.items():
            mid = self.get_material_id(material_name)
            structural, structural_models = self._structural_keyword(mid, models)
            thermal, thermal_models = build_thermal_keywords(mid, models, self._curves)
            ignored = set(models) - structural_models - thermal_models
            if ignored:
                warnings.warn(
                    f"LS-DYNA writer ignores {sorted(cls.__name__ for cls in ignored)} of "
                    f"material '{material_name}'.",
                    stacklevel=3,
                )
            keywords.extend(kwd for kwd in (structural, thermal) if kwd is not None)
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
