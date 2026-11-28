# -*- coding: utf-8 -*-
"""
test_sim_record.py
==================

Acceptance tests: run one second (100 time steps) of the simulation and write
the 100 rows into one ordered CSV.

Run from the Simulation folder:
    python test_sim_record.py           # tests + writes simulation_trace.csv
    python -m unittest test_sim_record -v
"""

from __future__ import annotations

import csv
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sim_record as sr

HERE = Path(__file__).resolve().parent
ACCEPTANCE_CSV = HERE.parent / "output" / "simulation_trace.csv"
STEPS_ONE_SECOND = 100


def read_csv(path: Path):
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, [dict(row) for row in reader]


class MathLayerTest(unittest.TestCase):
    """A few conventions of the hand written math layer."""

    def test_f32_is_single_precision(self):
        self.assertEqual(sr.f32(1.0), 1.0)
        self.assertEqual(sr.f32(0.5), 0.5)
        self.assertNotEqual(sr.f32(0.01), 0.01)          # 0.01 has no exact single precision form
        self.assertAlmostEqual(sr.f32(0.01), 0.01, places=7)
        self.assertEqual(sr.PHYSICS_STEP_SECONDS, sr.f32(0.01))

    def test_normalize_handles_negative_direction(self):
        for raw in (sr.Vec3(1.0, 1.0, 1.0), sr.Vec3(-1.0, -1.0, -1.0), sr.Vec3(0.0, -3.0, 4.0)):
            unit = sr.normalize(raw)
            length = sr.sqrt(sr._length_squared(unit))
            self.assertAlmostEqual(length, 1.0, places=5)

    def test_newton_sqrt_close_to_reference(self):
        import math
        for value in (2.0, 3.0, 7.5, 100.0, 250.0):
            self.assertAlmostEqual(sr.sqrt(value), math.sqrt(value), places=4)


class PhysicsLayerTest(unittest.TestCase):
    """Time layer and both displacement paths."""

    def test_hundred_ticks_is_one_second(self):
        clock = sr.PhysicsTime()
        for _ in range(STEPS_ONE_SECOND):
            sr.physics_tick(clock)
        self.assertEqual(clock.total_steps, STEPS_ONE_SECOND)
        self.assertAlmostEqual(sr.physics_time_get_seconds(clock), 1.0, places=6)

    def test_transform_movement_matches_engine_formula(self):
        body = sr.Shape(core_pos=sr.Vec3(0.0, 0.0, 0.0))
        delta = sr.transform_movement(body, sr.Speed(2.0, sr.Vec3(1.0, 1.0, 1.0)))
        expected = sr.f32(1.0 * 2.0 * sr.PHYSICS_STEP_SECONDS)
        self.assertAlmostEqual(delta.x, expected, places=7)
        self.assertEqual(delta.x, delta.y)
        self.assertEqual(delta.y, delta.z)

    def test_simulate_movement_needs_positive_mass(self):
        body = sr.Shape(core_pos=sr.Vec3(0.0, 0.0, 0.0))
        before = body.core_pos
        speed_now = sr.Speed(0.0, sr.Vec3(0.0, 0.0, 0.0))
        after = sr.simulate_movement(body, sr.Force(sr.Vec3(1.0, 0.0, 0.0), 1.0),
                                     sr.Mass(0.0), speed_now)
        self.assertEqual(body.core_pos, before)          # zero mass: does not move
        self.assertEqual(after.speed, speed_now.speed)

    def test_collider_reports_type_mismatch(self):
        a = sr.Shape(sr.SHAPE_SPHERE, 1.0, 1.0, 1.0, sr.Vec3(0.0, 0.0, 0.0))
        b = sr.Shape(sr.SHAPE_CUBE, 1.0, 1.0, 1.0, sr.Vec3(0.0, 0.0, 0.0))
        self.assertEqual(sr.sphere_collider(a, b), sr.COLLIDER_ERROR)

    def test_collider_catches_overlap(self):
        a = sr.Shape(sr.SHAPE_SPHERE, 1.0, 1.0, 1.0, sr.Vec3(0.0, 0.0, 0.0))
        b = sr.Shape(sr.SHAPE_SPHERE, 1.0, 1.0, 1.0, sr.Vec3(0.6, 0.0, 0.0))
        c = sr.Shape(sr.SHAPE_SPHERE, 1.0, 1.0, 1.0, sr.Vec3(1.4, 0.0, 0.0))
        self.assertEqual(sr.sphere_collider(a, b), sr.COLLIDER_HIT)
        self.assertEqual(sr.sphere_collider(a, c), sr.COLLIDER_MISS)


class StepRowsTest(unittest.TestCase):
    """The rows of those 100 steps."""

    def setUp(self):
        self.rows = sr.run_steps(STEPS_ONE_SECOND)

    def test_one_second_is_one_hundred_rows(self):
        self.assertEqual(len(self.rows), STEPS_ONE_SECOND)
        self.assertEqual([row["step"] for row in self.rows], list(range(1, STEPS_ONE_SECOND + 1)))

    def test_every_row_carries_all_fields(self):
        for row in self.rows:
            self.assertEqual(set(row), set(sr.FIELDS))

    def test_time_column_is_strictly_increasing(self):
        times = [row["time_s"] for row in self.rows]
        for previous, current in zip(times, times[1:]):
            self.assertLess(previous, current)
        for previous, current in zip(times, times[1:]):
            self.assertAlmostEqual(current - previous, sr.PHYSICS_STEP_SECONDS, places=6)
        self.assertAlmostEqual(times[-1], 1.0, places=6)

    def test_values_are_finite(self):
        for row in self.rows:
            for key in sr.FIELDS:
                value = float(row[key])
                self.assertFalse(value != value, f"step={row['step']} {key} is NaN")
                self.assertLess(abs(value), 1e6, f"step={row['step']} {key} out of range")

    def test_collider_flag_is_boolean(self):
        self.assertTrue(set(row["sphere_hit"] for row in self.rows) <= {0, 1})

    def test_uniform_body_advances_every_step(self):
        deltas = {(row["step_dx"], row["step_dy"], row["step_dz"]) for row in self.rows}
        self.assertEqual(len(deltas), 1)                 # constant speed: identical step delta
        for previous, current in zip(self.rows, self.rows[1:]):
            self.assertGreater(current["pos_x"], previous["pos_x"])

    def test_driven_body_gains_speed_linearly(self):
        """Constant force with implicit Euler: the speed gain per step is constant."""
        speeds = [row["driven_speed"] for row in self.rows]
        self.assertGreater(speeds[0], 0.0)
        gains = [after - before for before, after in zip(speeds, speeds[1:])]
        tolerance = gains[0] * 1e-4        # single precision accumulation jitters around 1e-10
        for gain in gains[1:]:
            self.assertAlmostEqual(gain, gains[0], delta=tolerance)

    def test_collision_window_is_contiguous(self):
        """The hit flag should be one contiguous window: approach, overlap, separate."""
        flags = [row["sphere_hit"] for row in self.rows]
        self.assertEqual(flags[0], 0)                    # no contact at the start
        self.assertEqual(flags[-1], 0)                   # already apart at the end
        self.assertIn(1, flags, "no overlap within one second, scene parameters drifted")
        inside = [index for index, hit in enumerate(flags) if hit == 1]
        self.assertEqual(inside, list(range(inside[0], inside[-1] + 1)))

    def test_distance_dips_then_recovers(self):
        distances = [row["dist_a_b"] for row in self.rows]
        self.assertLess(min(distances), distances[0])
        self.assertGreater(distances[-1], min(distances))


class CsvOutputTest(unittest.TestCase):
    """CSV output: one file, one header, 100 rows, strictly ordered."""

    def test_header_and_row_count(self):
        rows = sr.run_steps(STEPS_ONE_SECOND)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = sr.write_csv(rows, Path(temp_dir) / "trace.csv")
            header, parsed = read_csv(path)
            self.assertEqual(tuple(header), tuple(sr.FIELDS))
            self.assertEqual(len(parsed), STEPS_ONE_SECOND)
            self.assertEqual([int(row["step"]) for row in parsed],
                             list(range(1, STEPS_ONE_SECOND + 1)))

    def test_no_blank_lines_and_square_rows(self):
        rows = sr.run_steps(STEPS_ONE_SECOND)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = sr.write_csv(rows, Path(temp_dir) / "trace.csv")
            text = path.read_text(encoding="utf-8")
            lines = text.splitlines()
            self.assertEqual(len(lines), STEPS_ONE_SECOND + 1)
            self.assertEqual(lines[0], ",".join(sr.FIELDS))
            for line in lines[1:]:
                self.assertTrue(line.strip())
                self.assertEqual(len(line.split(",")), len(sr.FIELDS))

    def test_values_round_trip(self):
        rows = sr.run_steps(STEPS_ONE_SECOND)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = sr.write_csv(rows, Path(temp_dir) / "trace.csv")
            _, parsed = read_csv(path)
            for row, back in zip(rows, parsed):
                for key in sr.FIELDS:
                    self.assertEqual(int(back["step"]), int(row["step"]))
                    self.assertAlmostEqual(float(back[key]), float(row[key]),
                                           delta=max(1e-9, abs(float(row[key])) * 1e-7))

    def test_writer_sorts_rows_by_step(self):
        rows = sr.run_steps(STEPS_ONE_SECOND)
        shuffled = list(rows)
        random.Random(2026).shuffle(shuffled)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = sr.write_csv(shuffled, Path(temp_dir) / "trace.csv")
            _, parsed = read_csv(path)
            self.assertEqual([int(row["step"]) for row in parsed],
                             list(range(1, STEPS_ONE_SECOND + 1)))

    def test_duplicate_step_is_refused(self):
        rows = sr.run_steps(2) + sr.run_steps(1)
        with self.assertRaises(ValueError):
            sr.write_csv(rows, Path(tempfile.gettempdir()) / "should_not_exist.csv")

    def test_acceptance_csv_lands_next_to_the_script(self):
        rows = sr.run_steps(STEPS_ONE_SECOND)
        path = sr.write_csv(rows, ACCEPTANCE_CSV)
        header, parsed = read_csv(path)
        self.assertEqual(len(parsed), STEPS_ONE_SECOND)
        self.assertEqual(len(header), len(sr.FIELDS))
        print(f"\n  {path}")
        print(f"  header {len(header)} columns / data {len(parsed)} rows")
        print(f"  step {parsed[0]['step']}..{parsed[-1]['step']}  "
              f"time {parsed[0]['time_s']}..{parsed[-1]['time_s']} s")
        print(f"  last pos ({parsed[-1]['pos_x']}, {parsed[-1]['pos_y']}, {parsed[-1]['pos_z']})  "
              f"dist {parsed[-1]['dist_a_b']}  hit {parsed[-1]['sphere_hit']}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
