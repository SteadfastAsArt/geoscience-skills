"""Offline command-line regressions for the core helper scripts.

Only the FDSN client is replaced. Inputs, scientific processing and output
readback use the installed libraries, with analytical answers or known bytes.
"""

from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

import lasio
import numpy as np
from obspy import Stream, Trace, UTCDateTime, read
from obspy.core.inventory import Inventory, Network, Station
import pandas as pd
from PIL import Image
import pooch
import pyvista as pv
import xarray as xr

from test_io_scripts import FileFixture


ROOT = Path(__file__).resolve().parents[2]


def run_cli(script, *args):
    """Run the entry point in process, including its real argument parser."""
    path = str(ROOT / script)
    output = io.StringIO()
    with patch.object(sys, "argv", [path, *map(str, args)]), redirect_stdout(output):
        runpy.run_path(path, run_name="__main__")
    return output.getvalue()


class LogTests(FileFixture):
    def write_well(self, name, gamma):
        path = self.directory / f"{name}.las"
        well = lasio.LASFile()
        well.well.WELL.value = name
        well.well.NULL.value = -777.0
        well.append_curve("DEPT", 100.0 + np.arange(len(gamma)) * 0.5, unit="M")
        well.append_curve("GR", np.asarray(gamma, dtype=float), unit="API")
        well.append_curve("RHOB", np.full(len(gamma), 2.5), unit="G/C3")
        well.write(str(path), version=2.0)
        return path

    def test_csv_depth_selection_and_null_policy(self):
        path = self.write_well("A", [20, np.nan, 40])
        csv = path.with_suffix(".csv")
        for flags, expected in [((), np.nan), (("--keep-null",), -777.0)]:
            with self.subTest(flags=flags):
                run_cli("lasio/scripts/las_to_csv.py", path, "--curves", "GR", *flags)
                result = pd.read_csv(csv)
                self.assertEqual(list(result), ["DEPT", "GR"])
                np.testing.assert_allclose(result.DEPT, [100, 100.5, 101])
                np.testing.assert_allclose(result.GR, [20, expected, 40])

    def test_validation_reports_nonmonotonic_depth_and_missing_values(self):
        path = self.las("bad.las", [1, 2, 2, 3], {"GR": [10, np.nan, np.nan, np.nan]})
        output = run_cli("lasio/scripts/validate_las.py", path)
        self.assertIn("version: 2.0", output)
        self.assertIn("n_samples: 4", output)
        self.assertIn("Depth values are not monotonic", output)
        self.assertIn("Curve GR: 75.0% null values", output)

    def test_project_summary_and_sample_statistics(self):
        self.write_well("Alpha", [20, np.nan, 40, 60])
        self.write_well("Beta", [20, 20, 40, 40])
        csv = self.directory / "project.csv"
        output = run_cli("welly/scripts/project_stats.py", self.directory, "--curves", "GR", "-o", csv)
        self.assertIn("n_wells_valid: 2", output)
        self.assertIn("gr_mean_of_means: 35.0000", output)
        stats = pd.read_csv(csv).set_index("name").sort_index()
        self.assertEqual(list(stats.index), ["Alpha", "Beta"])
        np.testing.assert_allclose(stats.depth_stop, [101.5, 101.5])
        np.testing.assert_allclose(stats.gr_mean, [40, 30])
        np.testing.assert_allclose(stats.gr_null_pct, [25, 0])
        self.assertNotIn("rhob_mean", stats)

    def test_well_qc_flags_constant_density_and_invalid_gamma(self):
        path = self.write_well("Alpha", [20, np.nan, np.nan, 305])
        output = run_cli("welly/scripts/well_qc.py", path)
        self.assertIn("Curve GR: 50.0% null values", output)
        self.assertIn("Curve GR: suspicious range (20.0 - 305.0)", output)
        self.assertIn("Curve RHOB: constant value (2.5)", output)
        self.assertRegex(output, r"GR\s+API\s+4\s+50\.0\s+20\s+305")

    def test_striplog_thickness_and_exports(self):
        source = self.directory / "lithology.csv"
        source.write_text("top,base,lithology\n0,5,sandstone\n5,20,shale\n20,25,sandstone\n")
        export = self.directory / "lithology.json"
        image = self.directory / "strip.png"
        output = run_cli("striplog/scripts/create_striplog.py", "--csv", source,
                         "--export", export, "--output", image)
        self.assertIn("sandstone: 10.0 (40.0%)", output)
        self.assertIn("shale: 15.0 (60.0%)", output)
        rows = json.loads(export.read_text())
        self.assertEqual([(row["top"], row["base"], row["lithology"]) for row in rows],
                         [(0, 5, "sandstone"), (5, 20, "shale"), (20, 25, "sandstone")])
        with Image.open(image) as png:
            pixels = np.asarray(png.convert("RGB"))
        self.assertGreater(np.count_nonzero(np.all(pixels == [255, 255, 0], axis=-1)), 100)

    def test_striplog_text_synonyms_csv_and_las_section(self):
        description = "0.0 - 5.5 m: fine sandstone, 5.5-10: sh"
        csv = self.directory / "intervals.csv"
        section = self.directory / "intervals.las"
        for path in (csv, section):
            report = run_cli("striplog/scripts/create_striplog.py", "--text", description, "-e", path)
            self.assertIn("sandstone: 5.5 (55.0%)", report)
            self.assertIn("shale: 4.5 (45.0%)", report)
        intervals = pd.read_csv(csv)
        np.testing.assert_allclose(intervals.Top, [0, 5.5])
        np.testing.assert_allclose(intervals.Base, [5.5, 10])
        self.assertEqual(intervals.Component.str.lower().tolist(), ["sandstone", "shale"])
        data = section.read_text().split("~Lithology_Data | Lithology_Definition", 1)[1]
        self.assertEqual(data.strip().lower().splitlines(), ["0.0,5.5,sandstone", "5.5,10.0,shale"])


class SeismicTests(FileFixture):
    def test_inspect_segy_geometry_time_and_selected_trace(self):
        path = self.segy(records=[(10, 100, 25), (10, 200, 25),
                                  (20, 100, 25), (20, 200, 25)], start=100)
        report = run_cli("segyio/scripts/inspect_segy.py", path, "--headers", 2)
        self.assertRegex(report, r"Time range:\s+100\.0 - 108\.0 ms")
        self.assertRegex(report, r"Inline range:\s+10 - 20")
        self.assertRegex(report, r"Crossline range:\s+100 - 200")
        self.assertRegex(report, r"Mean value:\s+17\b")
        self.assertIn("Trace 2:", report)
        self.assertIn("CDP: 9002", report)
        self.assertIn("INLINE_3D: 20", report)
        self.assertIn("CROSSLINE_3D: 100", report)

    def test_batch_processing_preserves_timing_and_attenuates_high_frequency(self):
        path = self.directory / "trace.mseed"
        output = self.directory / "processed"
        time = np.arange(4000) / 100
        data = np.sin(2 * np.pi * time) + np.sin(2 * np.pi * 15 * time)
        trace = Trace(data, header={"sampling_rate": 100, "starttime": UTCDateTime(2020, 1, 2)})
        trace.write(str(path), format="MSEED")
        report = run_cli("obspy/scripts/batch_process.py", path, "-o", output, "-w", 1,
                         "--filter", "lowpass", "--freq", 4, "--decimate", 2)
        self.assertIn("1 success, 0 errors", report)
        processed = read(str(output / path.name))[0]
        self.assertEqual(processed.stats.starttime, trace.stats.starttime)
        self.assertEqual(processed.stats.sampling_rate, 50)
        self.assertEqual(processed.stats.npts, 2000)
        # Ignore the tapered ends. A 20 s window has 20 bins per Hz.
        middle = processed.data[500:1500]
        amplitude = 2 * np.abs(np.fft.rfft(middle)) / len(middle)
        self.assertAlmostEqual(amplitude[20], 1, delta=0.05)
        self.assertLess(amplitude[300], 0.01)

    def test_offline_earthquake_window_and_saved_waveform(self):
        origin = UTCDateTime(2020, 1, 2)
        station = Station("TEST", latitude=0, longitude=40, elevation=0)
        inventory = Inventory([Network("XX", stations=[station])], source="synthetic")
        # At 40 degrees the script's approximate arrival is 400 s after origin.
        trace = Trace(np.arange(31, dtype=np.int32), header={
            "starttime": origin + 390, "network": "XX", "station": "TEST", "channel": "BHZ",
        })
        with patch("obspy.clients.fdsn.Client", autospec=True) as client:
            service = client.return_value
            service.get_stations.return_value = inventory
            service.get_waveforms.return_value = Stream([trace])
            run_cli("obspy/scripts/fetch_earthquake.py", "--lat", 0, "--lon", 0,
                    "--time", origin, "--mag", 4.5, "--stations", "XX.TEST",
                    "--before-p", 10, "--after-p", 20, "-o", self.directory)
            service.get_waveforms.assert_called_once_with(
                network="XX", station="TEST", channel="BHZ", location="*",
                starttime=origin + 390, endtime=origin + 420)
        saved = read(str(self.directory / "event_M4.5_XX.TEST.mseed"))[0]
        self.assertEqual(saved.id, "XX.TEST..BHZ")
        self.assertEqual(saved.stats.starttime, origin + 390)
        np.testing.assert_array_equal(saved.data, np.arange(31))


class DataProductTests(FileFixture):
    def test_recursive_registry_is_portable_and_loadable(self):
        nested = self.directory / "logs"
        nested.mkdir()
        payload = b"depth,GR\n10,15\n"
        (nested / "well A.csv").write_bytes(payload)
        (nested / "skip.pyc").write_bytes(b"excluded")
        path = self.directory / "registry.txt"
        path.write_text("old registry\n")
        run_cli("pooch/scripts/create_registry.py", self.directory, "-r", "-o", path)
        cache = pooch.create(path=self.directory, base_url="https://example.invalid/")
        cache.load_registry(path)
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(cache.registry, {"logs/well A.csv": f"sha256:{digest}"})

    def test_monthly_outputs_on_latitude_weighted_grid(self):
        path = self.directory / "input.nc"
        out = self.directory / "results"
        dates = pd.date_range("2020-01-01", periods=24, freq="MS")
        # Jan..Dec, a two-degree increase in year two, and six degrees more
        # at 60N. Cosine weights of 1 and 1/2 add two degrees to each month.
        months = np.arange(12)
        values = np.r_[months, months + 2][:, None, None] + np.array([0, 6])[None, :, None]
        ds = xr.Dataset({"tas": (("time", "lat", "lon"), values.astype(float), {"units": "degC"})},
                        coords={"time": dates, "lat": [0, 60], "lon": [15]})
        ds.to_netcdf(path, engine="scipy")
        report = run_cli("xarray/scripts/climate_analysis.py", path, "--var", "tas", "--output", out)
        self.assertIn("Area-weighted time series mean: 8.5000", report)
        climate = xr.load_dataset(out / "tas_climatology.nc").tas_climatology
        np.testing.assert_array_equal(climate.month, months + 1)
        np.testing.assert_allclose(climate.sel(lat=60, lon=15), months + 7)
        cycle = xr.load_dataset(out / "tas_seasonal_cycle.nc").tas_seasonal_cycle
        np.testing.assert_allclose(cycle, months + 3)
        anomalies = xr.load_dataset(out / "tas_anomalies.nc").tas_anomaly
        for product in (climate, cycle, anomalies):
            self.assertEqual(product.attrs["units"], "degC")
        np.testing.assert_array_equal(anomalies.time, dates.values)
        np.testing.assert_allclose(anomalies.isel(time=slice(12)), -1)
        np.testing.assert_allclose(anomalies.isel(time=slice(12, None)), 1)

    def test_surface_scalar_rendering_offscreen(self):
        self.addCleanup(pv.close_all)
        path = self.directory / "surface.vtp"
        output = self.directory / "map.png"
        mesh = pv.Plane(i_resolution=2, j_resolution=2)
        mesh["depth"] = mesh.points[:, 0].copy()
        mesh.save(path)
        report = run_cli("pyvista/scripts/visualize_surface.py", path,
                         "--view", "xy", "--scalars", "depth", "--output", output)
        self.assertIn("Points: 9", report)
        self.assertIn("Cells: 4", report)
        with Image.open(output) as image:
            pixels = np.asarray(image.convert("RGB"))
        # The viridis-mapped plane must show a left-to-right increase in green.
        h, w = pixels.shape[:2]
        self.assertGreater(int(pixels[h // 2, w * 3 // 5, 1]),
                           int(pixels[h // 2, w * 2 // 5, 1]) + 20)


if __name__ == "__main__":
    unittest.main()
