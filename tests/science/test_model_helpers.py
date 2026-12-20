"""Exercise bundled modelling helpers on small, offline inputs."""

from contextlib import chdir
from pathlib import Path
import pickle
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import pyvista as pv
import xarray as xr
from pygimli.physics import ert

from test_model_examples import GEOLOGY, ROOT, example


class ModelHelperTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(self.folder))

    def test_gempy_export_preserves_lithology_at_world_centres(self):
        export = runpy.run_path(str(ROOT / "gempy/scripts/export_model.py"))
        work = {}
        exec(example(GEOLOGY, "gempy-model"), work)
        model, sol = work["geo_model"], work["sol"]
        centres = model.grid.regular_grid.values
        for target in ("model.vtr", "model.vti"):
            grid = pv.read(export["export_to_vtk"](model, sol, target))
            cell = grid.find_containing_cell(centres)
            self.assertTrue(np.all(cell >= 0))
            np.testing.assert_allclose(grid.cell_centers().points[cell], centres)
            np.testing.assert_array_equal(grid.cell_data["lithology"][cell], sol.raw_arrays.lith_block)

    def test_gempy_skill_contact_and_section_examples(self):
        skill = ROOT / "gempy"
        Path("scripts").mkdir()
        shutil.copyfile(skill / "scripts/export_model.py", "scripts/export_model.py")
        context = {}
        for name in ("gempy-contact", "gempy-sections"):
            exec(example(skill / "SKILL.md", name), context)
        self.assertEqual(len(context["slices"]), 9)
        np.testing.assert_allclose(context["section"].iloc[0][["Y", "Z"]], [2010., -288.])

    def test_gempy_csv_slices_match_dense_grid_coordinates_and_lithology(self):
        export = runpy.run_path(str(ROOT / "gempy/scripts/export_model.py"))
        work = {}
        exec(example(GEOLOGY, "gempy-model"), work)
        model, sol = work["geo_model"], work["sol"]
        # Exercise the documented model-only input with the installed GemPy API.
        Path("model.pkl").write_bytes(pickle.dumps(model))
        with patch.object(sys, "argv", ["export_model.py", "model.pkl", "--format", "csv",
                                        "--output", "slices"]):
            export["main"]()
        centres = model.grid.regular_grid.values
        lithology = sol.raw_arrays.lith_block
        self.assertEqual(len(list(Path("slices").glob("*.csv"))), 9)
        for axis, key in enumerate("xyz"):
            positions = np.unique(centres[:, axis])
            columns = [name for name in "XYZ" if name != key.upper()]
            for i in (0, len(positions) // 2, len(positions) - 1):
                with self.subTest(axis=key, index=i):
                    table = pd.read_csv(f"slices/slice_{key}_{i}.csv")
                    self.assertEqual(list(table.columns), columns + ["lithology"])
                    rows = centres[:, axis] == positions[i]
                    np.testing.assert_allclose(table[columns], np.delete(centres[rows], axis, axis=1))
                    np.testing.assert_array_equal(table.lithology, lithology[rows])

    def test_gempy_input_coordinates_and_surface_consistency(self):
        validate = runpy.run_path(str(ROOT / "gempy/scripts/validate_input.py"))
        Path("points.csv").write_text("X,Y,Z,surface\n1,2,3,sand\n4,5,6,sand\n")
        Path("poles.csv").write_text("X,Y,Z,surface,Gx,Gy,Gz\n1,2,3,shale,0,0,1\n")
        points = validate["validate_surface_points"]("points.csv")
        poles = validate["validate_orientations"]("poles.csv")
        self.assertTrue(points["valid"] and poles["valid"])
        self.assertEqual(points["info"]["z_range"], [3, 6])
        warnings = validate["check_data_consistency"](points, poles, [0, 5, 0, 5, 0, 5])["warnings"]
        self.assertEqual(len(warnings), 3)  # missing sand, unknown shale and Z outside bounds
        Path("points.csv").write_text("X,Y,Z,surface\n1,2,,sand\n")
        self.assertFalse(validate["validate_surface_points"]("points.csv")["valid"])

    def test_simpeg_halfspace_voltage_scales_with_resistivity(self):
        dc = runpy.run_path(str(ROOT / "simpeg/scripts/dc_inversion.py"))
        mesh = dc["create_mesh"](35., 5.)
        survey = dc["create_dipole_dipole_survey"](8, 5.)
        self.assertEqual(survey.nD, 15)
        self.assertAlmostEqual(mesh.nodes_y[-1], 0.)
        self.assertAlmostEqual(mesh.h[1][-1], 2.5)
        low, high = [dc["run_forward"](mesh, survey, np.full(mesh.nC, rho), noise_pct=0)
                     for rho in (50., 100.)]
        self.assertTrue(np.all(np.isfinite(low.dobs) & (low.dobs < 0)))
        np.testing.assert_allclose(high.dobs, 2 * low.dobs, rtol=1e-5)

    def test_pygimli_filters_invalid_resistivities_and_builds_mesh(self):
        script = runpy.run_path(str(ROOT / "pygimli/scripts/ert_inversion.py"))
        data = ert.createData(elecs=np.arange(8) * 5., schemeName="dd")
        rho = np.arange(data.size()) + 100.
        rho[:2] = [-1., 0.]
        data["rhoa"] = rho
        data.save("survey.dat")
        good = script["load_and_validate"]("survey.dat")
        np.testing.assert_allclose(good["rhoa"], rho[2:])
        mesh = script["create_mesh"](good)
        self.assertGreater(mesh.cellCount(), 0)
        self.assertLess(mesh.ymin(), -10.)

    def test_verde_linear_interpolation_reproduces_an_affine_plane(self):
        verde = runpy.run_path(str(ROOT / "verde/scripts/grid_data.py"))
        Path("points.csv").write_text("x,y,z\n0,0,1\n2,0,5\n0,1,4\n2,1,8\n1,1,\n")
        xy, z = verde["load_data"]("points.csv", "x", "y", "z")
        self.assertEqual(z.size, 4)
        grid = verde["grid_data"](xy, z, spacing=0.5, gridder_type="linear")
        x, y = np.meshgrid(np.arange(5) / 2., np.arange(3) / 2.)
        np.testing.assert_allclose(grid["values"], 1 + 2 * x + 3 * y)
        with patch.object(sys, "argv", ["grid_data.py", "points.csv", "grid.nc", "--gridder", "linear",
                                        "--project", "--spacing", "55000", "--mask", "90000",
                                        "--lon-col", "x", "--lat-col", "y", "--value-col", "z"]):
            verde["main"]()
        with xr.open_dataset("grid.nc") as projected:
            self.assertEqual(projected.easting.units, "m")
            np.testing.assert_allclose(projected.easting[-1], 222630, atol=20)
            np.testing.assert_allclose(projected["values"][::2, ::4], [[1, 5], [4, 8]])
            self.assertTrue(np.isnan(projected["values"][1, 2]))


if __name__ == "__main__":
    unittest.main()
