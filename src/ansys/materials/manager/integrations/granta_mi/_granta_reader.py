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

"""
Helper functions for mapping Granta MI material model JSON data to material model attributes.

The Granta MI models API provides a models object which contains a list of property objects.
Each models object can contain one or more of the following properties::

    {
        "name": "<property name>",
        "symbol": "<symbol>",          # optional
        "unit": "<unit string>",       # optional
        "numericValue": <float>,       # for numeric properties
        "stringValue": "<str>",        # for string properties
        "boolValue": <bool>            # for boolean properties
    }

:func:`get_property_with_unit` understands this structure on
:class:`~ansys.grantami.integrationcore_openapi.material_models.models.ModelProperty`
objects.
"""

import logging
from typing import Any, Final

from ansys.grantami.integrationcore_openapi.material_models.models import (
    MaterialModel as GrantaMaterialModel,
)
from ansys.grantami.integrationcore_openapi.material_models.models import (
    ModelColumn,
)
from ansys.openapi.common import Unset, Unset_Type
from ansys.units import Quantity

from ansys.materials.manager.integrations._common import ModelInfo
from ansys.materials.manager.integrations.granta_mi._grantami_deserializer import (
    deserialize_granta_model,
)
from ansys.materials.manager.models._common.independent_parameter import IndependentParameter
from ansys.materials.manager.models._common.tabular_quantity import TabularQuantity

_logger = logging.getLogger(__name__)

_GRANTA_MI_UNIT_MAP: Final[dict[str, str]] = {
    "kg/m^3": "kg m^-3",
    "Mg/m^3": "Mg m^-3",
    "lb/in^3": "lb in^-3",
    "Pa": "Pa",
    "MPa": "MPa",
    "GPa": "GPa",
    "psi": "psi",
    "W/m.\N{DEGREE SIGN}C": "W m^-1 K^-1",
    "J/kg.\N{DEGREE SIGN}C": "J kg^-1 K^-1",
    "BTU/lb.\N{DEGREE SIGN}F": "BTU lb^-1 R^-1",
    "BTU/hr.ft.\N{DEGREE SIGN}F": "BTU h^-1 ft^-1 R^-1",
    "strain/\N{DEGREE SIGN}C": "K^-1",
    "strain/\N{DEGREE SIGN}F": "R^-1",
    "\N{MICRO SIGN}strain/\N{DEGREE SIGN}C": "K^-1",
    "\N{MICRO SIGN}strain/\N{DEGREE SIGN}F": "R^-1",
    "strain": "",
    "% strain": "",
    "\N{DEGREE SIGN}C": "C",
    "\N{DEGREE SIGN}F": "F",
    "K": "K",
    "ohm.m": "ohm m",
    "ohm.ft": "ohm ft",
    "\N{MICRO SIGN}ohm.cm": "uohm cm",
}
"""
Maps Granta MI unit strings to their ``ansys.units`` equivalents.

Entries cover all confirmed model properties returned by Granta MI.
"""


def _is_set(value: Any) -> bool:
    return value is not Unset and not isinstance(value, Unset_Type)


def get_property_with_unit(
    model_data: GrantaMaterialModel | dict, property_name: str
) -> tuple[Any, str | None]:
    """
    Extract a property value and its Granta MI unit string.

    Parameters
    ----------
    model_data : GrantaMaterialModel
        A model section from the export response.
    property_name : str
        The property name to search for.

    Returns
    -------
    tuple[Any, str | None]
        ``(value, unit_string)`` where *unit_string* is the raw Granta MI unit
        (e.g. ``"kg/m^3"``) or ``None`` if the property has no unit or is not
        a numeric property.
    """
    model_data = deserialize_granta_model(model_data)
    properties = model_data.properties
    if not _is_set(properties):
        return None, None
    for prop in properties:
        if prop.name == property_name:
            if _is_set(prop.numeric_value) and prop.numeric_value is not None:
                unit = prop.unit if _is_set(prop.unit) else None
                return prop.numeric_value, unit
            if _is_set(prop.string_value) and prop.string_value is not None:
                return prop.string_value, None
            if _is_set(prop.bool_value) and prop.bool_value is not None:
                return prop.bool_value, None
    return None, None


def _make_quantity(value: float, granta_unit: str | None) -> Quantity:
    """
    Wrap a scalar float in a :class:`~ansys.units.Quantity`.

    The Granta MI unit string is translated via :data:`_GRANTA_MI_UNIT_MAP`
    before constructing the :class:`~ansys.units.Quantity`.

    Parameters
    ----------
    value : float
        The numeric value to wrap.
    granta_unit : str | None
        The Granta MI unit string (e.g. ``"kg/m^3"``), or ``None`` for
        dimensionless quantities.

    Returns
    -------
    Quantity
        A ``Quantity`` wrapping *value*.

    Raises
    ------
    KeyError
        If *granta_unit* is not ``None`` and has no entry in :data:`_GRANTA_MI_UNIT_MAP`.
    """
    return _make_quantity_array([value], granta_unit)


def _make_quantity_array(values: list[float], granta_unit: str | None) -> Quantity:
    """
    Wrap a list of floats in a :class:`~ansys.units.Quantity`.

    The Granta MI unit string is translated via :data:`_GRANTA_MI_UNIT_MAP`
    before constructing the :class:`~ansys.units.Quantity`.

    Parameters
    ----------
    values : list[float]
        The numeric values to wrap.
    granta_unit : str | None
        The Granta MI unit string (e.g. ``"kg/m^3"``), or ``None`` for
        dimensionless quantities.

    Returns
    -------
    Quantity
        A ``Quantity`` wrapping *values*.

    Raises
    ------
    KeyError
        If *granta_unit* is not ``None`` and has no entry in :data:`_GRANTA_MI_UNIT_MAP`.
    """
    if granta_unit is None:
        mapped_unit = ""
    else:
        try:
            mapped_unit = _GRANTA_MI_UNIT_MAP[granta_unit]
        except KeyError as e:
            raise KeyError(f"No mapping available for Granta MI unit symbol {granta_unit}.") from e
    if granta_unit == "% strain":
        values = [value * 0.01 for value in values]
    elif granta_unit in (
        "\N{MICRO SIGN}strain/\N{DEGREE SIGN}C",
        "\N{MICRO SIGN}strain/\N{DEGREE SIGN}F",
    ):
        values = [value * 1e-6 for value in values]
    return Quantity(value=values, units=mapped_unit)


def get_dimensionality(model_data: GrantaMaterialModel | dict) -> int:
    """
    Count the number of free (independent) parameter columns in a model section.

    A scalar model section (``numericValue`` only, no ``columns``) has dimensionality 0.
    A temperature-dependent section with one ``isFreeParameter`` column has dimensionality 1.

    Parameters
    ----------
    model_data : GrantaMaterialModel
        A model section from the export response.

    Returns
    -------
    int
        Total count of free-parameter columns across all properties.
    """
    model_data = deserialize_granta_model(model_data)
    count = 0
    properties = model_data.properties
    if not _is_set(properties):
        return count
    for prop in properties:
        columns = prop.columns
        if not _is_set(columns) or columns is None:
            continue
        for column in columns:
            if _is_set(column.is_free_parameter) and column.is_free_parameter:
                count += 1
    return count


def _column_unit(column: ModelColumn) -> str | None:
    if _is_set(column.unit):
        return column.unit
    return None


def get_tabular_property(
    model_data: GrantaMaterialModel | dict, property_name: str
) -> TabularQuantity | None:
    """
    Extract a tabular property from a model data object.

    Returns a :class:`~ansys.materials.manager.models._common.tabular_quantity.TabularQuantity`
    containing dependent values and independent parameters, or ``None`` if the property is not
    found or has no column data.

    Parameters
    ----------
    model_data : GrantaMaterialModel
        A model section from the export response.
    property_name : str
        The property name to extract.

    Returns
    -------
    TabularQuantity | None
        A tabular quantity for the requested property, or ``None`` if the property is absent.

    Raises
    ------
    KeyError
        If any column's unit string is not in :data:`_GRANTA_MI_UNIT_MAP`.
    """
    model_data = deserialize_granta_model(model_data)
    properties = model_data.properties
    if properties is Unset or isinstance(properties, Unset_Type):
        return None
    ordered_properties = sorted(properties, key=lambda prop: prop.name != property_name)
    for prop in ordered_properties:
        columns = prop.columns
        if _is_set(columns) and columns:
            dependent_columns = [
                column
                for column in columns
                if not (_is_set(column.is_free_parameter) and column.is_free_parameter)
            ]
            matching_columns = [
                column for column in dependent_columns if column.name == property_name
            ]
            if matching_columns:
                dependent_column = matching_columns[0]
            elif prop.name == property_name and len(dependent_columns) == 1:
                dependent_column = dependent_columns[0]
            else:
                continue

            numeric_values = (
                dependent_column.numeric_values if _is_set(dependent_column.numeric_values) else []
            )
            if not numeric_values:
                _logger.warning("Skipping tabular property '%s' with no values.", property_name)
                return None
            dependent_quantity = _make_quantity_array(
                list(numeric_values), _column_unit(dependent_column)
            )
            independent_parameters = []
            for column in columns:
                if _is_set(column.is_free_parameter) and column.is_free_parameter:
                    numeric_values = column.numeric_values if _is_set(column.numeric_values) else []
                    if not numeric_values:
                        _logger.warning(
                            "Skipping tabular property '%s': independent parameter '%s' "
                            "has no values.",
                            property_name,
                            column.name,
                        )
                        return None
                    quantity = _make_quantity_array(list(numeric_values), _column_unit(column))
                    column_name = column.name if _is_set(column.name) else ""
                    independent_parameters.append(
                        IndependentParameter(name=column_name, values=quantity)
                    )
            return TabularQuantity(
                values=dependent_quantity,
                independent_parameters=independent_parameters,
            )
    return None


def map_json_to_model_attributes(
    model_data: GrantaMaterialModel | dict, model_info: ModelInfo
) -> dict[str, Any]:
    """
    Map a Granta MI model object to model attribute names using a :class:`ModelInfo`.

    If *model_info* supplies a ``method_read`` callable it is called with *model_data* and
    must return ``(attribute_names, values)`` as parallel sequences.  Otherwise, the
    ``labels`` / ``attributes`` lists on *model_info* are used for a property-name lookup
    against the model's properties.

    Parameters
    ----------
    model_data : GrantaMaterialModel
        The model section from the export response.
    model_info : ModelInfo
        The mapping configuration from ``MATERIAL_MODEL_MAP``.

    Returns
    -------
    dict[str, Any]
        Mapping of attribute names to their values extracted from *model_data*.
    """
    model_data = deserialize_granta_model(model_data)
    if model_info.method_read is not None:
        try:
            attribute_names, values = model_info.method_read(model_data)
        except KeyError as exc:
            _logger.warning("Skipping tabular property due to unknown Granta MI unit: %s.", exc)
            return {}
        return dict(zip(attribute_names, values, strict=False))

    if not model_info.labels or not model_info.attributes:
        return {}

    result: dict[str, Any] = {}
    for label, attribute in zip(model_info.labels, model_info.attributes, strict=False):
        value, unit = get_property_with_unit(model_data, label)
        if value is not None:
            if isinstance(value, (int, float)):
                try:
                    value = _make_quantity(value, unit)
                except KeyError:
                    _logger.warning(
                        "No unit mapping for Granta MI unit %r on property '%s'. "
                        "Skipping this property.",
                        unit,
                        label,
                    )
                    continue
            result[attribute] = value
    return result
