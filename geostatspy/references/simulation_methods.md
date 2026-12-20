# Geostatistical Simulation Methods

## Table of Contents
- [Overview](#overview)
- [Sequential Gaussian Simulation (SGSIM)](#sequential-gaussian-simulation-sgsim)
- [Sequential Indicator Simulation (SISIM)](#sequential-indicator-simulation-sisim)
- [Multiple Realizations](#multiple-realizations)
- [Post-Processing](#post-processing)
- [Best Practices](#best-practices)

## Overview

Simulation generates realizations conditional on observations and a specified
model. Check conditioning at the observation support and assess variogram
reproduction across draws before interpreting the ensemble spread.

**Kriging vs Simulation:**
| Aspect | Kriging | Simulation |
|--------|---------|------------|
| Output | Single estimate | Multiple realizations |
| Smoothing | Yes (variance reduction) | No (full variance) |
| Uncertainty | Kriging variance | Ensemble statistics |
| Use case | Best estimate | Risk assessment |

## Sequential Gaussian Simulation (SGSIM)

### Algorithm Steps
1. Transform data to normal scores
2. Define a random path through all grid nodes
3. At each node:
   - Find nearby conditioning data and previously simulated nodes
   - Perform simple kriging
   - Draw from conditional distribution N(SK estimate, SK variance)
   - Add simulated value to conditioning set
4. Back-transform to original units

### Basic SGSIM

Continue after the score transform and spherical variogram in SKILL.md.
The 5 × 4 demonstration grid uses centres at 5 m offsets so the synthetic
observations are off-grid. With coincident samples and grid nodes, the
same example produced a singular kriging system in GeostatsPy 0.0.79.
Verify conditioning and grid registration for each real survey.
Do not shift measured locations to force the calculation to run.

```python
def simulate(nsim, seed=73073):
    scores = geostats.sgsim(
        df, 'X', 'Y', 'nscore', wcol=-1, scol=-1, tmin=-9999, tmax=9999,
        itrans=0, ismooth=0, dftrans=None, tcol=-1, twtcol=-1,
        zmin=-4., zmax=4., ltail=1, ltpar=1, utail=1, utpar=1,
        nsim=nsim, nx=5, xmn=5, xsiz=10, ny=4, ymn=5, ysiz=10,
        seed=seed, ndmin=1, ndmax=6, nodmax=5, mults=0, nmult=0,
        noct=0, ktype=0, colocorr=0., sec_map=None, vario=vario)
    return back_transform(scores, tvpor, tnspor, 0., .35, unestimated=-99.)

sim_original = simulate(1)  # (1, 4, 5) in porosity units
```

### Key Parameters

Use `itrans=0` for pre-transformed data. The 2D implementation derives the
search radius from the variogram ranges. Check support for `ndmin` and
choose `ndmax` and `nodmax` for the available samples and simulated nodes.
The output order is (realization, Y, X) with the highest Y first.

### Tail Extrapolation

With `itrans=0`, the external inverse transform supplies the original-unit
tail limits. It uses linear interpolation in cumulative probability between
each endpoint and its specified bound. Verify the bounds for your property.
A second inverse transform on already transformed realizations distorts the
distribution.

## Sequential Indicator Simulation (SISIM)

For categorical variables or non-Gaussian distributions.

### Indicator Transform
```python
# Single threshold
threshold = 0.15
df['ind'] = (df['porosity'] > threshold).astype(float)

# Multiple thresholds
thresholds = [0.08, 0.12, 0.16, 0.20]
for i, t in enumerate(thresholds):
    df[f'ind_{i}'] = (df['porosity'] > t).astype(float)
```

### Indicator Variograms
Each threshold needs its own variogram:
```python
ind_varios = []
for i, t in enumerate(thresholds):
    # Calculate indicator variogram
    lag, gamma, npairs = geostats.gamv(
        df, 'X', 'Y', f'ind_{i}',
        tmin=-9999, tmax=9999, xlag=50, xltol=25, nlag=15,
        azm=0, atol=90, bandwh=9999, isill=0
    )

    # Fit model
    indicator_model = GSLIB.make_variogram(nug=0.05, nst=1, it1=1,
                                  cc1=0.2, azi1=0, hmaj1=200, hmin1=200)
    ind_varios.append(indicator_model)
```

### Facies Simulation
```python
# For categorical facies (sand, shale, limestone)
# 1. Define indicator for each facies
# 2. Calculate indicator variogram for each
# 3. Run SISIM
# 4. Post-process to ensure single facies per cell
```

## Multiple Realizations

### Generating Ensemble

```python
n_realizations = 3  # Small shape check, insufficient for risk estimates.
simulations = simulate(n_realizations)
```

### Ensemble Statistics

Track the valid realization count. This example reports a cell only where
every realization is supported. Missing cells must not count as low porosity.

```python
count = np.isfinite(simulations).sum(axis=0)
complete = count == len(simulations)
e_type = np.where(complete, simulations.mean(axis=0), np.nan)
std_map = np.where(complete, simulations.std(axis=0), np.nan)
p10, p50, p90 = np.percentile(simulations, [10, 50, 90], axis=0)
prob_high = np.where(complete, (simulations > 0.15).mean(axis=0), np.nan)
```

## Post-Processing

### Checking Reproduction

#### Histogram Reproduction
```python
# Compare histogram of simulations to input data
import matplotlib.pyplot as plt
all_sim_values = simulations[np.isfinite(simulations)]

plt.figure(figsize=(10, 4))
plt.subplot(1, 2, 1)
plt.hist(df['porosity'], bins=30, density=True, alpha=0.7, label='Data')
plt.subplot(1, 2, 2)
plt.hist(all_sim_values, bins=30, density=True, alpha=0.7, label='Simulations')
```

#### Variogram Reproduction
```python
# Calculate variogram from one realization
# Compare to input variogram model
```

### Volume Calculations
```python
# Calculate connected volumes, reserves, etc.
cell_volume = xsiz * ysiz * zsiz  # Cell volume in appropriate units

# Total pore volume per realization
pore_volumes = []
for sim in simulations:
    pore_vol = np.sum(sim * cell_volume)
    pore_volumes.append(pore_vol)

# Statistics
mean_pv = np.mean(pore_volumes)
p10_pv = np.percentile(pore_volumes, 10)
p90_pv = np.percentile(pore_volumes, 90)
```

## Best Practices

### Data Preparation
1. **Quality control** - Remove outliers, check coordinates
2. **Decluster** - Weight clustered data appropriately
3. **Transform** - Use normal scores for SGSIM
4. **Check stationarity** - Verify mean/variance don't trend

### Variogram Modeling
1. **Start omnidirectional** - Get overall structure
2. **Check anisotropy** - Compare directional variograms
3. **Ensure positive definiteness** - Use valid model combinations
4. **Match sill to variance** - Sill should equal data variance

### Simulation Settings
1. **Search support** - Inspect local sample counts and unsupported cells
2. **Enough realizations** - Check convergence of the target summaries
3. **Random streams** - Record the seed and avoid reusing it across batches
4. **Check reproduction** - Validate histogram and variogram

### Common Issues

| Issue | Cause | Solution |
|-------|-------|----------|
| Artifacts | Search too small | Increase radius |
| Wrong variance | Bad back-transform | Check zmin/zmax |
| Trends | Non-stationarity | Detrend first |
| Bull's eyes | Nugget effect | Verify nugget in model |

### Memory Management
```python
# For large models, process in batches
batch_size = 10
for batch_start in range(0, n_realizations, batch_size):
    batch_end = min(batch_start + batch_size, n_realizations)

    batch_sims = simulate(batch_end - batch_start, seed=73073 + batch_start)
    np.save(f'sims_{batch_start}_{batch_end}.npy', batch_sims)
```
