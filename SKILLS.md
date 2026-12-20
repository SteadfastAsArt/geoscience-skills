# Geoscience skills catalog

Choose a [workflow](#workflows) for a multi-step analysis or a [domain skill](#domain-skills)
for a specific operation. If several tools fit, [using-geoscience-skills](using-geoscience-skills/SKILL.md)
helps choose among them based on your inputs and the result you need.

Run this command in your project directory to choose from **48 skills**
(8 workflows, 39 domain skills and 1 router).

```bash
npx skills add SteadfastAsArt/geoscience-skills --full-depth
```

Keep `--full-depth` to include nested workflows. Use the linked names with
`--skill` for a [targeted install](docs/COMPATIBILITY.md). Install
[scientific dependencies](#scientific-environments) separately.

## Workflows

You can follow each workflow in one session, starting from the data you have.
If you want additional guidance for a library, install its domain skill separately.

| Goal | Workflow |
| --- | --- |
| Inspect SEG-Y geometry, filter traces and tie seismic data to a well | [seismic-interpretation](workflows/seismic-interpretation/SKILL.md) |
| Check LAS or DLIS curves before estimating porosity, water saturation or lithology | [well-log-evaluation](workflows/well-log-evaluation/SKILL.md) |
| Use elastic logs to model fluid substitution, AVO and synthetic seismograms | [rock-physics-avo](workflows/rock-physics-avo/SKILL.md) |
| Turn mapped contacts or boreholes into a 3D geological model and check its geometry | [geological-modelling](workflows/geological-modelling/SKILL.md) |
| Invert resistivity, electromagnetic, gravity or magnetic surveys and check the fit | [geophysical-inversion](workflows/geophysical-inversion/SKILL.md) |
| Process GPR, ERT or MT surveys independently and compare results at compatible scales | [near-surface-geophysics](workflows/near-surface-geophysics/SKILL.md) |
| Interpret aquifers from logs or test groundwater responses to recharge and pumping | [hydrogeological-analysis](workflows/hydrogeological-analysis/SKILL.md) |
| Calculate climate anomalies or check interpolated grids against withheld stations | [climate-analysis](workflows/climate-analysis/SKILL.md) |

## Domain skills

[Seismic data](#seismic-data-and-rock-physics) · [Well logs](#well-logs) ·
[Geology](#geology-and-geochemistry) · [Geophysics](#geophysics-and-inversion) ·
[Spatial analysis](#spatial-analysis) · [Water and landscapes](#water-and-landscapes) ·
[Climate](#climate) · [Visualization](#maps-and-3d-visualization) · [Data access](#data-access)

### Seismic data and rock physics

| Task | Skill |
| --- | --- |
| Edit SEG-Y or Seismic Unix traces and headers, preserving sample and trace order | [segyio](segyio/SKILL.md) |
| Open SEG-Y as a labelled xarray cube and process it lazily with Dask | [segysak](segysak/SKILL.md) |
| Query FDSN services and process seismograms, event catalogs and instrument responses | [obspy](obspy/SKILL.md) |
| Predict Rayleigh and Love wave dispersion from a layered 1D velocity model | [disba](disba/SKILL.md) |
| Compute elastic moduli, Gassmann fluid substitution, AVO reflectivity or wavelets | [bruges](bruges/SKILL.md) |

### Well logs

| Task | Skill |
| --- | --- |
| Inspect or repair LAS headers, curve units, depth samples and null values | [lasio](lasio/SKILL.md) |
| Identify logical files, frames and channels before extracting DLIS or LIS curves | [dlisio](dlisio/SKILL.md) |
| Despike, resample and compare continuous curves across wells | [welly](welly/SKILL.md) |
| Correlate and plot lithology or stratigraphic intervals by depth | [striplog](striplog/SKILL.md) |
| Estimate porosity and saturation using calibrated fluid and mineral parameters | [petropy](petropy/SKILL.md) |

### Geology and geochemistry

| Task | Skill |
| --- | --- |
| Prepare GIS layers, elevation models and boreholes as spatial constraints | [gemgis](gemgis/SKILL.md) |
| Fit implicit 3D models from contacts and orientations, then export VTK or CSV slices | [gempy](gempy/SKILL.md) |
| Model structural frames, faults and folds with known geometry and event order | [loopstructural](loopstructural/SKILL.md) |
| Review a licensed GeoLime project against its vendor API | [geolime](geolime/SKILL.md) |
| Plot strike, dip and poles on stereonets and estimate fold axes | [mplstereonet](mplstereonet/SKILL.md) |
| Analyse geochemical ratios and plot normalized rare earth patterns or ternary diagrams | [pyrolite](pyrolite/SKILL.md) |

### Geophysics and inversion

| Task | Skill |
| --- | --- |
| Model or invert DC resistivity, electromagnetic, gravity or magnetic surveys | [simpeg](simpeg/SKILL.md) |
| Invert electrical resistivity tomography (ERT), induced polarization or seismic refraction data | [pygimli](pygimli/SKILL.md) |
| Process ground-penetrating radar (GPR) profiles and export radargrams with sampling units | [gprpy](gprpy/SKILL.md) |
| Check magnetotelluric (MT) transfer functions and rotate impedance tensors with MTpy-v2 | [mtpy](mtpy/SKILL.md) |
| Correct gravity observations or fit equivalent sources for potential fields | [harmonica](harmonica/SKILL.md) |
| Calculate normal gravity and convert between geodetic and geocentric coordinates | [boule](boule/SKILL.md) |
| Construct finite-volume meshes and operators on cells, faces and edges | [discretize](discretize/SKILL.md) |
| Simulate wave propagation with symbolic finite-difference operators | [devito](devito/SKILL.md) |
| Test adjoints of matrix-free operators and solve deconvolution or sparse recovery problems | [pylops](pylops/SKILL.md) |

### Spatial analysis

| Task | Skill |
| --- | --- |
| Grid scattered observations with splines and cross-validate scalar or GNSS vector fields | [verde](verde/SKILL.md) |
| Compare variograms and validate ordinary kriging with prediction variance and spatial holdouts | [scikit-gstat](scikit-gstat/SKILL.md) |
| Apply GSLIB-style kriging, declustering, normal scores or sequential Gaussian simulation (SGSIM) | [geostatspy](geostatspy/SKILL.md) |
| Fit geographically weighted neural regression and map local coefficients | [gnnwr](gnnwr/SKILL.md) |

### Water and landscapes

| Task | Skill |
| --- | --- |
| Fit groundwater head time series to rainfall, evaporation and pumping, then check hindcasts | [pastas](pastas/SKILL.md) |
| Build a MODFLOW groundwater flow model and inspect hydraulic heads and water budgets | [flopy](flopy/SKILL.md) |
| Route drainage over an elevation grid and simulate erosion, diffusion or uplift | [landlab](landlab/SKILL.md) |

### Climate

| Task | Skill |
| --- | --- |
| Align coordinates and aggregate labelled NetCDF, HDF5, Zarr or GRIB arrays | [xarray](xarray/SKILL.md) |
| Analyse irregular paleoclimate proxy spectra and test sensitivity to age models | [pyleoclim](pyleoclim/SKILL.md) |

### Maps and 3D visualization

| Task | Skill |
| --- | --- |
| Project geographic data, process GMT grids and export maps | [pygmt](pygmt/SKILL.md) |
| Inspect, slice, render and export 3D VTK meshes and volumes | [pyvista](pyvista/SKILL.md) |

### Data access

| Task | Skill |
| --- | --- |
| Download and cache files using known hashes and versioned URLs | [pooch](pooch/SKILL.md) |
| Fetch versioned Fatiando datasets and preserve their citations | [ensaio](ensaio/SKILL.md) |
| Maintain or migrate caches and loaders from the archived RockHound project | [rockhound](rockhound/SKILL.md) |

## Scientific environments

Use the [tested environment](docs/SCIENTIFIC_TESTING.md) for the selected task.
The [validation matrix](docs/VALIDATION_MATRIX.md) lists the examples, workflow
branches, scripts and agent tasks covered for each skill, including gaps.

- PetroPy uses an older lasio and NumPy combination. The Pyleoclim and PyGMT
  test environments use Python 3.12. See [dependency notes](docs/DEPENDENCY_MAINTENANCE.md).
- Running a FloPy model requires a MODFLOW executable. PyGMT requires the GMT shared library.
- GeoLime requires a licensed vendor distribution. The public PyPI package is a placeholder.
- The legacy RockHound PREM download failed during [collection validation](docs/COLLECTION_VALIDATION.md).
  Prefer Ensaio for datasets it supports.

See [domain audits](docs/DOMAIN_AUDITS.md) and [field data checks](docs/FIELD_DATA_VALIDATION.md)
for the inputs and assumptions behind the tests.

## Discovery and optional review roles

The router is one of the 48 skills. The optional guides for [data quality review](agents/data-qc-reviewer.md),
[mentoring](agents/geoscience-mentor.md) and [cross-validation](agents/cross-validation-reviewer.md)
are separate repository files. Installing skills does not register these roles with an agent.
