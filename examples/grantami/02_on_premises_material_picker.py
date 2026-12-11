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

# # Import a material with the on-premises Material Picker
#
# This example uses the OpenID Connect (OIDC) authorization code flow with PKCE to sign in
# to an on-premises Granta MI deployment and select a material.
#
# Prerequisites:
#
# * Install PyMaterials Manager with the ``grantami`` extra:
#   ``pip install ansys-materials-manager[grantami]``
# * Network access to your Granta MI instance and identity provider

# ## Configure the on-premises deployment
#
# :class:`~ansys.materials.manager.integrations.granta_mi.OnPremisesConnection` subclasses
# :class:`~ansys.openapi.common.ApiClientFactory`, so you can use the standard on-premises
# authentication methods:
#
# * :meth:`~ansys.openapi.common.ApiClientFactory.with_autologon` for Windows integrated auth
# * :meth:`~ansys.openapi.common.ApiClientFactory.with_credentials` for username and password
# * :meth:`~ansys.openapi.common.ApiClientFactory.with_oidc` for OpenID Connect
#
# With OIDC, the connection discovers authentication settings from Granta MI.
#
# If your deployment uses non-default Integration Service routes, uncomment and set the optional
# path overrides on the picker builder.

# + tags=[]
from ansys.materials.manager import MaterialManager
from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials

GRANTA_MI_BASE_URL = "https://grantami.example.com"

connection = ConnectedMaterials.on_premises(GRANTA_MI_BASE_URL).with_oidc().authorize()

# Windows integrated authentication alternative:
# connection = ConnectedMaterials.on_premises(GRANTA_MI_BASE_URL).with_autologon()
# -

# ## Configure the target package

# + tags=[]
PACKAGE_NAME = "Workbench"
# -

# ## Select materials with MaterialManager
#
# When the default API routes relative to ``GRANTA_MI_BASE_URL`` match your deployment, pass the
# connection builder directly to
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_material_picker`.

# + tags=[]
manager = MaterialManager.from_granta_material_picker(
    connection=connection,
    package_name=PACKAGE_NAME,
)
# -

# ## Inspect the imported library

# + tags=[]
material_names = list(manager.materials)
print(f"Selected {len(material_names)} material(s): {material_names}")
# -

# ## Custom API routes (optional)
#
# If your deployment uses non-default Integration Service paths, use the picker
# builder instead of
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_material_picker`.
# Uncomment and adjust the block below, then build a material library from the returned export
# payload with :class:`~ansys.materials.manager.integrations.granta_mi.GrantaMaterialReader`.

# + tags=[]
# from ansys.materials.manager.integrations.granta_mi import GrantaMaterialReader
#
# import webbrowser
#
# with connection.picker(package_name=PACKAGE_NAME).with_integration_api_path(
#     "/custom/integration"
# ).connect() as client:
#     webbrowser.open(client.selection_url)
#     export_data = client.fetch_data()
#
# materials = GrantaMaterialReader(export_data).convert_materials()
# print(list(materials))
# -
