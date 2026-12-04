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

# # Connect to an on-premises Granta MI deployment
#
# This example shows how to configure PyMaterials Manager for a custom Granta MI base URL using the
# same :class:`~ansys.materials.manager.integrations.granta_mi.Connection` pattern as other PyGranta
# libraries. Hosted Ansys cloud presets are **not** available for on-premises URLs, so you must
# configure authentication explicitly.
#
# Prerequisites:
#
# * Install PyMaterials Manager with the ``grantami`` extra:
#   ``pip install ansys-materials-manager[grantami]``
# * Network access to your Granta MI instance (and identity provider, if using OIDC)
# * Values for the placeholders in the configuration section below

# ## Configure the on-premises deployment
#
# :class:`~ansys.materials.manager.integrations.granta_mi.Connection` subclasses
# :class:`~ansys.openapi.common.ApiClientFactory`, so you can use the standard on-premises
# authentication methods:
#
# * :meth:`~ansys.openapi.common.ApiClientFactory.with_autologon` for Windows integrated auth
# * :meth:`~ansys.openapi.common.ApiClientFactory.with_credentials` for username and password
# * :meth:`~ansys.openapi.common.ApiClientFactory.with_oidc` for OpenID Connect
#
# The OIDC example below uses explicit provider settings. Replace the placeholder strings with
# values from your Granta MI and identity provider administrators.
#
# If your deployment uses non-default Integration Service or MMS routes, uncomment and set the
# optional path overrides in the lower-level export section at the end of this example.

# + tags=[]
from ansys.openapi.common import OIDCConfiguration, SessionConfiguration

from ansys.materials.manager.integrations.granta_mi import ConnectedMaterials
from ansys.materials.manager.material_manager import MaterialManager

GRANTA_MI_BASE_URL = "https://grantami.example.com"

oidc_config = OIDCConfiguration(
    client_id="<your-public-client-id>",
    well_known_url="https://idp.example.com/.well-known/openid-configuration",
    scopes=["openid", "offline_access"],
    redirect_uri_port=32284,
)

session = SessionConfiguration(
    verify_ssl=True,
    request_timeout=120,
)

connection = (
    ConnectedMaterials.on_premises(GRANTA_MI_BASE_URL, session_configuration=session)
    .with_oidc(oidc_configuration=oidc_config)
    .authorize()
)

# Windows integrated authentication alternative:
# connection = ConnectedMaterials.on_premises(GRANTA_MI_BASE_URL).with_autologon()
# -

# ## Configure export parameters
#
# Replace these with the database key and record **history** GUID from your MI database.

# + tags=[]
DATABASE_KEY = "<your-database-key>"
RECORD_HISTORY_GUID = "<your-record-history-guid>"
PACKAGE_NAME = "Workbench"
UNIT_SYSTEM = "SI (Consistent)"
# -

# ## Export materials with MaterialManager
#
# When the default API routes relative to ``GRANTA_MI_BASE_URL`` match your deployment, pass the
# connection builder directly to
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_mms`.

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

# ## Material Picker alternative
#
# To browse and select a material in the Granta UI instead of exporting by GUID, use
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_material_picker`
# with the same ``connection`` builder:
#
# ``picker_manager = MaterialManager.from_granta_material_picker(
#     connection=connection, package_name=PACKAGE_NAME)``

# ## Custom API routes (optional)
#
# If your deployment uses non-default MMS or Integration Service paths, use the MMS
# builder instead of
# :meth:`~ansys.materials.manager.material_manager.MaterialManager.from_granta_mms`.
# Uncomment and adjust the block below, then build a material library from the returned export
# payload with :class:`~ansys.materials.manager.integrations.granta_mi.GrantaMaterialReader`.

# + tags=[]
# from ansys.materials.manager.integrations.granta_mi import GrantaMaterialReader
#
# with connection.mms().with_mms_api_path("/custom/mms").connect() as client:
#     export_data = client.export_models(
#         database_key=DATABASE_KEY,
#         record_history_guids=RECORD_HISTORY_GUID,
#         package_name=PACKAGE_NAME,
#         unit_system=UNIT_SYSTEM,
#     )
#
# materials = GrantaMaterialReader(export_data).convert_materials()
# print(list(materials))
# -
