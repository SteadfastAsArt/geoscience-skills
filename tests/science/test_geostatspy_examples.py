"""Run the documented GeostatsPy transforms, 2D kriging and SGSIM examples."""
from contextlib import chdir
from pathlib import Path
import re
import unittest

import numpy as np
import pandas as pd
from scipy.special import ndtr, ndtri


SKILL = Path(__file__).resolve().parents[2] / "geostatspy"
PROGRAMS = SKILL / "references/gslib_programs.md"
SIMULATION = SKILL / "references/simulation_methods.md"


def execute(path, ns, heading=None):
    text = path.read_text(encoding="utf-8")
    if heading:
        text = text.split(f"### {heading}\n", 1)[1].split("\n##", 1)[0]
    blocks = re.findall(r"^```python\n(.*?)^```", text, re.M | re.S)
    if not blocks:
        raise AssertionError(f"Missing Python example in {path} {heading}")
    with chdir(SKILL):
        for block in blocks:
            exec(compile(block, str(path), "exec"), ns)


class GeostatsPyExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = {}
        execute(SKILL / "SKILL.md", cls.ns)

    def test_entrypoint_scores_round_trip_ties_minimum_and_missing_row(self):
        ns = self.ns
        # Midpoints of empirical CDF jumps for six equally weighted samples.
        np.testing.assert_allclose(ns["tnspor"], ndtri(np.array([.5, 2, 3.5, 4.5, 5.5]) / 6), atol=1e-6)
        np.testing.assert_allclose(ns["original"], [.23, .12, .16, .18, .25, .16, np.nan])
        self.assertEqual(len(ns["df"]), 6)

    def test_kriging_preserves_sample_values_and_high_y_first(self):
        grid, var = self.ns["porosity_grid"], self.ns["var"]
        self.assertEqual(grid.shape, (4, 5))
        np.testing.assert_allclose(grid[[0, 0, -1, -1], [0, -1, 0, -1]], [.16, .18, .23, .12])
        np.testing.assert_allclose(var[[0, 0, -1, -1], [0, -1, 0, -1]], 0, atol=1e-6)
        self.assertGreater(var[1, 2], 0)

    def test_reference_first_interval_and_probability_linear_tails(self):
        ns = dict(self.ns, samples=self.ns["samples"].copy())
        execute(PROGRAMS, ns, "NSCORE - Normal Score Transform")
        execute(PROGRAMS, ns, "BACKTR - Back Transform")
        z = ndtri(5.5 / 6)
        fraction = ndtr(-z - .5) / ndtr(-z)
        expected = [[.12, .14, np.nan], [np.nan, .35 - .10 * fraction, .12 * fraction]]
        np.testing.assert_allclose(ns["original_grid"], expected, atol=1e-6)

    def test_masks_and_unestimated_cells_survive_ensemble_statistics(self):
        ns = dict(self.ns)
        scores = np.ma.array([[[0., -99., np.nan]], [[0., 0., np.inf]]],
                             mask=[[[True, False, False]], [[False, False, False]]])
        ns["simulations"] = ns["back_transform"](
            scores, ns["tvpor"], ns["tnspor"], 0., .35, unestimated=-99.)
        execute(SIMULATION, ns, "Ensemble Statistics")
        np.testing.assert_array_equal(ns["count"], [[1, 1, 0]])
        for key in ("e_type", "std_map", "p50", "prob_high"):
            self.assertTrue(np.isnan(ns[key]).all())

    def test_simulation_retains_realization_axis_and_changes_between_draws(self):
        ns = dict(self.ns)
        for heading in ("Basic SGSIM", "Generating Ensemble", "Ensemble Statistics"):
            execute(SIMULATION, ns, heading)
        sims = ns["simulations"]
        self.assertEqual(sims.shape, (3, 4, 5))
        self.assertEqual(ns["sim_original"].shape, (1, 4, 5))
        np.testing.assert_allclose(sims[:1], ns["sim_original"])
        self.assertFalse(np.allclose(sims[0], sims[1]))
        self.assertTrue(((sims >= 0.) & (sims <= .35)).all())
        np.testing.assert_allclose(ns["e_type"], sum(sims) / 3)

    def test_unsupported_tables_and_tail_bounds_fail(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            self.ns["helpers"]["normal_score_transform"](
                pd.DataFrame({"v": [1., 1., np.nan, 2.]}), "v")
        with self.assertRaisesRegex(ValueError, "bounds"):
            self.ns["back_transform"]([0.], self.ns["tvpor"], self.ns["tnspor"], 0., .20)


if __name__ == "__main__":
    unittest.main()
