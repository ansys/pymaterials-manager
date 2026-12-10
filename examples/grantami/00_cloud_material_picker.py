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

# # Import a material with the cloud Material Picker
#
# This example shows how to connect to a hosted Granta MI deployment, open the Material Picker
# in your browser, and load the selected material into a
# :class:`~ansys.materials.manager.material_manager.MaterialManager` instance.
#
# Prerequisites:
#
# * Install PyMaterials Manager with the ``grantami`` extra:
#   ``pip install ansys-materials-manager[grantami]``
# * Network access to the chosen Granta MI cloud instance
# * Permission to sign in with your Ansys ID when the browser opens

# ## Configure the deployment
#
# Use :class:`~ansys.materials.manager.integrations.granta_mi.ConnectedMaterials` to select a hosted
# deployment and optional HTTP session settings. The production instance is used here; switch to
# ``ConnectedMaterials.preview()`` to use the preview instance.
#
# The ``package_name`` filters exported models to those compatible with a target Ansys product
# (for example ``"Workbench"`` or ``"Mechanical"``).

# + tags=[]
from ansys.materials.manager import MaterialManager
from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials

connection = ConnectedMaterials.production()
package_name = "Workbench"
# -

# ## Import materials from the picker
#
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_material_picker`
# authenticates with OIDC, creates a Material Picker session, opens your default browser,
# and waits until you select a material. The returned manager contains one or more
# :class:`~ansys.materials.manager.models.material.Material` objects.

# + tags=[]
manager = MaterialManager.from_granta_material_picker(
    connection=connection,
    package_name=package_name,
)
# -

# ## Inspect the imported library
#
# Material names are the keys of the manager's internal library. Each
# :class:`~ansys.materials.manager.models.material.Material` holds the material models returned
# by Granta MI.

# + tags=[]
material_names = list(manager.materials)
print(f"Imported {len(material_names)} material(s): {material_names}")
# -

# + tags=[]
if material_names:
    first_material = manager.materials[material_names[0]]
    print(f"Material: {first_material.name}")
    print(f"Models: {[type(model).__name__ for model in first_material.models]}")
# -

# ## Export to MatML (optional)
#
# After importing, materials can be written to other formats supported by PyMaterials Manager.

# + tags=[]
if material_names:
    output_path = "grantami_picker_export.matml.xml"
    manager.write_to_matml(output_path)
    print(f"Wrote MatML to {output_path}")
# -
