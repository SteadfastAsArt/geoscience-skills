# DLIS to formation-evaluation QC

Use this alternative to the LAS reader for one depth-indexed RP66 frame.
Record the well, run, depth datum and channel definitions. Inspect all logical
files and frames before selecting a run. The same mnemonic can occur with
different origins or copy numbers.

## Select a frame and map channels

```python
from dlisio import dlis
import numpy as np
import pandas as pd

def inventory(path):
    with dlis.load(str(path)) as files:
        return [(i, j, frame.name, frame.index_type,
                 [(ch.fingerprint, ch.units, ch.dimension) for ch in frame.channels])
                for i, logical in enumerate(files)
                for j, frame in enumerate(logical.frames)]

def read_qc_frame(path, logical_file, frame_index, mapping, nulls=None):
    units = {'DEPT': {'m'}, 'GR': {'api', 'gapi'},
             'RHOB': {'g/cm3', 'g/cm³', 'g/c3'}, 'RT': {'ohm-m', 'ohm.m', 'ohmm'}}
    nulls = {} if nulls is None else nulls
    if set(mapping) != set(units) or len(set(mapping.values())) != len(units):
        raise ValueError('Map DEPT, GR, RHOB and RT to four distinct fingerprints')
    if set(nulls) - set(units):
        raise ValueError('Unknown curve in vendor null mapping')
    with dlis.load(str(path)) as files:
        if not 0 <= logical_file < len(files) or not 0 <= frame_index < len(files[logical_file].frames):
            raise ValueError('Check the logical file and frame indices')
        frame = files[logical_file].frames[frame_index]
        if frame.index_type != 'BOREHOLE-DEPTH' or mapping['DEPT'] != frame.channels[0].fingerprint:
            raise ValueError('Select a borehole-depth frame and its actual index channel')
        channels = {ch.fingerprint: ch for ch in frame.channels}
        records = frame.curves()
        columns = {}
        for key, accepted in units.items():
            fp = mapping[key]
            if fp not in channels:
                raise ValueError(f'{key} fingerprint missing from selected frame')
            values = records[fp]
            if values.ndim != 1 or values.dtype.kind not in 'fiu':
                raise ValueError(f'{key} must be a real numeric scalar channel')
            if (channels[fp].units or '').strip().lower() not in accepted:
                raise ValueError(f'Check and convert {key} units before QC')
            columns[key] = values.astype(float, copy=True)
            if key in nulls:
                columns[key][columns[key] == nulls[key]] = np.nan
    depth = columns['DEPT']
    if len(depth) < 2 or not np.isfinite(depth).all() or not np.all(np.diff(depth) > 0):
        raise ValueError('Require finite, strictly increasing depth in metres')
    return pd.DataFrame(columns)
```

Inspect `inventory(path)` and verify which channel actually represents true
formation resistivity. Use the full fingerprints from that file. The following
values illustrate one selection. Replace the indices and fingerprints together.

```python
mapping = {'DEPT': 'T.CHANNEL-I.DEPTH-O.0-C.0', 'GR': 'T.CHANNEL-I.GR-O.2-C.0',
           'RHOB': 'T.CHANNEL-I.RHOB-O.0-C.0', 'RT': 'T.CHANNEL-I.RT-O.0-C.0'}
df = read_qc_frame(path, 0, 1, mapping)
```

Only pass a per-curve marker such as `nulls={'RT': -999.25}` when the vendor
documents it for that channel. Retain NaNs, source identifiers and the selected
mapping. If a curve uses different units, convert the numeric values and record
the conversion before QC. If the required curves live in different frames,
reconcile their depth references, sample support and gaps separately.

Continue with Stage 2 using `df`. Review sampling before applying the example's
33-sample despiker and 0.5 m grid. Split discontinuous runs before resampling
to avoid fabricating readings across unlogged intervals.
