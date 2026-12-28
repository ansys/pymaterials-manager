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

"""Shared helpers for the REST reader test suite."""

import json

from ansys.grantami.integrationcore_openapi.integration.models import SequencedData
from ansys.grantami.integrationcore_openapi.material_models.models import ModelExportResponse

from ansys.materials.manager.integrations.granta_mi.granta_material_reader import (
    export_response_from_dict,
)


def minimal_json(name: str = "Steel", material_id: str = "mat-1", models=None) -> dict:
    """Return a minimal JSON structure matching the Granta MI REST schema."""
    return {
        "materials": [
            {
                "materialName": name,
                "materialId": material_id,
                "models": models or [],
            }
        ]
    }


def minimal_export(
    name: str = "Steel", material_id: str = "mat-1", models=None
) -> ModelExportResponse:
    """Return a minimal typed export response for reader tests."""
    return export_response_from_dict(
        minimal_json(name=name, material_id=material_id, models=models)
    )


def sequenced_export(name: str = "Steel", material_id: str = "mat-1", models=None) -> SequencedData:
    """Wrap a minimal export payload in a session SequencedData envelope."""
    inner = minimal_json(name=name, material_id=material_id, models=models)
    return SequencedData(id=1, value=json.dumps(inner))


def density_model_section(density_value: float) -> dict:
    """Return a model section dict for Density matching the Granta MI REST schema."""
    return {
        "modelName": "Density",
        "modelId": "density",
        "properties": [
            {
                "name": "Density",
                "symbol": "rho",
                "unit": "kg/m^3",
                "numericValue": density_value,
            }
        ],
    }


_TEMPS_3 = [20.0, 100.0, 200.0]


def _col(name, unit, values, is_free):
    col = {"name": name, "isFreeParameter": is_free, "numericValues": values}
    if unit:
        col["unit"] = unit
    return col


def _temp_col(temps):
    return _col("Temperature", "\u00b0C", temps, True)


def _tabular_section(model_id, prop_name, dep_unit, dep_values, temps=None):
    """Build a single-property tabular model section."""
    if temps is None:
        temps = _TEMPS_3
    return {
        "modelId": model_id,
        "constraints": [],
        "properties": [
            {
                "name": prop_name,
                "columns": [
                    _col(prop_name, dep_unit, dep_values, False),
                    _temp_col(temps),
                ],
            }
        ],
    }


def multilinear_hardening_section(strains, stresses):
    """Return a model section dict for Multilinear hardening matching the Granta MI REST schema."""
    return {
        "modelId": "multilinear.hardening",
        "constraints": [],
        "properties": [
            {
                "name": "True stress with strain",
                "columns": [
                    _col("Stress", "Pa", stresses, False),
                    _col("Strain", "strain", strains, True),
                ],
            }
        ],
    }


def tabular_density_section(temps, densities):
    return _tabular_section("density.with.temp", "Density", "kg/m^3", densities, temps)
