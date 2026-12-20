# Scientific checks

The suites in `tests/science/` execute actual library APIs, repository scripts or
Python blocks in skill documents. Generated fixtures have independent numerical
answers; published field fixtures retain source bytes, licenses and conventions.
Passing these tests does not establish skill activation inside an agent: see
[agent evaluations](AGENT_EVALUATIONS.md) for that separate evidence.

The [per-skill validation matrix](VALIDATION_MATRIX.md) maps every skill and
bundled script to declared checks or explicit gaps. Its scopes distinguish
standalone scripts from library use inside a workflow. The inventory validator
does not execute tests or establish that mapped tests passed.

## Helper and workflow regression checks

On 2026-12-20, two isolated Python 3.12 environments on Ubuntu under WSL
passed **62 checks without skips**. The five `models` suites ran 40 checks,
including both Python blocks in the GemPy skill. The three `helpers`
suites ran 22, including GeostatsPy and PyLops. See the [reproduction
commands](#reproduce-core-modelling-and-helper-checks) and
[scientific CI history](https://github.com/SteadfastAsArt/geoscience-skills/actions/workflows/test-science.yml)
for results by revision.

An earlier four-environment run covered 169 checks without skips. The core environment
ran 96 (including three fixture readbacks) and the domain audit ran 28 on
Windows. The models environment ran 38 and the numerical helpers ran seven
in Ubuntu under WSL. The remaining environments were outside this run.

The helper suites exercise 23 previously unmapped scripts. See
[core](../tests/science/test_core_helpers.py) for local I/O, output readbacks
and simulated FDSN responses, [models](../tests/science/test_model_helpers.py)
for grid order, input checks, survey physics and projected output, and
[numerical helpers](../tests/science/test_numerical_helpers.py) for known
solutions and physical limits. Coverage includes selected functions and CLI
paths. Live services, full inversion recovery and all format variants require
separate evidence.

The DLIS audit follows a selected depth-indexed frame through the actual
well-log QC example. The structural audit checks an unfaulted interpolation.
Modelling an observed fault or fold requires separate input constraints.

### CSV and Markdown regressions

The [model helper suite](../tests/science/test_model_helpers.py) reopens a
synthetic GemPy model and compares all rows of the nine CSV sections against
the original grid centres and lithology. The grid is dense and axis-aligned.

The `helpers` environment runs two more suites against the Python blocks
in the skill source files. [GeostatsPy](../tests/science/test_geostatspy_examples.py)
checks the transform table, ties, interpolation, tails and missing cells in
small kriging and simulation cases. [PyLops](../tests/science/test_pylops_examples.py)
checks CPU examples using the pinned solver APIs. See the
[coverage matrix](VALIDATION_MATRIX.md) for the exact scope.

## Isolated environments

Use a fresh path for each environment. Do not install this catalog into a user's
global Python environment, or combine all requirements into one lockfile.

| Environment | Python | Baseline | Suites |
| --- | --- | --- | --- |
| Core | 3.12 | [requirements-core.txt](../tests/science/requirements-core.txt) | I/O, seismic, well logs, Bruges/disba, field well/waveform, evaluation-fixture readback, core helper CLIs |
| Models | 3.12 | [requirements-models.txt](../tests/science/requirements-models.txt) | GemPy/SimPEG/pyGIMLi examples, GNSS, field ERT, modelling helpers |
| Helpers | 3.12 | [requirements-helpers.txt](../tests/science/requirements-helpers.txt) | Seven numerical scripts plus GeostatsPy and PyLops examples. Install a C compiler for Devito. |
| Domain audits | 3.11 | [requirements-audits.txt](../tests/science/requirements-audits.txt) | DLIS, GIS/DEM, LoopStructural |
| PetroPy | 3.11 | [requirements-audits-petropy.txt](../tests/science/requirements-audits-petropy.txt) | Configured fluid and multimineral examples with compatible lasio |
| New collection | 3.12 | [requirements-collection.txt](../tests/science/requirements-collection.txt) | FloPy/MODFLOW, discretize, SEGY-SAK, Pyleoclim, Boule, Ensaio and legacy RockHound parser |
| PyGMT | 3.12 | [environment-pygmt.yml](../tests/science/environment-pygmt.yml) | Real GMT rendering and grid sampling |
| Hydro workflow | 3.11 | [requirements-hydro-workflow.txt](../tests/science/requirements-hydro-workflow.txt) | Pastas field hindcast, chronological holdout, diagnostics and model readback |
| Climate workflow | 3.12 | [requirements-climate-workflow.txt](../tests/science/requirements-climate-workflow.txt) | NOAA station aggregation, temporal/spatial isolation, calendars and NetCDF readback |
| GPR workflow | 3.11 | [requirements-near-surface-gpr.txt](../tests/science/requirements-near-surface-gpr.txt) plus fixed GPRPy source | Real field raw-format processing/export and controlled physical-unit examples |
| MT workflow | 3.12 | [requirements-near-surface-mt.txt](../tests/science/requirements-near-surface-mt.txt) | MTpy-v2 EDI/QC/rotation/export and independent tensor oracles |
| Geostatistics | 3.12 | [requirements-geostatistics.txt](../tests/science/requirements-geostatistics.txt) | SciKit-GStat variogram parameters, ordinary kriging, spatial holdout and diagnostic CLI readback |

Core retains pandas 2.3.3 because Welly calls an API removed in pandas 3, and
setuptools 80.9.0 because Welly/Bruges still import `pkg_resources`. Modelling and
new-collection environments passed with pandas 3.0.5. PetroPy requires its own
older lasio/NumPy combination. See [dependency validation](DEPENDENCY_MAINTENANCE.md)
and [domain audit constraints](DOMAIN_AUDITS.md) before changing a pin.

## Run a registered environment

The maintainer Python needs PyYAML, as for `validate_skills.py`. Select an
existing scientific interpreter using the environment IDs in
[the matrix](VALIDATION_MATRIX.md#isolated-environments):

```bash
python3 scripts/check_coverage.py --check
python3 scripts/run_science.py --environment models \
  --python /tmp/geoscience-model-tests/bin/python \
  --report /tmp/geoscience-model-run.json
```

The runner checks the declared Python major/minor and runs each registered suite
in a separate process. Missing dependencies, failed imports, zero tests, skips,
expected failures and timeouts fail the run. It does not install dependencies
or external executables. Supply MODFLOW/GMT/GPR setup where required below.
The optional JSON report records actual Python/package versions, baseline and
test-source hashes, test counts and outcomes. An existing report is never
overwritten. A baseline hash identifies the requested requirements file; actual
installed versions are recorded separately, not assumed to match its pins.

For the SciKit-GStat baseline, create an isolated Python 3.12 environment:

```bash
python3.12 -m venv /tmp/geoscience-geostatistics-tests
/tmp/geoscience-geostatistics-tests/bin/python -m pip install -r tests/science/requirements-geostatistics.txt
python3 scripts/run_science.py --environment geostatistics \
  --python /tmp/geoscience-geostatistics-tests/bin/python \
  --report /tmp/geoscience-geostatistics-run.json
```

The geostatistics and helpers jobs use the runner. The geostatistics job
also uploads its JSON report. The lightweight CI job checks the inventory
and generated matrix for drift.

## Reproduce core, modelling and helper checks

Run from the repository root on Linux. Use fresh paths and a maintainer
Python with PyYAML. The core screenshot test needs a working OpenGL display.
On headless Ubuntu, install `xvfb`, `xauth` and `libgl1-mesa-dri` as in the
[CI workflow](../.github/workflows/test-science.yml). Devito needs a C compiler
in the helpers environment.

```bash
export MPLBACKEND=Agg
export MPLCONFIGDIR=/tmp/geoscience-mpl-tests
export PYVISTA_OFF_SCREEN=true
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1

python3.12 -m venv /tmp/geoscience-core-tests
/tmp/geoscience-core-tests/bin/python -m pip install -r tests/science/requirements-core.txt
LIBGL_ALWAYS_SOFTWARE=1 VTK_DEFAULT_OPENGL_WINDOW=vtkXOpenGLRenderWindow \
  xvfb-run -a python3 scripts/run_science.py --environment core \
  --python /tmp/geoscience-core-tests/bin/python

python3.12 -m venv /tmp/geoscience-model-tests
/tmp/geoscience-model-tests/bin/python -m pip install -r tests/science/requirements-models.txt
python3 scripts/run_science.py --environment models \
  --python /tmp/geoscience-model-tests/bin/python

python3.12 -m venv /tmp/geoscience-helper-tests
/tmp/geoscience-helper-tests/bin/python -m pip install -r tests/science/requirements-helpers.txt
python3 scripts/run_science.py --environment helpers \
  --python /tmp/geoscience-helper-tests/bin/python
```

For the domain audits, create separate Python 3.11 environments and run the
commands in [DOMAIN_AUDITS.md](DOMAIN_AUDITS.md). Their PetroPy and main-audit
requirements must not be installed over one another.

## New collection and external executables

```bash
python3.12 -m venv /tmp/geoscience-collection-tests
/tmp/geoscience-collection-tests/bin/python -m pip install -r tests/science/requirements-collection.txt
python3 scripts/install_modflow_test.py --directory /tmp/geoscience-modflow-tests/bin
MODFLOW_EXE=/tmp/geoscience-modflow-tests/bin/mf6 /tmp/geoscience-collection-tests/bin/python tests/science/test_collection_examples.py -v

conda env create --prefix /tmp/geoscience-pygmt-tests --file tests/science/environment-pygmt.yml
conda run --prefix /tmp/geoscience-pygmt-tests python tests/science/test_pygmt_examples.py -v
```

MODFLOW is downloaded from a fixed official release with archive/executable
hashes and written only to the explicit test directory. No user-level FloPy
installation metadata is used. The pinned binary is Linux x86-64; the GMT
shared library and Ghostscript are isolated by conda. Scientific CI currently
runs on Linux; Windows installation tests are separate from scientific execution.

After dependency/executable setup, the suites use offline data. Ensaio exercises
a genuine hash-verified cached dataset; RockHound exercises a synthetic cached
CSV because its legacy PREM download URL failed. Missing Python dependencies,
GMT or MODFLOW **fail** the relevant test; they are never reported as skipped
examples that passed validation.

## End-to-end workflow checks

Four additional environments keep Pastas 2.0, GPRPy, MTpy-v2 and climate
dependencies separate. The new ERT workflow runs in the existing modelling
environment. All data fixtures are local; dependency installation needs network
access, while the scientific execution does not.

```bash
python3.11 -m venv /tmp/geoscience-hydro-workflow
/tmp/geoscience-hydro-workflow/bin/python -m pip install -r tests/science/requirements-hydro-workflow.txt
/tmp/geoscience-hydro-workflow/bin/python tests/science/test_hydro_workflow.py -v

python3.12 -m venv /tmp/geoscience-climate-workflow
/tmp/geoscience-climate-workflow/bin/python -m pip install -r tests/science/requirements-climate-workflow.txt
/tmp/geoscience-climate-workflow/bin/python tests/science/test_climate_workflow.py -v

python3.11 -m venv /tmp/geoscience-gpr-workflow
/tmp/geoscience-gpr-workflow/bin/python -m pip install -r tests/science/requirements-near-surface-gpr.txt
/tmp/geoscience-gpr-workflow/bin/python -m pip install https://github.com/NSGeophysics/GPRPy/archive/3b1f75eba820764b2147568fc0cc40f3a47919d5.zip
/tmp/geoscience-gpr-workflow/bin/python tests/science/test_near_surface_workflow_gpr.py -v

python3.12 -m venv /tmp/geoscience-mt-workflow
/tmp/geoscience-mt-workflow/bin/python -m pip install -r tests/science/requirements-near-surface-mt.txt
/tmp/geoscience-mt-workflow/bin/python tests/science/test_near_surface_workflow_mt.py -v
```

Use fresh paths and the environment variables above. GPRPy's fixed source is
installed separately because it has no PyPI release. The MT import name is
`mtpy`, but its distribution is `mtpy-v2`; the old `mtpy` package is not a
substitute. These new suites fail on missing dependencies rather than skipping.

The [hydro](HYDRO_WORKFLOW_VALIDATION.md),
[near-surface](NEAR_SURFACE_WORKFLOW_VALIDATION.md) and
[climate](CLIMATE_WORKFLOW_VALIDATION.md) reports include full CLI commands,
fixture licenses, source hashes, scientific assumptions and recorded results.

## Numerical and field evidence

The registry lists 27 suites across 12 environments. The table counts test
methods in the current source tree. Check the workflow run for a particular
commit to see which tests passed.

| Suite | Tests | Main checks |
| --- | ---: | --- |
| `test_io_scripts.py` | 18 | LAS nulls/units/depths and SEG-Y geometry, absolute sample time and file readback |
| `test_seismic_examples.py` | 10 | Sonic units, fluid substitution, synthetic timing and coordinate exports |
| `test_well_log_examples.py` | 9 | QC-to-formation handoff, analytic porosity/saturation, missing intervals and trajectories |
| `test_domain_examples.py` | 30 | Real Bruges/disba APIs, elastic identities, wavelets and analytic dispersion limits |
| `test_model_examples.py` | 8 | GemPy contact plane, independent SimPEG/pyGIMLi branches and VTK grid readback |
| `test_field_data.py` | 10 | Original-source reconstruction of 186 GNSS rows, weighted fit and spatial holdout |
| `test_field_well_logs.py` | 7 | Published log preservation, lasio roundtrip, missing depths, units and held-out interpolation |
| `test_field_seismic_waveform.py` | 7 | Real miniSEED, StationXML response, sampling phase and independent spectral checks |
| `test_field_ert_survey.py` | 7 | Real signed measurements, uncertainty/holdout, rejected simple model and independent synthetic recovery |
| `test_collection_examples.py` | 13 | New library examples, analytic MODFLOW flow and explicit dataset-cache contracts |
| `test_pygmt_examples.py` | 2 | Actual GMT export and coordinate-aware grid sampling |
| Domain-audit suites | 34 | DLIS (11), GIS/DEM (10), structural interpolation (7) and configured PetroPy (6). See [original audit results](DOMAIN_AUDITS.md). |
| `test_core_helpers.py` | 12 | Local data conversion, offline responses, output readback and PyVista rendering |
| `test_model_helpers.py` | 7 | GemPy input, contact and CSV/VTK checks, survey physics, ERT mesh and gridded output |
| `test_numerical_helpers.py` | 7 | Numerical scripts with known solutions and physical constraints |
| `test_geostatspy_examples.py` | 6 | Score transforms, kriging masks, tail bounds and simulation axes |
| `test_pylops_examples.py` | 9 | Operator and solver examples, adjoints, recovery and residuals |
| `test_hydro_workflow.py` | 13 | Published groundwater hindcast, unit conversion, training isolation, stress gaps and saved model/CLI outputs |
| `test_climate_workflow.py` | 14 | NOAA TMAX, independent calendar/area aggregation, spatial holdout leakage checks and NetCDF readback |
| `test_near_surface_workflow_gpr.py` | 9 | Field SEG-Y/GPRPy processing, independent raw MALA and documented time/depth scenarios |
| `test_near_surface_workflow_ert.py` | 8 | Complete field layered-fit output, response/residual reconstruction, held-out target perturbation and synthetic recovery |
| `test_near_surface_workflow_mt.py` | 8 | Field-derived EDI, independent impedance/rotation formulas, missingness, plots and CSV/EDI readback |
| `test_scikit_gstat_examples.py` | 12 | Named Matérn/stable nugget parameters, independent kriging linear system, training-only holdout, missing support, plot/JSON/CSV readback |
| `evals/tests/test_fixture_readback.py` | 3 | Independent agent fixtures read with actual LAS/SEG-Y libraries; no model invocation |

## Earlier runs

The 2026-09-14 Python 3.12 runs passed **81 core, 25 modelling/field, 13 collection
and 2 GMT scientific tests**, plus **3 evaluation-fixture readback tests**, without
skips. The Python 3.11 domain audits passed **31 more scientific tests**. Together
with **61 lightweight tests**, this is **216 automated tests**: 152 scientific,
3 fixture readbacks and 61 lightweight checks. Manual agent tasks are separate.
The **2026-09-15** workflow follow-up passed **52 additional scientific tests**
without skips: 13 hydro, 14 climate, 9 GPR, 8 ERT and 8 MT. At that revision the suite
contained **268 automated tests**: 204 scientific across ten isolated
environments, 3 fixture readbacks and 61 lightweight checks. The lightweight
suite also passed after the workflow changes. CI runs all these suites on the
PR revision; consult the run history below for the commit and result.
Historical Python 3.11 results from merged
[PR #3](https://github.com/SteadfastAsArt/geoscience-skills/pull/3) remain valid for
that revision: 85 scientific tests, 2 fixture tests and 53 lightweight tests.
They are not substituted for tests of the new content or dependency versions.

The **2026-10-25** local SciKit-GStat follow-up passed **12 scientific tests**
with Python 3.12.12 and the new pinned baseline, including execution through
the environment runner without skips. These tests execute the actual Markdown
examples and bundled script. An independent ordinary-kriging linear system
checks both predictions and conditional variance; perturbing held-out values
must leave fitted training parameters, predictions, variance and baseline intact.
Matérn/stable tests distinguish smoothness/shape from a nonzero nugget and inspect
plotted values as well as exported files. This fixes incorrect tuple-return,
scikit-learn cross-validation and positional-parameter examples.

The October run also passed 74 lightweight tests, including the coverage
inventory and runner failure paths. That revision contained 293 tests in
total (216 scientific, 3 fixture readbacks and 74 lightweight). Only the
geostatistics and lightweight suites were rerun locally in October.

## Scope of the evidence

Read [field-data validation](FIELD_DATA_VALIDATION.md) for source licenses,
uncertainty assumptions and the distinction between fitting field observations
and recovering synthetic truth. The real GNSS and ERT diagnostic models are
explicitly inadequate; a regression test passes when it detects that limitation.

The [new collection report](COLLECTION_VALIDATION.md) records the GeoLime license
restriction, RockHound download failure and subsequent workflow execution.
The named hydrology/GPR/ERT/MT/climate paths now execute and reopen outputs;
their reports distinguish observed data from controlled synthetic benchmarks.
This does not establish site-calibrated MODFLOW, field GPR depth with unknown
sampling units, multidimensional/joint inversion, raw MT time-series processing,
arbitrary climate forecasting/regridding or a licensed GeoLime runtime.
Additional operating systems, library versions and scientific tasks require their
own evidence. The [CI workflow](../.github/workflows/test-science.yml) runs these
isolated suites; use its [run history](https://github.com/SteadfastAsArt/geoscience-skills/actions/workflows/test-science.yml)
to identify the tested revision.
