---
name: geostatspy
description: >-
  Use GeostatsPy for GSLIB-style kriging, normal scores, declustering and
  sequential Gaussian simulation (SGSIM). For ordinary kriging with spatial
  holdout and prediction variance, consider scikit-gstat.
license: MIT
metadata:
  version: "1.0.3"
  author: Geoscience Skills
  tags: '["Geostatistics", "Variogram", "Kriging", "SGSIM", "GSLIB", "Spatial Estimation"]'
  dependencies: '["geostatspy==0.0.79", "numpy", "pandas", "matplotlib", "tqdm"]'
  complements: '["verde", "scikit-gstat"]'
  workflow_role: analysis
  skill_type: domain
---

# GeostatsPy - Geostatistical Analysis

## Quick Reference

Run the examples in order from the installed skill directory. They use
GeostatsPy 0.0.79, synthetic local metre coordinates and porosity as a
fraction. The last row is missing and the two 0.16 samples share a score.

```python
from runpy import run_path
import geostatspy.GSLIB as GSLIB
import geostatspy.geostats as geostats
import numpy as np
import pandas as pd

helpers = run_path('scripts/kriging_example.py')
back_transform = helpers['back_transform']
samples = pd.DataFrame({
    'X': [0., 40., 0., 40., 20., 10., 30.],
    'Y': [0., 0., 30., 30., 10., 20., 20.],
    'porosity': [.23, .12, .16, .18, .25, .16, np.nan],
})
```

## Key Functions

| Category | Functions |
|----------|-----------|
| Visualization | `locmap`, `pixelplt`, `hist` |
| Variogram | `gamv`, `vmodel` |
| Kriging | `kb2d`, `kb3d` |
| Simulation | `sgsim`, `sisim` |
| Transforms | `nscore`, `backtr` |
| Declustering | `declus` |

## Common Operations

### 1. Normal Score Transform

Fit on the training set only. Decode any documented source nulls first.
The helper uses sample frequencies for ties and requires at least three
distinct finite values. Here the illustrative tail limits are 0 and 0.35 v/v.

```python
tvpor, tnspor = helpers['normal_score_transform'](samples, 'porosity')
original = back_transform(samples['nscore'].to_numpy(), tvpor, tnspor, 0., .35)
df = samples.dropna(subset=['nscore']).copy()
```

Check [the transform table and tails](references/gslib_programs.md#utility-programs)
before adapting the example. In 0.0.79 the raw `nscore` output can misplace
the minimum, and `backtr` can skip the lowest interpolation interval.

### 2. Experimental Variogram
```python
lag, gamma, npairs = geostats.gamv(
    df, 'X', 'Y', 'nscore',
    tmin=-9999, tmax=9999,    # Trimming limits
    xlag=10, xltol=5,         # Lag distance, tolerance in metres
    nlag=5, azm=0, atol=90, bandwh=9999, isill=0)
```

### 3. Variogram Model
The spherical model is prescribed for the demonstration. Estimate a model
from supported lag bins for real data and inspect directional differences.

```python
# Types: 1=spherical, 2=exponential, 3=gaussian
vario = GSLIB.make_variogram(
    nug=0.0, nst=1,            # Nugget, number of structures
    it1=1, cc1=1.0,            # Type, sill contribution
    azi1=0, hmaj1=40, hmin1=40)  # Azimuth, major/minor range
```

### 4. Kriging (kb2d)
```python
est, var = geostats.kb2d(
    df, 'X', 'Y', 'nscore', tmin=-9999, tmax=9999,
    nx=5, xmn=0, xsiz=10, ny=4, ymn=0, ysiz=10,
    nxdis=1, nydis=1, ndmin=1, ndmax=6,
    radius=50, ktype=0, skmean=0.0, vario=vario)
porosity_grid = back_transform(est, tvpor, tnspor, 0., .35)
var = np.where(np.isfinite(porosity_grid) & (var != -999), var, np.nan)
```

The 4 × 5 grid starts at the highest Y row. Variance remains in squared
normal-score units. A nonlinear inverse of the kriged score generally differs
from the conditional mean in porosity units.

### 5. Sequential Gaussian Simulation
Continue with [the 2D SGSIM example](references/simulation_methods.md#basic-sgsim).
Back-transform each realization before computing original-unit summaries.

### 6. Declustering
```python
wts, cell_size, ncut = geostats.declus(
    df, 'X', 'Y', 'porosity', iminmax=1, noff=10, ncell=20, cmin=10, cmax=500)
declustered_mean = np.average(df['porosity'], weights=wts)
```

## Variogram Models

| Code | Model | Use Case |
|------|-------|----------|
| 1 | Spherical | Most common, finite range |
| 2 | Exponential | Reaches sill asymptotically |
| 3 | Gaussian | Very smooth, parabolic near origin |
| 4 | Power | Unbounded, fractal-like |

## Key Parameters

| Parameter | Description |
|-----------|-------------|
| `nug` | Nugget effect (measurement error + micro-scale variation) |
| `sill` | Total variance (nugget + structure contributions) |
| `range` | Distance where correlation becomes negligible |
| `azimuth` | Direction of maximum continuity (degrees from N) |
| `ktype` | 0=simple kriging (known mean), 1=ordinary kriging |

## When to Use vs Alternatives

| Use Case | Tool | Why |
|----------|------|-----|
| GSLIB-style workflows | **GeostatsPy** | Direct port of GSLIB programs to Python |
| SGSIM / SISIM simulation | **GeostatsPy** | Full GSLIB simulation engine |
| Declustering spatial data | **GeostatsPy** | Built-in `declus` function |
| Modern variogram API | **scikit-gstat** | Cleaner API, sklearn integration |
| Kriging only (no simulation) | **pykrige** | Focused API, universal kriging support |
| Random field generation | **gstools** | Flexible covariance models, field generation |
| Large-scale 3D geomodelling | **SGeMS / Petrel** | GUI-based, industrial workflows |
| Indicator simulation | **GeostatsPy** (`sisim`) | Categorical property simulation |

**Choose GeostatsPy when**: You need GSLIB-compatible workflows in Python, especially
for sequential simulation (SGSIM/SISIM), declustering, or if you are familiar with
GSLIB parameter conventions. Best for reservoir characterization workflows.

**Choose scikit-gstat when**: You prefer a modern scikit-learn-style API for variogram
analysis and kriging, with better integration into Python data science workflows.

**Choose pykrige when**: You only need kriging interpolation (no simulation) and want
universal kriging with external drift or regression kriging capabilities.

## Common Workflows

### Variogram Analysis and Kriging Interpolation
- [ ] Load spatial data into a pandas DataFrame
- [ ] Explore data with `GSLIB.locmap()` and `GSLIB.hist()`
- [ ] Check for clustering and decluster with `geostats.declus()` if needed
- [ ] For Gaussian simulation, fit and retain the training-set transformation table
- [ ] Compute experimental variogram with `geostats.gamv()` (isotropic first)
- [ ] Check directional variograms for anisotropy (azimuths 0, 45, 90, 135)
- [ ] Fit variogram model with `GSLIB.make_variogram()`
- [ ] Overlay model on experimental variogram to verify fit
- [ ] Run kriging with `geostats.kb2d()` (ktype=1 for ordinary)
- [ ] Run SGSIM for uncertainty quantification (50-100 realizations)
- [ ] Back-transform normal scores with the saved table and justified tail bounds
- [ ] Validate with cross-validation or holdout data

## Common Issues

| Issue | Solution |
|-------|----------|
| Variogram doesn't reach sill | Increase `nlag` or `xlag` to capture full range |
| Negative estimates | Check score space, unestimated cells, physical bounds and model assumptions |
| SGSIM artifacts | Check grid definition (xmn, xsiz) matches data extent |
| Too few variogram pairs | Increase `atol` (angular tolerance) or `xltol` (lag tolerance) |
| Hole effect in variogram | May indicate periodicity; try nested structures |

## Tips

1. **Choose the scale** - Ordinary kriging can operate directly on the property
2. **Start isotropic** - Add anisotropy only if justified by directional variograms
3. **Check variogram pairs** - Ensure enough pairs at each lag
4. **Multiple realizations** - Use 50-100+ for uncertainty quantification
5. **Back-transform last** - Apply to final results only

## References

- **[GSLIB Programs](references/gslib_programs.md)** - GSLIB program reference
- **[Simulation Methods](references/simulation_methods.md)** - SGSIM, SISIM, and other methods

## Scripts

- [Kriging example](scripts/kriging_example.py) supplies the shared transform
  functions. Its CSV demo uses the observed property range as tail limits.
