# LoopStructural alternative for an inclined contact

Use this in place of the GemPy model and export. The synthetic observations
describe an unfaulted plane in local projected metres with elevation positive
upwards. The field is the signed **vertical** offset in metres from the
contact `Z = -227.5 - 0.125 * (X - 1000)`. Its zero level marks the interface.

## Interpolate and check the contact

```python
from itertools import product
from LoopStructural import GeologicalModel
import numpy as np
import pandas as pd
import pyvista as pv

origin = np.array([1000., 2000., -300.])
maximum = np.array([1200., 2120., -180.])
xyz = np.array(list(product([1020., 1100., 1180.], [2020., 2100.], [-280., -200.])))
data = pd.DataFrame(xyz, columns=['X', 'Y', 'Z'])
data['feature_name'] = 'strat'
data['val'] = data['Z'] + 227.5 + 0.125 * (data['X'] - 1000.)
data[['gx', 'gy', 'gz']] = [0.125, 0., 1.]
model = GeologicalModel(origin, maximum)
model.data = data
model.create_and_add_foliation('strat', interpolatortype='FDI', nelements=1000)
model.update()

# World coordinates, x-fastest point order for VTK.
shape = (9, 7, 6)
points = model.regular_grid(nsteps=shape, shuffle=False, order='F')
grid = pv.StructuredGrid()
grid.points = points
grid.dimensions = shape
grid.point_data['strat'] = model.evaluate_feature_value('strat', points)
if not np.isfinite(grid['strat']).all():
    raise ValueError('Check model support and constraints')
surface = grid.contour([0.], scalars='strat')
if not surface.n_cells:
    raise ValueError('No contact intersects the grid')
```

Check that the contact crosses `Z = -240 m` at `X = 1100 m`. Save the
continuous point field with `grid.save('strat.vtk')` or the extracted contact
with `surface.save('contact.vtp')` if requested.

For real work, replace the synthetic bounds and constraints. Keep XYZ in the
same projected CRS, units and vertical datum. Assign levels from the observed
contacts and use the measured gradient or normal conventions of the selected
interpolator. Check independent contacts, orientation polarity and response
to grid refinement. Fault and fold frames require separate observations.
