# -*- coding: utf-8 -*-
"""
test_run_trace.py
=================

Acceptance tests: C runs 1 second (100 steps), Python receives one row per step
and writes them into a single wide CSV.

Run from the python folder:
    python test_run_trace.py

The three assertions that matter most:
  1. Layout: 100 steps -> 100 rows, 18 columns, every metric on every row;
  2. Order: steps strictly ascending, one header, no blank lines;
  3. Cross check: compare value by value against the pure Python mirror.
"""

from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_trace as rt
import sim_record as sr

HERE = Path(__file__).resolve().parent
STEPS_ONE_SECOND = 100

EXPECTED_METRICS = (
    "body1.pos_x", "body1.pos_y", "body1.pos_z",
    "body1.dir_x", "body1.dir_y", "body1.dir_z", "body1.speed",
    "body1.step_dx", "body1.step_dy", "body1.step_dz",
    "pair.dist", "pair.hit",
    "body2.pos_x", "body2.pos_y", "body2.pos_z", "body2.speed",
)

HEADER = rt.BASE_FIELDS + EXPECTED_METRICS

# Definition gap between the two sides: body2 speed on the C side is rebuilt from
# the per step displacement (which carries the length error of the Normalize
# output), while the mirror uses the analytic value. That is a 1e-4 gap, and the
# position drifts by the same order.
TOL_POS = 5e-4
TOL_SPEED = 1e-5


def read_csv(path: Path):
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, [dict(row) for row in reader]


class DllTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rt.ensure_dll(quiet=True)
        cls.engine = rt.EngineTrace()

    def test_metric_table_comes_from_c(self):
        names = tuple(self.engine.names[i] for i in range(self.engine.metric_count))
        self.assertEqual(names, EXPECTED_METRICS)
        self.assertEqual(len(set(names)), len(names))

    def test_unknown_index_has_no_name(self):
        self.assertEqual(self.engine.names.get(999, ""), "")

    def test_zero_steps_is_a_no_op(self):
        rows, ran = self.engine.run(0)
        self.assertEqual(rows, [])
        self.assertEqual(ran, 0)


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rt.ensure_dll(quiet=True)
        cls.rows, cls.ran, cls.path = rt.run_and_write(
            STEPS_ONE_SECOND, rt.DEFAULT_CSV)

    def test_one_second_is_one_hundred_steps(self):
        self.assertEqual(self.ran, STEPS_ONE_SECOND)
        self.assertEqual([int(row["step"]) for row in self.rows],
                         list(range(1, STEPS_ONE_SECOND + 1)))

    def test_every_step_carries_every_metric(self):
        self.assertEqual(len(self.rows), STEPS_ONE_SECOND)
        for row in self.rows:
            self.assertEqual(tuple(row), HEADER, "step={} has wrong columns".format(row["step"]))

    def test_rows_are_ordered_by_step(self):
        keys = [int(row["step"]) for row in self.rows]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))

    def test_time_column_is_strictly_increasing(self):
        times = [float(row["time_s"]) for row in self.rows]
        for previous, current in zip(times, times[1:]):
            self.assertLess(previous, current)
            self.assertAlmostEqual(current - previous, sr.PHYSICS_STEP_SECONDS, places=6)
        self.assertAlmostEqual(times[-1], 1.0, places=6)

    def test_values_are_finite(self):
        for row in self.rows:
            for name in EXPECTED_METRICS:
                value = float(row[name])
                self.assertFalse(value != value, "step={} {} is NaN".format(row["step"], name))
                self.assertLess(abs(value), 1e6, "step={} {} out of range".format(row["step"], name))

    def test_deterministic_between_runs(self):
        again, _ = rt.EngineTrace().run(STEPS_ONE_SECOND)
        self.assertEqual(again, self.rows)


class CsvOutputTest(unittest.TestCase):
    def test_header_and_square_rows(self):
        rows, _, _ = rt.run_and_write(STEPS_ONE_SECOND, rt.DEFAULT_CSV)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = rt.write_csv(rows, Path(temp_dir) / "trace.csv", HEADER)
            header, parsed = read_csv(path)
            self.assertEqual(tuple(header), HEADER)
            self.assertEqual(len(parsed), STEPS_ONE_SECOND)

            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), len(parsed) + 1)
            self.assertEqual(lines[0], ",".join(HEADER))
            for line in lines[1:]:
                self.assertTrue(line.strip())
                self.assertEqual(len(line.split(",")), len(HEADER))

    def test_stream_mode_writes_the_same_content(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            rows = rt.run_and_write(STEPS_ONE_SECOND, Path(temp_dir) / "a.csv")[0]
            atomic = rt.write_csv(rows, Path(temp_dir) / "a.csv", HEADER)
            _, _, streamed = rt.run_and_write(
                STEPS_ONE_SECOND, Path(temp_dir) / "b.csv", stream=True)
            self.assertEqual(atomic.read_text(encoding="utf-8"),
                             streamed.read_text(encoding="utf-8"))

    def test_duplicate_step_is_refused(self):
        rows, _, _ = rt.run_and_write(STEPS_ONE_SECOND, rt.DEFAULT_CSV)
        with self.assertRaises(ValueError):
            rt.write_csv(rows + rows[:1],
                         Path(tempfile.gettempdir()) / "should_not_exist.csv", HEADER)


class MirrorCrossCheckTest(unittest.TestCase):
    """C engine vs pure Python mirror: same scene, same parameters, value by value."""

    @classmethod
    def setUpClass(cls):
        rt.ensure_dll(quiet=True)
        rows, _, _ = rt.run_and_write(STEPS_ONE_SECOND, rt.DEFAULT_CSV)
        cls.engine_rows = {int(row["step"]): row for row in rows}
        cls.mirror_rows = sr.run_steps(STEPS_ONE_SECOND)

    def test_body1_matches_exactly(self):
        for mirror in self.mirror_rows:
            step = mirror["step"]
            for name in ("pos_x", "pos_y", "pos_z", "step_dx", "step_dy", "step_dz"):
                self.assertEqual(float(self.engine_rows[step]["body1." + name]),
                                 float(mirror[name]))

    def test_collider_flag_matches_exactly(self):
        for mirror in self.mirror_rows:
            self.assertEqual(float(self.engine_rows[mirror["step"]]["pair.hit"]),
                             float(mirror["sphere_hit"]))

    def test_body2_tracks_mirror_within_tolerance(self):
        for mirror in self.mirror_rows:
            step = mirror["step"]
            for name, key in (("pos_x", "driven_x"), ("pos_y", "driven_y"), ("pos_z", "driven_z")):
                self.assertAlmostEqual(float(self.engine_rows[step]["body2." + name]),
                                       float(mirror[key]), delta=TOL_POS)
            self.assertAlmostEqual(float(self.engine_rows[step]["body2.speed"]),
                                   float(mirror["driven_speed"]), delta=TOL_SPEED)

    def test_distance_tracks_mirror_within_tolerance(self):
        for mirror in self.mirror_rows:
            self.assertAlmostEqual(float(self.engine_rows[mirror["step"]]["pair.dist"]),
                                   float(mirror["dist_a_b"]), delta=TOL_POS)


class EventTest(unittest.TestCase):
    """One second should contain a single catch up -> overlap -> pass through event."""

    @classmethod
    def setUpClass(cls):
        rt.ensure_dll(quiet=True)
        rows, _, _ = rt.run_and_write(STEPS_ONE_SECOND, rt.DEFAULT_CSV)
        cls.dist = [float(row["pair.dist"]) for row in rows]
        cls.hit = [int(float(row["pair.hit"])) for row in rows]

    def test_distance_dips_then_recovers(self):
        self.assertLess(min(self.dist), self.dist[0])
        self.assertGreater(self.dist[-1], min(self.dist))

    def test_collision_window_is_contiguous(self):
        self.assertEqual(self.hit[0], 0)
        self.assertEqual(self.hit[-1], 0)
        self.assertIn(1, self.hit)
        inside = [index for index, flag in enumerate(self.hit) if flag == 1]
        self.assertEqual(inside, list(range(inside[0], inside[-1] + 1)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
