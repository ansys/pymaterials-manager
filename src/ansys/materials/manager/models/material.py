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

"""Material definition holding a collection of material models."""

from collections import Counter
import uuid

from ansys.units import PreferredUnits, UnitSystem

from ._common import MaterialModel
from ._common.visitor_protocol import MaterialModelWriterVisitorProtocol


class Material:
    """
    Provides a wrapper class for managing a material.

    This class associates a material ID with one or more material models.
    """

    name: str
    models: list[MaterialModel]
    _mat_id: int | str | None
    _guid: str

    def __init__(
        self,
        name: str,
        material_id: int | str | None = None,
        models: list[MaterialModel] | None = None,
        guid: str | None = None,
    ) -> None:
        """
        Create an instance of a material.

        Optionally specify a material ID, or other properties.

        Parameters
        ----------
        name : str
            Name of the material.
        material_id : int | str | None
            ID to associate with this material.
        models : list[MaterialModel]
            list of material models.
        guid : str | None
            Unique identifier for the material.
        """
        self.name = name
        self._mat_id = material_id
        if guid is not None:
            self._guid = guid
        else:
            self._guid = str(uuid.uuid4())  # Generate a new UUID if not provided
        self._models = []
        self._models.extend(models or [])
        self._check_unique_models()

    @property
    def guid(self) -> str:
        """UUID (transfer ID), which is unique."""
        return self._guid

    @guid.setter
    def guid(self, value: str) -> None:
        self._guid = value

    @property
    def mat_id(self) -> int | str | None:
        """The material id."""
        return self._mat_id

    @mat_id.setter
    def mat_id(self, value: int | str | None) -> None:
        self._mat_id = value

    @property
    def models(self) -> list[MaterialModel]:
        """Currently assigned material models."""
        # returns a copy to block mutation operations
        return self._models.copy()

    @models.setter
    def models(self, value: list[MaterialModel]) -> None:
        """Set the material models.

        Raises
        ------
        TypeError
            If ``value`` is not a list.
        """
        if not isinstance(value, list):
            raise TypeError("models must be a list of MaterialModel instances.")
        self._models = value
        self._check_unique_models()

    def _check_unique_models(self) -> None:
        material_names = Counter([model.name for model in self.models])
        repeated_models = [item for item, count in material_names.items() if count > 1]
        if len(repeated_models) > 0:
            raise ValueError(f"The following material models are repeated: {repeated_models}")
        return

    def append_models(self, value: list[MaterialModel] | MaterialModel) -> None:
        """Append one or more material models to the current material models."""
        if isinstance(value, MaterialModel):
            value = [value]
        self._models.extend(value)
        self._check_unique_models()

    def get_model_by_name(self, model_name: str) -> MaterialModel | None:
        """Get the material model with a given model name.

        Parameters
        ----------
        model_name : str
            Name of the material model, compared case-insensitively.

        Returns
        -------
        MaterialModel | None
            The matching material model, or ``None`` if not found.
        """
        model = None
        for mat_model in self._models:
            if model_name.lower() == mat_model.name.lower():
                model = mat_model
        return model

    def remove_model_by_name(self, model_name: str) -> None:
        """Remove a material model from the current material models by name."""
        model = self.get_model_by_name(model_name)
        if model is not None:
            self._models.remove(model)

    def convert_to_unit_system(
        self, unit_system: UnitSystem, preferred_units: PreferredUnits | None = None
    ) -> None:
        """Convert the material and its models to the specified unit system."""
        for model in self._models:
            model.convert_to_unit_system(unit_system, preferred_units)

    def accept(self, visitor: MaterialModelWriterVisitorProtocol) -> None:
        """Visit every model on this material with a writer visitor.

        Iterates :attr:`models` and calls :meth:`MaterialModel.accept` for each,
        passing ``material_name=self.name``. This is the typical entry point
        when a writer traverses a :class:`Material`.

        Parameters
        ----------
        visitor : MaterialModelWriterVisitorProtocol
            Writer instance (e.g. ``MatmlWriter``, ``MapdlWriter``).
        """
        visitor.visit_material(self)
