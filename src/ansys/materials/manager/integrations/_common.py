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

from collections.abc import Callable
from dataclasses import dataclass
import os
from typing import Any

from ..models import ModelQualifier

_PATH_TYPE = str | os.PathLike


@dataclass
class ModelInfo:
    """
    Associates human-readable property labels with Python attribute names on a material model.

    ``labels`` and ``attributes`` are parallel sequences which map external properties (e.g.
    from a file or API response) to corresponding attribute names of the Python field it maps
    to.

    Either pair can be replaced by a callable (``method_read`` or ``method_write``) for
    cases where a simple 1-to-1 mapping is insufficient.

    Parameters
    ----------
    labels : list[str] | list[list[str]], optional
        External property name strings, in the same order as *attributes*.
        A nested list is accepted for models that group properties (e.g. orthotropic).
    attributes : list[str], optional
        Python attribute names on the model class, in the same order as *labels*.
    method_write : callable, optional
        ``(model_instance) -> (labels, quantities)`` - overrides *labels* / *attributes*
        for serialization.
    method_read : callable, optional
        ``(source_dict) -> (attribute_names, values)`` - overrides *labels* / *attributes*
        for deserialization.
    """

    labels: list[str] | list[list[str]] | None = None
    attributes: list[str] | None = None
    method_write: Callable[..., Any] | None = None
    method_read: Callable[..., Any] | None = None


def normalize_key(classes: tuple[type]) -> tuple[type]:
    """
    Normalize the mat card registry key.

    Returns
    -------
    tuple[type]
        The model classes sorted by class name.
    """
    return tuple(sorted(classes, key=lambda cls: cls.__name__))


def get_model_attributes(model):
    """
    Get model attributes.

    Returns
    -------
    list[str]
        Names of the public, non-callable attributes of the model.
    """
    return [
        a
        for a in dir(model)
        if not callable(getattr(model, a)) and not a.startswith("__") and not a.startswith("_")
    ]


def get_creep_flag(qualifiers: list[ModelQualifier]) -> int:
    """
    Get creep flag.

    Parameters
    ----------
    qualifiers : list[ModelQualifier]
        List of model qualifiers.

    Returns
    -------
    int
        Index for label selection.
    """
    for qualifier in qualifiers:
        if qualifier.name == "Separated Hill Potentials for Plasticity and Creep":
            if qualifier.value == "No":
                return 0
            else:
                return 1
