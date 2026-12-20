"""Execute PyLops Markdown examples on CPU and check independent solutions."""

from pathlib import Path
import re
import unittest

import matplotlib.pyplot as plt
import numpy as np


SKILL = Path(__file__).resolve().parents[2] / "pylops"


def examples(relative):
    """Follow each document's instructions to run its Python blocks in order."""
    path = SKILL / relative
    text = path.read_text(encoding="utf-8")
    blocks = re.findall(r"^```python\n(.*?)^```", text, re.M | re.S)
    if not blocks:
        raise AssertionError(f"No Python examples in {path}")
    namespace = {}
    for index, source in enumerate(blocks, 1):
        exec(compile(source, f"{path}:block{index}", "exec"), namespace)
    return namespace


def smooth_reference(matrix, data, eps):
    """Dense augmented least squares with unit-spaced interior second differences."""
    second = np.diff(np.eye(matrix.shape[1]), n=2, axis=0)
    stacked = np.vstack((matrix, eps * second))
    target = np.concatenate((data, np.zeros(len(second))))
    return np.linalg.lstsq(stacked, target, rcond=None)[0]


class SkillExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = examples("SKILL.md")

    def test_forward_adjoint_and_diagonal_recovery(self):
        ns = self.skill
        diagonal = np.linspace(1, 2, ns["n"])
        np.testing.assert_allclose(ns["y"], diagonal * ns["x"])
        np.testing.assert_allclose(ns["x_adj"], diagonal**2 * ns["x"])
        for name in ("x_est", "x_normal", "x_lsqr", "x_cgls"):
            with self.subTest(name=name):
                np.testing.assert_allclose(ns[name], ns["x"], atol=1e-8)
        expected = smooth_reference(np.diag(diagonal), ns["y"], 0.1)
        np.testing.assert_allclose(ns["x_smooth"], expected, atol=1e-8)
        shrink = np.maximum(np.abs(ns["x"]) - 0.05 / diagonal**2, 0)
        np.testing.assert_allclose(ns["x_l1"], np.sign(ns["x"]) * shrink, atol=1e-7)

    def test_convolution_adjoint_and_regularized_deconvolution(self):
        ns = self.skill
        matrix = np.column_stack([np.convolve(x, ns["wavelet"], "same") for x in np.eye(ns["n"])])
        trace = matrix @ ns["reflectivity"]
        np.testing.assert_allclose(ns["seismic"], trace, atol=1e-12)
        np.testing.assert_allclose(ns["correlation"], matrix.T @ trace, atol=1e-12)
        # The band-limited inverse need not reproduce individual spikes exactly.
        expected = smooth_reference(matrix, trace, 0.01)
        np.testing.assert_allclose(ns["reflectivity_est"], expected, atol=1e-7)
        self.assertLess(ns["residual"], 0.01 * np.linalg.norm(trace))

    def test_image_tv_denoising_preserves_the_step(self):
        ns = self.skill
        recovered = ns["x_tv"]
        self.assertLess(np.linalg.norm(recovered - ns["clean"]),
                        np.linalg.norm(ns["image"] - ns["clean"]))
        self.assertGreater(recovered[:, 4:].mean() - recovered[:, :4].mean(), 0.9)


class SolverExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(plt.close, "all")
        cls.s = examples("references/solvers.md")

    def test_iterative_recovery_and_convergence(self):
        s = self.s
        for name in ("x_normal", "x_lsqr", "x_cgls", "x_cg", "x_pre", "x_monitored",
                     "x_warm", "x_tight"):
            with self.subTest(name=name):
                np.testing.assert_allclose(s[name], s["truth"], atol=1e-10)
        self.assertEqual(s["info"], 0)
        self.assertEqual(s["istop"], 1)
        self.assertEqual(s["itn_pre"], 1)
        self.assertEqual(len(s["costs"]), s["itn"])
        np.testing.assert_allclose(s["costs"], s["cost_lsqr"][1:], atol=1e-12)
        self.assertLess(s["costs"][-1], 1e-10)

    def test_normal_equations_and_augmented_solve_match_dense_solution(self):
        s = self.s
        expected = smooth_reference(np.diag(s["diagonal"]), s["y"], 0.1)
        self.assertEqual(s["info_reg"], 0)
        self.assertEqual(s["stop_reg"], 2)
        for name in ("x_normal_reg", "x_reg"):
            np.testing.assert_allclose(s[name], expected, atol=1e-8)

    def test_sparse_solutions_and_greedy_support(self):
        s = self.s
        # Minimizing (d*x-y)^2 + eps*abs(x) shrinks each coefficient by eps/(2*d^2).
        shrink = np.maximum(np.abs(s["truth"]) - 0.05 / s["diagonal"]**2, 0)
        for name in ("x_ista", "x_fista"):
            np.testing.assert_allclose(s[name], np.sign(s["truth"]) * shrink, atol=1e-7)
        np.testing.assert_allclose(s["x_omp"], s["truth"], atol=1e-10)
        self.assertEqual(s["itn_omp"], np.count_nonzero(s["truth"]))

    def test_tv_cost_and_total_variation(self):
        s = self.s
        self.assertEqual(len(s["cost_tv"]), s["itn_tv"])
        self.assertLess(s["cost_tv"][-1], s["cost_tv"][0])
        self.assertLess(np.abs(np.diff(s["x_tv"])).sum(), np.abs(np.diff(s["truth"])).sum())
        self.assertLess(np.linalg.norm(s["diagonal"] * s["x_tv"] - s["y"]), 0.05)

    def test_gaussian_map_and_l_curve(self):
        s = self.s
        d = s["diagonal"]
        expected = d * s["y"] / (d**2 + (0.1 / 0.5)**2)
        np.testing.assert_allclose(s["x_map"], expected, atol=1e-9)
        self.assertTrue(np.all(np.diff(s["residuals"]) > 0))
        self.assertTrue(np.all(np.diff(s["reg_norms"]) < 0))


class OperatorExamples(unittest.TestCase):
    def test_sampling_transform_and_prestack_model(self):
        ns = examples("references/operators.md")
        expected = np.zeros(ns["n"])
        expected[ns["indices"]] = ns["x"][ns["indices"]]
        np.testing.assert_array_equal(ns["x_adj"], expected)
        self.assertEqual(ns["F1"].shape, (128, 128))
        self.assertEqual(ns["radon"].shape, (21 * 250, 100 * 250))
        # A pure log-Vp step contributes 0.5 / cos(theta)^2 times its centered derivative.
        vp = ns["model"][:, 0]
        trace = np.convolve(np.gradient(vp), ns["wavelet"], mode="same")
        weight = 0.5 / np.cos(np.deg2rad(ns["theta"]))**2
        np.testing.assert_allclose(ns["seismic"], np.outer(trace, weight), atol=1e-12)


if __name__ == "__main__":
    unittest.main()
