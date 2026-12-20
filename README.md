# Geoscience Skills

[![Validate Skills](https://github.com/SteadfastAsArt/geoscience-skills/actions/workflows/validate-skills.yml/badge.svg?branch=main)](https://github.com/SteadfastAsArt/geoscience-skills/actions/workflows/validate-skills.yml)
[![Scientific Examples](https://github.com/SteadfastAsArt/geoscience-skills/actions/workflows/test-science.yml/badge.svg?branch=main)](https://github.com/SteadfastAsArt/geoscience-skills/actions/workflows/test-science.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**48 [Agent Skills](https://agentskills.io/specification) for geoscience in Python.**
Use a coding agent to inspect seismic traces, check well logs, build a geological
model or compare modelled groundwater levels with held-out observations. The skills
explain which inputs to check, how to preserve units and coordinates, and how
to verify the output.

[39 domain skills](SKILLS.md#domain-skills) · [8 workflows](SKILLS.md#workflows) ·
[Skill router](using-geoscience-skills/SKILL.md) · [Agent compatibility](docs/COMPATIBILITY.md) ·
[Validation matrix](docs/VALIDATION_MATRIX.md)

## Quick start

Run the [skills CLI](https://github.com/vercel-labs/skills) in your project
with Node.js, npm and Git installed. Choose the skills and coding agent you use.

```bash
npx skills add SteadfastAsArt/geoscience-skills --full-depth
```

Keep `--full-depth` to include workflows under `workflows/`. Add `--list` to
preview the catalog. Each skill includes a `SKILL.md` guide and may include
scripts and references. Install any companion skills and Python packages
separately.

### Try a well log

To start with just [lasio](lasio/SKILL.md) in Codex, run the following in
your project with a Python virtual environment active. For Claude Code,
replace `codex` with `claude-code`.

```bash
npx skills add SteadfastAsArt/geoscience-skills --full-depth --skill lasio --agent codex
python -m pip install lasio numpy pandas
```

Save the [synthetic well log](examples/well.las) as `well.las` in your project.
Start a new agent session in that directory and ask it to inspect the file.

> Use lasio to check well.las. Report the depth range and units, list any
> repeated depths, and count missing values in each curve. Keep the original
> rows and leave the file unchanged.

You should see **8 rows** from **1500 to 1503 m**. Two measurements share
the depth **1501.5 m** and have different values. The `-999.25` null marker
appears twice in `GR` and once in `RHOB`.

See the [installation guide](docs/COMPATIBILITY.md) for other agents, local
checkouts, manual installation and updates.

## Choose a skill

| What you want to do | Where to start |
| --- | --- |
| Read or edit individual SEG-Y traces and headers | [segyio](segyio/SKILL.md) |
| Work with a labelled seismic volume using xarray and Dask | [segysak](segysak/SKILL.md) |
| Take LAS or DLIS curves through quality control to porosity and water saturation | [well-log-evaluation](workflows/well-log-evaluation/SKILL.md) |
| Build a 3D model from contacts and orientations, then check exported sections | [geological-modelling](workflows/geological-modelling/SKILL.md) |
| Check kriging predictions and variance on withheld locations | [scikit-gstat](scikit-gstat/SKILL.md) |
| Transform samples to normal scores and simulate spatial realizations | [geostatspy](geostatspy/SKILL.md) |
| Fit groundwater levels to rainfall and evaporation, then test on later dates | [hydrogeological-analysis](workflows/hydrogeological-analysis/SKILL.md) |
| Compute anomalies using a fixed climate reference period | [climate-analysis](workflows/climate-analysis/SKILL.md) |

[Browse all 48 skills by task](SKILLS.md) or ask the
[router](using-geoscience-skills/SKILL.md) to choose based on your files,
their units and the output you need. Workflows can run in one agent session.
[Review roles](SKILLS.md#discovery-and-optional-review-roles) and
[Claude Code shortcuts](docs/COMPATIBILITY.md#optional-claude-code-integrations)
are optional.

## Verification results

| Check | Scope |
| --- | --- |
| [Installation](docs/COMPATIBILITY.md#verification-scope) | Both tested CLI versions installed all 48 skills and their resources for nine targets. CI checks Linux and Windows. |
| [Scientific examples](docs/SCIENTIFIC_TESTING.md) | Linux CI runs 27 suites across 12 isolated environments. All 39 bundled scripts have execution tests. The [matrix](docs/VALIDATION_MATRIX.md) identifies the specific examples and branches covered. |
| [Agent evaluations](docs/AGENT_EVALUATIONS.md) | Three recorded Codex runs passed LAS quality control, SEG-Y subsetting and formation evaluation on earlier revisions. The 22 English and Chinese routing prompts and paired controls still need live runs. |

See how the tests handle [field observations](docs/FIELD_DATA_VALIDATION.md),
[groundwater time series](docs/HYDRO_WORKFLOW_VALIDATION.md),
[near-surface surveys](docs/NEAR_SURFACE_WORKFLOW_VALIDATION.md) and
[climate records](docs/CLIMATE_WORKFLOW_VALIDATION.md). Each report describes
the data source, assumptions and limits of the results.

## Contributing

Start with the [contribution guide](CONTRIBUTING.md) and [skill template](docs/SKILL_TEMPLATE.md).
The [roadmap](docs/ROADMAP.md) lists open validation work. For library upgrades,
check the [dependency notes](docs/DEPENDENCY_MAINTENANCE.md).

Explore more tools in [Software Underground](https://softwareunderground.org/)'s
[Awesome Open Geoscience](https://github.com/softwareunderground/awesome-open-geoscience)
directory.

## License and data

The project uses the [MIT License](LICENSE). The quick-start well is synthetic.
Third-party data retain their own licenses and attribution.

- [Alps GNSS](tests/fixtures/field/alps_gps/ATTRIBUTION.md), [well logs](tests/fixtures/field/well_logs/ATTRIBUTION.md), [earthquake waveform](tests/fixtures/field/seismic_waveform/ATTRIBUTION.md) and [electrical resistivity survey](tests/fixtures/field/ert_survey/ATTRIBUTION.md)
- [Groundwater](tests/fixtures/workflows/hydro/README.md), [climate](tests/fixtures/workflows/climate/ATTRIBUTION.md), [ground-penetrating radar](tests/fixtures/workflows/near_surface/gpr/ATTRIBUTION.md) and [magnetotelluric data](tests/fixtures/workflows/near_surface/mt/ATTRIBUTION.md)
