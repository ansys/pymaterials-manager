# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:light
#     text_representation:
#       extension: .py
#       format_name: light
#       format_version: '1.5'
#       jupytext_version: 1.16.0
#   kernelspec:
#     display_name: Python 3 (ipykernel)
#     language: python
#     name: python3
# ---

# # Import a material with an on-premises MMS export
#
# This example shows how to export a material directly from the Granta MI Material Model Service
# (MMS) from an on-premises deployment when you already know the database key and record
# **history** GUID. No Material Picker UI is involved.
#
# Prerequisites:
#
# * Install PyMaterials Manager with the ``grantami`` extra:
#   ``pip install ansys-materials-manager[grantami]``
# * Network access to your on-premises Granta MI instance
# * A valid MI database key and record history GUID for the material to export

# ## Configure export parameters
#
# Replace these placeholders with a database key and record history GUID accessible in your
# on-premises deployment.

# + tags=[]
DATABASE_KEY = "MI_Training"
RECORD_HISTORY_GUID = "f8fbd788-d6e7-408e-852e-258754eabce9"
PACKAGE_NAME = "Workbench"
UNIT_SYSTEM = "SI (Consistent)"
# -

# ## Configure the deployment
#
# As with the Material Picker flow, connection settings are applied on a
# :class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials` builder before calling
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_mms`.

# + tags=[]
from ansys.materials.manager import MaterialManager
from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials

connection = ConnectedMaterials.on_premises("https://grantami.example.com").with_autologon()
# -

# ## Export and load materials
#
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_mms` calls
# ``POST /v1/models/export`` on the MMS API and converts the response into
# :class:`~ansys.materials.manager.models.material.Material` objects.

# + tags=[]
manager = MaterialManager.from_granta_mms(
    connection=connection,
    database_key=DATABASE_KEY,
    record_history_guids=RECORD_HISTORY_GUID,
    package_name=PACKAGE_NAME,
    unit_system=UNIT_SYSTEM,
)
# -

# ## Inspect the imported library

# + tags=[]
material_names = list(manager.materials)
print(f"Exported {len(material_names)} material(s): {material_names}")
# -

# + tags=[]
if material_names:
    material = manager.materials[material_names[0]]
    print(f"Material: {material.name}")
    print(f"Models: {[type(model).__name__ for model in material.models]}")
# -

# ## Export to MatML (optional)

# + tags=[]
if material_names:
    output_path = "grantami_mms_export.matml.xml"
    manager.write_to_matml(output_path)
    print(f"Wrote MatML to {output_path}")
# -
