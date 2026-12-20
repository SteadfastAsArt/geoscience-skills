---
name: gempy
description: >-
  Build, compute and export implicit 3D geological models in GemPy from contacts
  and orientations. Use gemgis for GIS preprocessing and loopstructural for
  structural frames.
license: MIT
metadata:
  version: "1.0.3"
  author: Geoscience Skills
  tags: '["Geological Modelling", "3D", "Implicit Surfaces", "Faults", "Structural Geology"]'
  dependencies: '["gempy==2026.0.3", "numpy", "pandas", "pyvista"]'
  complements: '["gemgis", "loopstructural", "pyvista"]'
  workflow_role: modelling
  skill_type: domain
---

# GemPy geological modelling

Use GemPy to interpolate formation boundaries from contact positions and
orientations, then sample lithology on a 3D grid. Use GemGIS to prepare GIS
data or LoopStructural when you need a fold frame.

## Check survey inputs

- Put both tables in the same projected or local coordinate system. Record
  the horizontal units, vertical datum and sign convention. Convert depths
  to elevations before combining them with elevation data.
- Use consistent surface names and finite coordinates. Review duplicate or
  conflicting contacts, missing attitudes and pole polarity. Keep track of
  observations excluded from the fit.
- [Validate the CSV inputs](scripts/validate_input.py) with
  `python scripts/validate_input.py points.csv orientations.csv`. Both files
  need `X,Y,Z,surface`. Orientations also need `dip,azimuth` in degrees or
  `Gx,Gy,Gz` unit poles. Inspect warnings even when the command succeeds.

## Model a single inclined contact

Run the Python blocks in order from this skill directory with GemPy 2026.0.3.
The synthetic contact follows `z = -227.5 - 0.125 * (x - 1000)` in local
metres, with Z positive upwards. Its pole points towards the upper unit.
The extent gives the outer faces of the grid in X, Y, Z pairs. Resolution
counts cells along each axis.

```python
# example: gempy-contact
import gempy as gp
import numpy as np
from gempy.core.data.options import InterpolationOptionsType

points = gp.data.SurfacePointsTable.from_arrays(
    x=np.array([1020., 1180., 1020.]), y=np.array([2020., 2020., 2100.]),
    z=np.array([-230., -250., -230.]), names="Sandstone_base",
)
pole = np.array([0.125, 0., 1.])
pole /= np.linalg.norm(pole)
orientations = gp.data.OrientationsTable.from_arrays(
    x=np.array([1060.]), y=np.array([2060.]), z=np.array([-235.]),
    G_x=pole[[0]], G_y=pole[[1]], G_z=pole[[2]],
    names=["Sandstone_base"], name_id_map=points.name_id_map,
)
frame = gp.data.StructuralFrame.from_data_tables(points, orientations)
model = gp.create_geomodel(
    project_name="InclinedContact", structural_frame=frame,
    extent=np.array([1000., 1200., 2000., 2120., -300., -180.]),
    resolution=np.array([8, 6, 5]),
    intpolation_options_tye=InterpolationOptionsType.DENSE_GRID,
)
gp.map_stack_to_surfaces(model, mapping_object={"Stratigraphy": ["Sandstone_base"]})
model.interpolation_options.evaluation_options.mesh_extraction = False
sol = gp.compute_model(
    model, engine_config=gp.data.GemPyEngineConfig(backend=gp.data.AvailableBackends.numpy)
)
```

GemPy 2026.0.3 spells the keyword `intpolation_options_tye`. For multiple
groups, establish their order and erosion or onlap relationships before
computing. Only include faults supported by observations. Map each fault
to its group, call `gp.set_is_fault` and check which groups it displaces.

## Check the grid and export sections

For this dense grid, each lithology ID corresponds to one cell centre,
with Z varying fastest. Check the IDs on both sides of the known contact,
excluding centres within one metre of it. The expected IDs are specific
to this model.

```python
# example: gempy-sections
from runpy import run_path
from tempfile import TemporaryDirectory
import pandas as pd

centres = model.grid.regular_grid.values
lithology = sol.raw_arrays.lith_block
assert centres.shape == (240, 3) and lithology.size == len(centres)
height = centres[:, 2] - (-227.5 - 0.125 * (centres[:, 0] - 1000.))
for mask, unit in [(height > 1, 1), (height < -1, 2)]:
    assert mask.any() and np.all(lithology[mask] == unit)

export = run_path("scripts/export_model.py")
with TemporaryDirectory() as folder:
    slices = export["export_to_csv"](model, sol, folder)
    assert len(slices) == 9
    section = pd.read_csv(slices[0])
    first_x = centres[:, 0] == centres[:, 0].min()
    np.testing.assert_allclose(section[["Y", "Z"]], centres[first_x, 1:])
    np.testing.assert_array_equal(section["lithology"], lithology[first_x])
```

The [export helper](scripts/export_model.py) also writes NumPy and VTK
files. Use a persistent output directory to keep the CSVs. CSV slices use
the first, middle and last cell indices on each axis. For an axis-aligned
dense grid, `slice_x_0.csv` contains the Y and Z cell centres and lithology
at the first X centre. Retain the grid, coordinate system and units alongside
the slices to recover the fixed coordinate from its index.

For field data, compare predicted boundaries with independent picks. Check
sections across faults and near grid edges. Optional section plots use
`gempy_viewer.plot_2d` from the separate `gempy-viewer` package. Save the
input sources, unit ID mapping, structural assumptions and library versions.

## Further reading

Use the [data requirements](references/data_requirements.md),
[structural relations](references/structural_relations.md) and
[troubleshooting guide](references/troubleshooting.md) for geological
context. They include older API examples. Follow the construction and
computation calls above for GemPy 2026.0.3.
