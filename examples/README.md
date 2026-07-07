# Examples

Runnable tutorials for PyMaterials Manager live in subdirectories below. Scripts use the
[jupytext](https://jupytext.readthedocs.io/) ``py:light`` format so they can be opened directly
as Jupyter notebooks.

## Granta MI Connected Materials

See [grantami/README.txt](grantami/README.txt) for setup instructions.

| Script | Description |
| --- | --- |
| [grantami/00_material_picker.py](grantami/00_material_picker.py) | Connect to Granta MI and import a material via the Material Picker |
| [grantami/01_mms_export.py](grantami/01_mms_export.py) | Export a material by database key and record history GUID |
| [grantami/02_on_premises.py](grantami/02_on_premises.py) | On-premises deployment with explicit OIDC configuration |

Install dependencies:

```bash
pip install ansys-materials-manager[grantami]
```

From a repository clone:

```bash
uv sync --extra grantami
jupyter lab examples/grantami/
```
