# Examples

Runnable tutorials for PyMaterials Manager live in subdirectories below. Scripts use the
[jupytext](https://jupytext.readthedocs.io/) `py:light` format so they can be opened directly
as Jupyter notebooks.

## Granta MI Connected Materials

These examples import materials from Granta MI Connected Materials.

| Script                                                                                   | Description                                                            |
|------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| [grantami/00_cloud_material_picker.py](grantami/00_cloud_material_picker.py)             | Import a material using the cloud Material Picker                      |
| [grantami/01_on_premises_mms_export.py](grantami/01_on_premises_mms_export.py)           | Export an on-premises material by database key and record history GUID |
| [grantami/02_on_premises_material_picker.py](grantami/02_on_premises_material_picker.py) | Interactively export an on-premises material with Granta MI Explore    |

Install dependencies:

```bash
pip install ansys-materials-manager[grantami]
```

From a repository clone:

```bash
uv sync --extra grantami
jupyter lab examples/grantami/
```
