"""Small deterministic physical and numerical checks on seven shipped helpers."""
from pathlib import Path
import runpy
import unittest

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]


def helper(library, filename):
    return runpy.run_path(str(ROOT / library / "scripts" / filename))


class NumericalHelpers(unittest.TestCase):
    def test_acoustic_wave_time_distance_and_boundary(self):
        run = helper("devito", "acoustic_wave.py")["run_acoustic_wave"]
        with self.assertRaisesRegex(ValueError, "stability"):
            run(dx=10, dt=10)
        # First arrivals in the top layer precede edge reflections.
        out = run(nx=81, nz=61, dx=5, nt=190, dt=1, f0=25, save_snapshots=True)
        shot = out["shot_record"]
        self.assertEqual(shot.shape, (190, 81))
        np.testing.assert_array_equal(out["time_axis"], np.arange(190))
        np.testing.assert_array_equal(out["x_axis"], np.arange(81) * 5)
        np.testing.assert_allclose(shot, out["snapshots"][:, :, 2], atol=1e-5)
        np.testing.assert_allclose(shot[:, 20], shot[:, 60], rtol=1e-4, atol=1e-5)
        np.testing.assert_array_equal(shot[:10, 0], 0)
        # The Ricker peak is delayed by 1/f. Allow for the 2D wavelet response.
        peak_ms = np.argmax(np.abs(shot[:140, 60]))
        self.assertAlmostEqual(peak_ms, 40 + 100 / 1.5, delta=12)

    def test_known_reflectors_and_convolution_adjoint(self):
        import pylops
        deconvolve = helper("pylops", "deconvolution.py")["deconvolve"]
        signal = np.zeros(64)
        signal[[8, 20, 50]] = [1, -0.5, 0.25]
        w = np.array([0.1, 1., -0.15])
        trace = np.convolve(signal, w, mode="same")
        op = pylops.signalprocessing.Convolve1D(64, h=w, offset=1)
        np.testing.assert_allclose(op @ signal, trace, atol=1e-12)
        self.assertAlmostEqual(trace @ (op @ signal), (op.H @ trace) @ signal)
        for solver in ("lsqr", "normal", "regularized", "cgls", "fista"):
            with self.subTest(solver=solver):
                recovered, info = deconvolve(trace, w, 1, solver=solver)
                self.assertLess(info["relative_residual"], 0.01)
                np.testing.assert_allclose(recovered, signal, atol=0.005)

    def test_bouguer_sign_and_milligal(self):
        g = helper("harmonica", "gravity_processing.py")
        normal = g["calculate_normal_gravity"](np.array([0., 90.]), np.zeros(2))
        np.testing.assert_allclose(normal, [978032.53, 983218.49], atol=0.05)
        np.testing.assert_allclose(g["calculate_free_air_anomaly"](normal + [5, -2], normal), [5, -2])
        heights = np.array([0., 100., -100.])
        # Infinite slab, density contrast below sea level includes seawater.
        expected = 2 * np.pi * 6.67430e-11 * heights * [2670, 2670, 1630] * 1e5
        np.testing.assert_allclose(g["calculate_bouguer_correction"](heights), expected, rtol=1e-4)

    def test_uplift_only_preserves_boundary(self):
        run = helper("landlab", "erosion_model.py")["run_model"]
        grid, history = run(nrows=6, ncols=7, runtime=30, dt=10, uplift_rate=0.002,
                            k_sp=0, diffusivity=0)
        original = grid.node_y / 1000 + np.random.RandomState(42).rand(42) * 0.1
        change = grid.at_node["topographic__elevation"] - original
        np.testing.assert_allclose(change[grid.core_nodes], 0.06)
        np.testing.assert_allclose(change[grid.boundary_nodes], 0)
        np.testing.assert_allclose(np.diff(history), 0.02)

    def test_plane_angles_in_degrees(self):
        calc = helper("mplstereonet", "structural_analysis.py")["calculate_statistics"]
        result = calc(np.array([89., 90., 91., 90.]), np.array([40., 39., 40., 41.]))
        self.assertAlmostEqual(result["mean_strike"], 90, delta=0.02)
        self.assertAlmostEqual(result["mean_dip"], 40, delta=0.02)
        self.assertGreater(result["eigenvalues"][0], 0.95)
        self.assertAlmostEqual(result["fold_axis_plunge"] + result["girdle_dip"], 90)

    def test_ree_normalization(self):
        import matplotlib.pyplot as plt
        import pyrolite.plot
        from pyrolite.geochem.norm import get_reference_composition
        plot = helper("pyrolite", "geochemistry_plots.py")["plot_ree"]
        reference = "Chondrite_MS95"
        ref = get_reference_composition(reference)
        ref.set_units("ppm")
        frame = ref.comp[["La", "Ce", "Pr", "Nd"]].to_frame().T * 2
        fig = plot(frame, norm_name=reference)
        self.addCleanup(plt.close, fig)
        from matplotlib.collections import LineCollection
        curves = [segment for coll in fig.axes[0].collections if isinstance(coll, LineCollection)
                  for segment in coll.get_segments()]
        self.assertEqual(len(curves), 1)
        np.testing.assert_allclose(curves[0][:, 1], [2.] * 4)

    def test_ordinary_kriging_grid_orientation_and_variance(self):
        k = helper("geostatspy", "kriging_example.py")
        df = pd.DataFrame({"X": [0., 0., 10., 10.], "Y": [0., 10., 0., 10.],
                           "nscore": [-1., 1., -1., 1.]})
        vario = k["fit_variogram_model"](range_maj=20, range_min=20)
        prediction, variance, grid = k["perform_kriging"](df, vario, nx=11, ny=11, ndmax=4, ktype=1)
        self.assertEqual(grid["xsiz"], 1.)
        np.testing.assert_allclose(prediction[[0, -1], 0], [1., -1.], atol=1e-6)
        np.testing.assert_allclose(variance[[0, -1], 0], 0, atol=1e-6)
        self.assertAlmostEqual(prediction[5, 5], 0, delta=1e-6)
        self.assertGreater(variance[5, 5], 0)
        self.assertTrue(np.all(variance >= -1e-6))
        scores = np.array([-1., 0., 1.])
        out = k["back_transform"](scores, np.array([2., 4., 8.]), scores, 1., 9.)
        np.testing.assert_allclose(out, [2, 4, 8])


if __name__ == "__main__":
    unittest.main()
