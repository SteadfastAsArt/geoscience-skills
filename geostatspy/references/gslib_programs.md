# GSLIB Programs Reference

GeostatsPy implements key programs from GSLIB (Geostatistical Software Library).

## Table of Contents
- [Data Analysis](#data-analysis)
- [Variogram Programs](#variogram-programs)
- [Estimation Programs](#estimation-programs)
- [Simulation Programs](#simulation-programs)
- [Utility Programs](#utility-programs)

## Data Analysis

### HISTPLT - Histogram Plot
```python
GSLIB.hist(
    df['porosity'],
    xmin=0, xmax=0.3,
    log=False,
    cumul=False,
    bins=30,
    xlabel='Porosity',
    title='Porosity Distribution'
)
```

### LOCMAP - Location Map
```python
GSLIB.locmap(
    df, 'X', 'Y', 'porosity',
    xmin=0, xmax=1000, ymin=0, ymax=1000,
    vmin=0.05, vmax=0.25,
    title='Porosity Map',
    vlabel='Porosity (v/v)'
)
```

### PIXELPLT - Pixel Plot for Grids
```python
GSLIB.pixelplt(
    grid_data,
    xmin, xmax, ymin, ymax,
    nx, xsiz, ny, ysiz,
    title='Kriging Estimate',
    xlabel='X', ylabel='Y',
    vlabel='Porosity'
)
```

## Variogram Programs

### GAMV - Experimental Variogram
Calculates experimental semivariogram from irregularly spaced data.

```python
lag, gamma, npairs = geostats.gamv(
    df, 'X', 'Y', 'nscore',
    tmin=-9999, tmax=9999,    # Trimming limits
    xlag=50,                   # Lag distance
    xltol=25,                  # Lag tolerance (usually 0.5 * xlag)
    nlag=15,                   # Number of lags
    azm=0,                     # Azimuth (0=N, 90=E)
    atol=22.5,                 # Angular tolerance
    bandwh=9999,               # Horizontal bandwidth
    isill=0                    # Keep squared score units
)
```

**Parameters:**
| Parameter | Description | Typical Value |
|-----------|-------------|---------------|
| `xlag` | Lag spacing | Data spacing |
| `xltol` | Lag tolerance | 0.5 * xlag |
| `nlag` | Number of lags | 10-20 |
| `azm` | Direction | 0, 45, 90, 135 |
| `atol` | Angular tolerance | 22.5 for 4 dirs |
| `bandwh` | Horizontal bandwidth | 9999 (large) |

### VMODEL - Variogram Model
Evaluates variogram model at specified lags.

```python
# Use the model specified below.
index, lags, gamma_model, covariance, correlation = geostats.vmodel(
    nlag=5, xlag=10, azm=0, vario=vario)
```

### MAKE_VARIOGRAM - Create Variogram Model
```python
# Single structure (isotropic spherical)
vario = GSLIB.make_variogram(
    nug=0.0,           # Nugget
    nst=1,             # Number of structures
    it1=1,             # Type: 1=sph, 2=exp, 3=gaus
    cc1=1.0,           # Sill contribution
    azi1=0,            # Azimuth
    hmaj1=300,         # Major range
    hmin1=300          # Minor range
)

# Nested structures (nugget + 2 structures)
vario = GSLIB.make_variogram(
    nug=0.1,
    nst=2,
    it1=1, cc1=0.4, azi1=45, hmaj1=100, hmin1=50,
    it2=1, cc2=0.5, azi2=45, hmaj2=400, hmin2=200
)
```

## Estimation Programs

### KB2D - 2D Kriging
Simple or ordinary kriging on a 2D grid.

```python
est, var = geostats.kb2d(
    df, 'X', 'Y', 'nscore',
    tmin=-9999, tmax=9999,    # Trimming limits
    nx=50, xmn=25, xsiz=50,   # Grid X: ncells, origin, cell size
    ny=50, ymn=25, ysiz=50,   # Grid Y: ncells, origin, cell size
    nxdis=1, nydis=1,         # Block discretization
    ndmin=1,                   # Minimum data points
    ndmax=10,                  # Maximum data points
    radius=500,                # Search radius
    ktype=0,                   # 0=simple, 1=ordinary
    skmean=0.0,               # Mean for simple kriging
    vario=vario
)
```

**Kriging Types:**
| ktype | Method | When to Use |
|-------|--------|-------------|
| 0 | Simple Kriging | Known stationary mean |
| 1 | Ordinary Kriging | Unknown local mean |

### KB3D - 3D Kriging
Extension to 3D grids with additional z-parameters.

```python
est, var = geostats.kb3d(
    df, 'X', 'Y', 'Z', 'nscore',
    # ... similar parameters plus z-grid specs
    nz=20, zmn=5, zsiz=10,
    # ... and vertical search
    radius_vert=50
)
```

## Simulation Programs

### SGSIM - Sequential Gaussian Simulation
Follow the [2D example](simulation_methods.md#basic-sgsim) with the fitted
score table and `itrans=0`. SGSIM returns (realizations, Y, X), including
a leading axis for a single realization.

### SISIM - Sequential Indicator Simulation
For categorical variables or multiple cutoffs.

```python
# Define thresholds and indicator variograms
thresholds = [0.10, 0.15, 0.20]  # Porosity cutoffs
# Each threshold needs its own indicator variogram
```

## Utility Programs

### NSCORE - Normal Score Transform

Continue from Quick Reference in SKILL.md. The helper calls
`geostats.nscore` with one row per distinct finite value and its frequency
as weight. It assigns the corresponding table score back to each observation.
Only the training data determine these equal-sample empirical probabilities.

```python
tvpor, tnspor = helpers['normal_score_transform'](samples, 'porosity')
df = samples.dropna(subset=['nscore']).copy()
```

### BACKTR - Back Transform

For GeostatsPy 0.0.79 the call signature is
`geostats.backtr(df, vcol, vr, vrg, zmin, zmax, ltail, ltpar, utail, utpar)`.
Use the shared helper to preserve array axes and missing cells. It linearly
interpolates between score knots, including the first interval. Outside the
table it passes finite scores in a DataFrame column to `backtr` with tail
codes 1 and 1 for interpolation in cumulative probability. Specify bounds
that enclose the training range and are defensible for the property.

```python
score_grid = np.array([[tnspor[0], (tnspor[0] + tnspor[1]) / 2, np.nan],
                       [-999., tnspor[-1] + .5, tnspor[0] - .5]])
original_grid = back_transform(score_grid, tvpor, tnspor, 0., .35)
```

The grid retains its 2 × 3 shape. KB2D's -999 and the NaN remain missing.
Use `unestimated=-99.` for the SGSIM score array.

### DECLUS - Declustering
```python
wts, cell_size, ncut = geostats.declus(
    df, 'X', 'Y', 'porosity',
    iminmax=1,         # 1=minimize, 2=maximize mean
    noff=10,           # Number of offsets
    ncell=20,          # Number of cell sizes to try
    cmin=10,           # Minimum cell size
    cmax=500           # Maximum cell size
)
```

## Variogram Model Types

| Code | Name | Formula | Range Behavior |
|------|------|---------|----------------|
| 1 | Spherical | 1.5(h/a) - 0.5(h/a)^3 | Finite at a |
| 2 | Exponential | 1 - exp(-3h/a) | Practical at a |
| 3 | Gaussian | 1 - exp(-3(h/a)^2) | Practical at a |
| 4 | Power | (h)^w | Unbounded |

## Common Workflows

### Omnidirectional Variogram
```python
lag, gamma, npairs = geostats.gamv(
    df, 'X', 'Y', 'nscore',
    tmin=-9999, tmax=9999, xlag=50, xltol=25, nlag=15,
    azm=0, atol=90,        # 90 degree tolerance = omnidirectional
    bandwh=9999, isill=0
)
```

### Directional Variograms (4 directions)
```python
directions = [0, 45, 90, 135]  # N-S, NE-SW, E-W, NW-SE
variograms = {}

for azm in directions:
    lag, gamma, npairs = geostats.gamv(
        df, 'X', 'Y', 'nscore',
        tmin=-9999, tmax=9999, xlag=50, xltol=25, nlag=15,
        azm=azm, atol=22.5,    # 22.5 for 4 directions
        bandwh=9999, isill=0
    )
    variograms[azm] = (lag, gamma, npairs)
```

### Cross-Validation

Split locations or spatial blocks first. Fit the score table and variogram
on each training fold and krige at the held-out locations. Compare the
back-transformed predictions with observed values in original units. Report
the unsupported count and exclude it from error statistics.
