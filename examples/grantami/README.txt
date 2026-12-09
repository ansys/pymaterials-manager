.. _ref_grantami_examples:

Granta MI examples
==================

These examples show how to import materials from `Granta MI Connected Materials`_ into
PyMaterials Manager.

Install the optional ``grantami`` extra before running them:

.. code::

   pip install ansys-materials-manager[grantami]

Each script uses the jupytext ``py:light`` format so it can be opened as a Jupyter notebook.
From the repository root:

.. code::

   uv sync --extra grantami
   jupyter lab examples/grantami/

Scripts:

* ``00_cloud_material_picker.py`` — hosted cloud Material Picker import
* ``01_on_premises_mms_export.py`` — on-premises MMS export by record history GUID
* ``02_on_premises_material_picker.py`` — on-premises Material Picker with explicit OIDC placeholders

.. _Granta MI Connected Materials: https://www.ansys.com/products/materials/grantami
