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

"""Writer that converts materials into MatML XML."""

from functools import singledispatchmethod
import xml.etree.ElementTree as ET  # nosec B405

from ansys.units import PreferredUnits, Quantity, UnitSystem

from ...models import (
    IndependentParameter,
    InterpolationOptions,
    Material,
    MaterialModel,
    ModelQualifier,
    UserParameter,
)
from .._common import _PATH_TYPE
from ..base_visitor import BaseVisitor
from ..material_model_writer_visitor import UnsupportedMaterialModelError
from . import _matml_strings as _matml_strings
from ._matml_model_map import MATERIAL_MODEL_MAP
from ._matml_parser import (
    convert_to_float_string,
    create_xml_string_value,
    unit_to_xml,
)


class MatmlWriter(BaseVisitor):
    """Write materials to MatML XML using the visitor pattern.

    On construction, each supported :class:`~.MaterialModel` on the given
    materials is visited via :meth:`~.MaterialModel.accept`. Output XML
    fragments are stored in ``_material_repr`` until :meth:`write` is called.
    """

    _metadata_property_sets: dict
    _metadata_parameters: dict
    _metadata_parameters_units: dict
    _metadata_property_sets_units: dict

    def __init__(
        self,
        materials: list[Material],
        unit_system: UnitSystem | None = None,
        preferred_units: PreferredUnits | None = None,
    ):
        """
        Initialize the class.

        Raises
        ------
        ValueError
            If ``preferred_units`` is given without ``unit_system``.
        """
        super().__init__(materials=materials, model_map=MATERIAL_MODEL_MAP)
        if preferred_units is not None and unit_system is None:
            raise ValueError("unit_system is required when preferred_units are specified.")
        self._unit_system = unit_system
        self._preferred_units = preferred_units
        self._metadata_parameters = {}
        self._metadata_property_sets = {}
        self._metadata_parameters_units = {}
        self._metadata_property_sets_units = {}
        self.visit_materials()

    @singledispatchmethod
    def visit(self, material_model: MaterialModel, *, material_name: str):
        """
        Dispatch MatML serialization by model type.

        Raises
        ------
        UnsupportedMaterialModelError
            If no visit handler exists for the model type.
        """
        raise UnsupportedMaterialModelError(
            f"{type(self).__name__} has no visit handler for {material_model.__class__.__name__}"
        )

    @visit.register(MaterialModel)
    def _visit_material_model(self, material_model: MaterialModel, *, material_name: str):
        """
        Serialize a material model to a MatML property data element.

        Returns
        -------
        ET.Element
            The MatML property data element for the model.
        """
        property_id = self._get_property_id(material_model.name)
        material_element = self._visit_model(property_id, material_model)
        self._material_repr[material_name].append(material_element)
        return material_element

    def _get_property_id(self, property_name: str) -> str:
        """
        Get property id.

        Returns
        -------
        str
            The identifier of the property set, created if new.
        """
        if property_name in self._metadata_property_sets.keys():
            property_id = self._metadata_property_sets[property_name]
        else:
            index = len(self._metadata_property_sets)
            property_id = _matml_strings.PROPERTY_ID + str(index)
            self._metadata_property_sets[property_name] = property_id
        return property_id

    def _get_parameter_id(self, parameter_name: str, unit: str | None = None) -> str:
        """
        Get parameter id.

        Returns
        -------
        str
            The identifier of the parameter, created if new.
        """
        if parameter_name in self._metadata_parameters.keys():
            parameter_id = self._metadata_parameters[parameter_name]
        else:
            index = len(self._metadata_parameters)
            parameter_id = _matml_strings.PARAMETER_ID + str(index)
            self._metadata_parameters[parameter_name] = parameter_id
            if unit:
                if unit == "":
                    unit = _matml_strings.UNITLESS_KEY
                self._metadata_parameters_units[parameter_name] = unit
        return parameter_id

    def _add_qualifier(
        self, data_element: ET.Element, qualifier_key: str, qualifier_value: str
    ) -> None:
        """Add qualifier."""
        qualifier_element = ET.SubElement(
            data_element, _matml_strings.QUALIFIER_KEY, {_matml_strings.NAME_KEY: qualifier_key}
        )
        qualifier_element.text = qualifier_value

    def _add_model_qualifiers(
        self, property_data_element: ET.Element, model_qualifiers: list[ModelQualifier] | None
    ) -> None:
        """Add model qualifiers."""
        if len(model_qualifiers) > 0:
            for model_qualifier in model_qualifiers:
                self._add_qualifier(
                    property_data_element, model_qualifier.name, model_qualifier.value
                )

    def _add_interpolation_options(
        self, property_data_element: ET.Element, interpolation_options: InterpolationOptions | None
    ) -> None:
        """Add interpolation options."""
        if interpolation_options:
            parameter_id = self._get_parameter_id(_matml_strings.OPTIONS_VARIABLE_KEY)
            parameter_element = ET.SubElement(
                property_data_element,
                _matml_strings.PARAMETER_VALUE_KEY,
                {
                    _matml_strings.PARAMETER_KEY: parameter_id,
                    _matml_strings.FORMAT_KEY: _matml_strings.STRING_KEY,
                },
            )
            data_element = ET.SubElement(parameter_element, _matml_strings.DATA_KEY)
            data_element.text = _matml_strings.INTERPOLATION_OPTIONS_KEY
            if interpolation_options.algorithm_type:
                algorithm_type = _matml_strings.INTERPOLATION_ALGORITHM_TO_MATML.get(
                    interpolation_options.algorithm_type,
                    interpolation_options.algorithm_type,
                )
                self._add_qualifier(
                    parameter_element,
                    _matml_strings.ALGORITHM_TYPE_KEY,
                    algorithm_type,
                )
            if interpolation_options.cached:
                self._add_qualifier(
                    parameter_element, _matml_strings.CACHED_KEY, str(interpolation_options.cached)
                )
            if interpolation_options.normalized:
                self._add_qualifier(
                    parameter_element,
                    _matml_strings.NORMALIZED_KEY,
                    str(interpolation_options.normalized),
                )
            if (
                interpolation_options.extrapolation_type
                and interpolation_options.extrapolation_type != "None"
            ):
                self._add_qualifier(
                    parameter_element,
                    _matml_strings.EXTRAPOLATION_TYPE_KEY,
                    interpolation_options.extrapolation_type,
                )

    def _add_independent_parameters(
        self,
        property_data_element: ET.Element,
        independent_parameters: list[IndependentParameter] | None,
    ) -> None:
        """Add independent parameters."""
        if independent_parameters:
            for independent_parameter in independent_parameters:
                param_values = independent_parameter.values
                if isinstance(param_values, Quantity) and self._unit_system is not None:
                    param_values = param_values.convert(
                        self._unit_system, preferred_units=self._preferred_units
                    )
                parameter_id = self._get_parameter_id(
                    independent_parameter.name,
                    (
                        param_values.unit
                        if isinstance(param_values, Quantity)
                        else independent_parameter.values.unit
                    ),
                )
                parameter_element = ET.SubElement(
                    property_data_element,
                    _matml_strings.PARAMETER_VALUE_KEY,
                    {
                        _matml_strings.PARAMETER_KEY: parameter_id,
                        _matml_strings.FORMAT_KEY: _matml_strings.FLOAT_KEY,
                    },
                )
                data_element = ET.SubElement(parameter_element, _matml_strings.DATA_KEY)
                values = param_values
                if isinstance(values, Quantity):
                    values = values.value
                values = ", ".join(f"{v}" for v in values)
                data_element.text = values
                qualifier_value = ",".join(
                    [_matml_strings.INDEPENDENT_KEY] * len(values.split(","))
                )
                self._add_qualifier(
                    parameter_element, _matml_strings.VARIABLE_TYPE_KEY, qualifier_value
                )
                if independent_parameter.default_value is not None:
                    qualifier_value = convert_to_float_string(independent_parameter.default_value)
                    self._add_qualifier(
                        parameter_element, _matml_strings.DEFAULT_DATA_KEY, qualifier_value
                    )
                if independent_parameter.upper_limit is not None:
                    qualifier_value = convert_to_float_string(independent_parameter.upper_limit)
                    self._add_qualifier(
                        parameter_element, _matml_strings.UPPER_LIMIT_KEY, qualifier_value
                    )
                if independent_parameter.lower_limit is not None:
                    qualifier_value = convert_to_float_string(independent_parameter.lower_limit)
                    self._add_qualifier(
                        parameter_element, _matml_strings.LOWER_LIMIT_KEY, qualifier_value
                    )

    def _add_dependent_parameters(
        self, property_data_element: ET.Element, dependent_parameters: dict[str, Quantity]
    ) -> None:
        """Add dependent parameters."""
        for key in dependent_parameters.keys():
            if dependent_parameters[key]:
                param_value = dependent_parameters[key]
                if isinstance(param_value, Quantity) and self._unit_system is not None:
                    param_value = param_value.convert(
                        self._unit_system, preferred_units=self._preferred_units
                    )
                unit = _matml_strings.UNITLESS_KEY
                if not isinstance(param_value, (str | float | int)):
                    if hasattr(param_value, "unit"):
                        unit = param_value.unit
                    else:
                        unit = _matml_strings.UNITLESS_KEY
                parameter_id = self._get_parameter_id(key, unit)
                parameter_element = ET.SubElement(
                    property_data_element,
                    _matml_strings.PARAMETER_VALUE_KEY,
                    {
                        _matml_strings.PARAMETER_KEY: parameter_id,
                        _matml_strings.FORMAT_KEY: _matml_strings.FLOAT_KEY,
                    },
                )
                data_element = ET.SubElement(parameter_element, _matml_strings.DATA_KEY)
                if isinstance(param_value, Quantity):
                    if hasattr(param_value, "value"):
                        values = create_xml_string_value(param_value.value)
                else:
                    if isinstance(param_value, str):
                        values = param_value
                    else:
                        values = create_xml_string_value(param_value)
                data_element.text = values
                qualifier_value = ",".join([_matml_strings.DEPENDENT_KEY] * len(values.split(",")))
                self._add_qualifier(
                    parameter_element, _matml_strings.VARIABLE_TYPE_KEY, qualifier_value
                )

    def _add_usermat_parameters(
        self, property_data_element: ET.Element, user_parameters: list[UserParameter]
    ) -> None:
        """Add usermat parameters."""
        if user_parameters:
            for user_parameter in user_parameters:
                param_values = user_parameter.values
                if isinstance(param_values, Quantity) and self._unit_system is not None:
                    param_values = param_values.convert(
                        self._unit_system, preferred_units=self._preferred_units
                    )
                parameter_id = self._get_parameter_id(user_parameter.name, param_values.unit)
                parameter_element = ET.SubElement(
                    property_data_element,
                    _matml_strings.PARAMETER_VALUE_KEY,
                    {
                        _matml_strings.PARAMETER_KEY: parameter_id,
                        _matml_strings.FORMAT_KEY: _matml_strings.FLOAT_KEY,
                    },
                )
                data_element = ET.SubElement(parameter_element, _matml_strings.DATA_KEY)
                values = create_xml_string_value(param_values.value)
                data_element.text = values
                qualifier_value = ",".join([_matml_strings.DEPENDENT_KEY] * len(values.split(",")))
                self._add_qualifier(
                    parameter_element, _matml_strings.VARIABLE_TYPE_KEY, qualifier_value
                )
                self._add_qualifier(
                    parameter_element,
                    _matml_strings.USER_MAT_CONSTANT_KEY,
                    str(user_parameter.user_mat_constant),
                )

    def _visit_model(self, property_id: str, material_model: MaterialModel) -> ET.Element:
        """
        Visit material model.

        Returns
        -------
        ET.Element
            The MatML property data element for the model.
        """
        property_data_element = ET.Element(
            _matml_strings.PROPERTY_DATA_KEY, {_matml_strings.PROPERTY_KEY: property_id}
        )
        data_element = ET.SubElement(
            property_data_element,
            _matml_strings.DATA_KEY,
            {_matml_strings.FORMAT_KEY: _matml_strings.STRING_KEY},
        )
        data_element.text = _matml_strings.DASH_KEY
        self._add_model_qualifiers(property_data_element, material_model.model_qualifiers)
        self._add_interpolation_options(property_data_element, material_model.interpolation_options)
        aligned_model = material_model.flatten_parameter_grids()
        dependent_parameters = self._populate_dependent_parameters(aligned_model)
        self._add_dependent_parameters(property_data_element, dependent_parameters)
        self._add_usermat_parameters(
            property_data_element, getattr(material_model, "user_parameters", None)
        )
        self._add_independent_parameters(
            property_data_element, aligned_model.independent_parameters
        )

        return property_data_element

    def _add_metadata(self, metadata_element: ET.Element) -> None:
        """Add the metadata to the XML tree."""
        for key, value in self._metadata_property_sets.items():
            prop_element = ET.SubElement(
                metadata_element,
                _matml_strings.PROPERTY_DETAILS_KEY,
                {_matml_strings.ID_KEY: value},
            )
            ET.SubElement(prop_element, _matml_strings.UNITLESS_KEY)
            name_element = ET.SubElement(prop_element, _matml_strings.NAME_KEY.capitalize())
            name_element.text = key
        for key, value in self._metadata_parameters.items():
            prop_element = ET.SubElement(
                metadata_element,
                _matml_strings.PARAMETER_DETAILS_KEY,
                {_matml_strings.ID_KEY: value},
            )
            units = self._metadata_parameters_units.get(key, None)
            if units:
                prop_element.append(unit_to_xml(units))
            else:
                ET.SubElement(prop_element, _matml_strings.UNITLESS_KEY)
            name_element = ET.SubElement(prop_element, _matml_strings.NAME_KEY.capitalize())
            name_element.text = key

    def _add_transfer_ids(self, root: ET.Element) -> None:
        """Add the WB transfer IDs to the XML tree."""
        wb_transfer_element = ET.SubElement(root, _matml_strings.WBTRANSFER_KEY)
        materials_element = ET.SubElement(wb_transfer_element, _matml_strings.MATERIALS_ELEMENT_KEY)
        any_uuid = False
        for mat in self._materials:
            if mat.guid is not None:
                mat_element = ET.SubElement(
                    materials_element, _matml_strings.MATERIAL_KEY.capitalize()
                )
                name_element = ET.SubElement(mat_element, _matml_strings.NAME_KEY.capitalize())
                name_element.text = mat.name
                transfer_element = ET.SubElement(mat_element, _matml_strings.DATA_TRANSFER_ID_KEY)
                transfer_element.text = mat.guid
                any_uuid = True
        if not any_uuid:
            root.remove(wb_transfer_element)

    def _to_etree(self) -> ET.ElementTree:
        """
        To element tree.

        Returns
        -------
        ET.ElementTree
            The MatML document tree for all materials.
        """
        root = ET.Element(_matml_strings.ROOT_ELEMENT)
        tree = ET.ElementTree(root)
        root.attrib["version"] = _matml_strings.VERSION
        root.attrib["versiondate"] = _matml_strings.VERSION_DATE
        notes_element = ET.SubElement(root, _matml_strings.NOTES_KEY)
        notes_element.text = _matml_strings.NOTES_TEXT
        materials_element = ET.SubElement(root, _matml_strings.MATERIALS_ELEMENT_KEY)
        matml_doc_element = ET.SubElement(materials_element, _matml_strings.MATML_DOC_KEY)
        for material_name, material in self._material_repr.items():
            material_element = ET.SubElement(
                matml_doc_element, _matml_strings.MATERIAL_KEY.capitalize()
            )
            bulkdata_element = ET.SubElement(material_element, _matml_strings.BULK_DETAILS_KEY)
            name_element = ET.SubElement(bulkdata_element, _matml_strings.NAME_KEY.capitalize())
            name_element.text = material_name
            for material_model_element in material:
                if material_model_element is not None:
                    bulkdata_element.append(material_model_element)
        metadata_element = ET.SubElement(matml_doc_element, _matml_strings.METADATA_KEY)
        self._add_metadata(metadata_element)
        self._add_transfer_ids(root)
        return tree

    def _indent(self, tree: ET.ElementTree) -> None:
        """Indent."""
        if hasattr(ET, "indent"):
            ET.indent(tree)
        else:
            print(f"ElementTree does not have `indent`. Python 3.9+ required!")

    def write(
        self,
        path: _PATH_TYPE,
        indent: bool | None = False,
        xml_declaration: bool | None = False,
    ) -> None:
        """
        Write a MatML (engineering data XML format) representation of materials to file.

        Parameters
        ----------
        path:
            File path.
        indent : Optional[bool]
            Whether to add an indent to format the XML output.
            Defaults to ``false``.
        xml_declaration: Optional[bool]
            Whether to add the XML declaration to the output.
        """
        tree = self._to_etree()
        print(f"write xml to {path}")
        if indent:
            self._indent(tree)
        tree.write(path, xml_declaration=xml_declaration)
