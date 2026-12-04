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

# # Import a material with a direct MMS export
#
# This example shows how to export a material directly from the Granta MI Material Model Service
# (MMS) when you already know the database key and record **history** GUID. No Material Picker
# UI is involved.
#
# Prerequisites:
#
# * Install PyMaterials Manager with the ``grantami`` extra:
#   ``pip install ansys-materials-manager[grantami]``
# * Network access to the chosen Granta MI cloud instance
# * A valid MI database key and record history GUID for the material to export

# ## Configure export parameters
#
# These values target a material in the ``MI_Starter_Data`` database on the hosted Granta MI
# test instance. Replace them when exporting from a different database or record revision.

# + tags=[]
DATABASE_KEY = "MI_Starter_Data"
RECORD_HISTORY_GUID = "ed9554a2-d63e-499f-b44e-ac0ee792b988"
PACKAGE_NAME = "Workbench"
UNIT_SYSTEM = "SI (Consistent)"
# -

# ## Configure the deployment
#
# As with the Material Picker flow, connection settings are applied on a
# :class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials` builder before calling
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_mms`.

# + tags=[]
from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials
from ansys.materials.manager.material_manager import MaterialManager

connection = ConnectedMaterials.test()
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
material = manager.materials[material_names[0]]
print(f"Material: {material.name}")
print(f"Models: {[type(model).__name__ for model in material.models]}")
# -

# ## Export to MatML (optional)

# + tags=[]
output_path = "grantami_mms_export.matml.xml"
manager.write_to_matml(output_path)
print(f"Wrote MatML to {output_path}")
# -
