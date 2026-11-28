# -*- coding: utf-8 -*-
"""
sim_record.py
=============

Run our own simulation end to end and write each step's state into one CSV,
in a fixed field order.

Coverage (one to one with the C side)
-------------------------------------
    Math.c        sqrt (Newton iterations) / abs / Normalize / add_vector /
                  Numerical_Vector / pp_distance
    Physics.c     Physics_Tick / PhysicsTime_GetSeconds / apply_force /
                  Transform_Movement / Simulate_Movement / Sphere_Collider
    Simulation.c  body 1 (constant speed, direction {1,1,1}) and body 2 stepping

Two conventions
---------------
1. Single precision: the C hot path is float, so every intermediate value passes
   through f32() before it lands anywhere, re-rounded to IEEE-754 single. Every
   number in the table therefore carries the same rounding as the float inside
   the engine, not Python's default double result.
2. Position accumulation: in C, Transform_Movement returns the step displacement
   and Simulate_Movement advances the position itself. The same split is kept
   here -- the return value of Transform_Movement is accumulated by the step
   loop, Simulate_Movement updates in place -- so step_d* and the coordinates
   mean the same thing on both paths.

Both displacement formulas are kept exactly as the C side has them:
   - Transform_Movement: displacement = Direction component * speed * dt
   - Simulate_Movement: displacement = unit direction * speed of this step,
     added straight onto core_pos (no dt)

3. Square root accuracy: sqrt's iteration count is fixed per magnitude bracket
   (values up to 100 get 5 iterations), so it does not settle at small numbers.
   The magnitude pulled out by apply_force therefore has to be around 0.1 or
   larger to be accurate. The scene parameters were picked with that in mind:
   force 0.2 per axis, mass 10 kg, body 2 travels about 1 metre in one second.

Table shape: FIELDS is the single source of field order. Adding a column means
touching that one place plus the row dict in run_steps.
"""

from __future__ import annotations

import argparse
import csv
import os
import struct
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, NamedTuple, Sequence

# ---------------------------------------------------------------------------
# Precision layer: round a double back to the float the C side sees
# ---------------------------------------------------------------------------

_PACK_F32 = struct.Struct("<f").pack
_UNPACK_F32 = struct.Struct("<f").unpack


def f32(value: float) -> float:
    """Round a Python double to a C float (IEEE-754 single precision)."""
    return _UNPACK_F32(_PACK_F32(float(value)))[0]


PHYSICS_STEP_SECONDS = f32(0.01)


# ---------------------------------------------------------------------------
# Math layer (Python mirror of Math.c)
# ---------------------------------------------------------------------------


class Vec3(NamedTuple):
    x: float
    y: float
    z: float


def sqrt(number: float) -> float:
    """Newton square root; iteration counts follow the bracket table in Math.c,
    and every step runs in single precision."""
    number = f32(number)
    if number <= 0.0:
        return 0.0

    if number <= 100.0:
        iterations = 5
    elif number < 1000.0:
        iterations = 8
    elif number < 10000.0:
        iterations = 10
    else:
        iterations = 15

    guess = f32(number * 0.5)
    for _ in range(iterations):
        # divide, add and multiply each round separately, matching float ops
        guess = f32(0.5 * f32(guess + f32(number / guess)))
    return guess


def abs_float(number: float) -> float:
    """Math.c abs: negate non-positive input."""
    number = f32(number)
    return f32(0.0 - number) if number <= 0.0 else number


def _length_squared(vector: Vec3) -> float:
    """x*x + y*y + z*z, rounded step by step in C's left-to-right order."""
    return f32(f32(f32(vector.x * vector.x) + f32(vector.y * vector.y))
               + f32(vector.z * vector.z))


def pp_distance(pointer1: Vec3, pointer2: Vec3) -> float:
    """Distance between two points."""
    dx = f32(pointer1.x - pointer2.x)
    dy = f32(pointer1.y - pointer2.y)
    dz = f32(pointer1.z - pointer2.z)
    return sqrt(f32(f32(f32(dx * dx) + f32(dy * dy)) + f32(dz * dz)))


def normalize(vector: Vec3) -> Vec3:
    """Vector normalisation. The zero test is on the squared length, which lets
    components point in either direction."""
    length_squared = _length_squared(vector)
    if length_squared <= 1e-10:
        return Vec3(0.0, 0.0, 0.0)

    bottom = sqrt(length_squared)
    return Vec3(f32(vector.x / bottom),
                f32(vector.y / bottom),
                f32(vector.z / bottom))


def add_vector(vector1: Vec3, vector2: Vec3) -> Vec3:
    return Vec3(f32(vector1.x + vector2.x),
                f32(vector1.y + vector2.y),
                f32(vector1.z + vector2.z))


def numerical_vector(vector: Vec3, num: float) -> Vec3:
    num = f32(num)
    return Vec3(f32(vector.x * num),
                f32(vector.y * num),
                f32(vector.z * num))


# ---------------------------------------------------------------------------
# Time layer + physics layer (Python mirror of Physics.h)
# ---------------------------------------------------------------------------

SHAPE_SPHERE = 0
SHAPE_CUBE = 1

COLLIDER_MISS = 0
COLLIDER_HIT = 1
COLLIDER_ERROR = 0xFF


@dataclass
class PhysicsTime:
    """C keeps a double total_steps; counting steps here is equivalent."""
    total_steps: int = 0


def physics_tick(time_stamp: PhysicsTime) -> None:
    time_stamp.total_steps += 1


def physics_time_get_seconds(time_stamp: PhysicsTime) -> float:
    return f32(float(time_stamp.total_steps) * PHYSICS_STEP_SECONDS)


@dataclass
class Shape:
    shape: int = SHAPE_SPHERE
    length: float = 1.0          # diameter of the sphere
    width: float = 1.0
    height: float = 1.0
    core_pos: Vec3 = Vec3(0.0, 0.0, 0.0)


@dataclass
class Speed:
    speed: float = 0.0
    direction: Vec3 = Vec3(0.0, 0.0, 0.0)


@dataclass
class Force:
    direction_vector: Vec3 = Vec3(0.0, 0.0, 0.0)
    force: float = 0.0


@dataclass
class Mass:
    mass: float = 1.0


def apply_force(direction_force: Vec3) -> Force:
    """Split into a unit direction plus a magnitude."""
    return Force(normalize(direction_force), sqrt(_length_squared(direction_force)))


def transform_movement(obj: Shape, new_speed: Speed) -> Vec3:
    """Step displacement: Direction component * speed * dt, word for word like C."""
    direction = new_speed.direction
    return Vec3(f32(direction.x * new_speed.speed * PHYSICS_STEP_SECONDS),
                f32(direction.y * new_speed.speed * PHYSICS_STEP_SECONDS),
                f32(direction.z * new_speed.speed * PHYSICS_STEP_SECONDS))


def simulate_movement(obj: Shape, force: Force, mass: Mass,
                      current_speed: Speed) -> Speed:
    """One step of implicit Euler: advance the position in place, return the new
    speed state.

    C's function of the same name returns a Vec3; here the post step Speed comes
    back as well, because the driver needs cur_speed wired up (on the C side the
    caller maintains it).
    """
    if mass.mass <= 0.00001:
        return current_speed

    turn = force.direction_vector
    next_direction = normalize(add_vector(turn, current_speed.direction))

    acceleration = f32(force.force / mass.mass)
    next_speed_value = f32(PHYSICS_STEP_SECONDS * acceleration + current_speed.speed)

    displacement = numerical_vector(next_direction, next_speed_value)
    obj.core_pos = add_vector(displacement, obj.core_pos)

    return Speed(next_speed_value, next_direction)


def sphere_collider(sphere1: Shape, sphere2: Shape) -> int:
    """Sphere-sphere overlap query: 1 hit / 0 miss / 0xFF wrong shape type."""
    if sphere1.shape != SHAPE_SPHERE or sphere2.shape != SHAPE_SPHERE:
        return COLLIDER_ERROR

    minimal_distance = f32((sphere1.length + sphere2.length) / 2.0)
    if pp_distance(sphere1.core_pos, sphere2.core_pos) <= minimal_distance:
        return COLLIDER_HIT
    return COLLIDER_MISS


# ---------------------------------------------------------------------------
# Scene: matches the two spheres in Simulation.c
# ---------------------------------------------------------------------------


@dataclass
class Scene:
    uniform_body: Shape          # body 1: constant speed
    uniform_speed: Speed
    driven_body: Shape           # body 2: force + mass integration
    driven_force: Force
    driven_mass: Mass
    driven_speed: Speed


def default_scene() -> Scene:
    """Scene parameters mirror the macros in Sim_Entry.c one to one, so the two
    traces can be compared value by value.

    Body 1: direction {1,1,1}, speed 4.0, reaches (4,4,4) after one second.
    Body 2: 10 kg, pushed by 0.2 per axis along the same direction, travels about
    one metre; body 1 catches up, passes through it, and `pair.hit` flips to 1
    inside that window.
    """
    return Scene(
        uniform_body=Shape(SHAPE_SPHERE, 1.0, 1.0, 1.0, Vec3(0.0, 0.0, 0.0)),
        uniform_speed=Speed(4.0, Vec3(1.0, 1.0, 1.0)),
        driven_body=Shape(SHAPE_SPHERE, 1.0, 1.0, 1.0, Vec3(1.2, 1.2, 1.2)),
        driven_force=apply_force(Vec3(0.2, 0.2, 0.2)),
        driven_mass=Mass(10.0),
        driven_speed=Speed(0.0, Vec3(0.0, 0.0, 0.0)),
    )


# ---------------------------------------------------------------------------
# Row shape: the single source of field order
# ---------------------------------------------------------------------------

FIELDS: Sequence[str] = (
    "step", "time_s",
    "pos_x", "pos_y", "pos_z",
    "dir_x", "dir_y", "dir_z", "speed",
    "step_dx", "step_dy", "step_dz",
    "dist_a_b", "sphere_hit",
    "driven_x", "driven_y", "driven_z", "driven_speed",
)


def run_steps(step_count: int, scene: Scene | None = None) -> List[Dict[str, float]]:
    """Run step_count steps, one row each. Rows are strictly increasing by step."""
    scene = scene or default_scene()
    clock = PhysicsTime()
    rows: List[Dict[str, float]] = []

    for _ in range(step_count):
        physics_tick(clock)

        # Body 1: constant speed, the driver accumulates the displacement
        step_delta = transform_movement(scene.uniform_body, scene.uniform_speed)
        scene.uniform_body.core_pos = add_vector(scene.uniform_body.core_pos, step_delta)

        # Body 2: force and mass, implicit Euler advances in place
        scene.driven_speed = simulate_movement(
            scene.driven_body, scene.driven_force, scene.driven_mass, scene.driven_speed
        )

        # One overlap query per step
        hit = sphere_collider(scene.uniform_body, scene.driven_body)

        uniform = scene.uniform_body
        driven = scene.driven_body
        rows.append({
            "step": clock.total_steps,
            "time_s": physics_time_get_seconds(clock),
            "pos_x": uniform.core_pos.x,
            "pos_y": uniform.core_pos.y,
            "pos_z": uniform.core_pos.z,
            "dir_x": scene.uniform_speed.direction.x,
            "dir_y": scene.uniform_speed.direction.y,
            "dir_z": scene.uniform_speed.direction.z,
            "speed": scene.uniform_speed.speed,
            "step_dx": step_delta.x,
            "step_dy": step_delta.y,
            "step_dz": step_delta.z,
            "dist_a_b": pp_distance(uniform.core_pos, driven.core_pos),
            "sphere_hit": hit,
            "driven_x": driven.core_pos.x,
            "driven_y": driven.core_pos.y,
            "driven_z": driven.core_pos.z,
            "driven_speed": scene.driven_speed.speed,
        })

    return rows


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

_CELL_DIGITS = ".9g"   # enough significant digits for single precision to round-trip


def _cell(value) -> str:
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    return format(float(value), _CELL_DIGITS)


def _check_rows(rows: Iterable[Dict[str, float]], fields: Sequence[str]) -> List[Dict[str, float]]:
    ordered = sorted(rows, key=lambda row: row["step"])

    for row in ordered:
        if set(row) != set(fields):
            missing = sorted(set(fields) - set(row))
            extra = sorted(set(row) - set(fields))
            raise ValueError(f"step={row.get('step')} has wrong fields, missing {missing}, extra {extra}")

    steps = [row["step"] for row in ordered]
    if len(set(steps)) != len(steps):
        raise ValueError("duplicate step: one timestamp holds exactly one row")

    return ordered


def write_csv(rows: Iterable[Dict[str, float]], path: str | os.PathLike,
              fields: Sequence[str] = FIELDS) -> Path:
    """Write the rows in ascending step order: one header, no blank lines, atomic replace."""
    ordered = _check_rows(rows, fields)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    handle, temp_name = tempfile.mkstemp(dir=target.parent,
                                         prefix=target.name + ".",
                                         suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(fields), lineterminator="\n")
            writer.writeheader()
            for row in ordered:
                writer.writerow({key: _cell(row[key]) for key in fields})
        os.replace(temp_name, target)     # rename only after a full write: no half CSV ever lands
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise

    return target


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the hand written simulation step by step into one CSV")
    parser.add_argument("--steps", type=int, default=100, help="steps to run, 100 steps = 1 second")
    parser.add_argument("--out", type=Path,
                        default=Path(__file__).resolve().parent.parent / "output" / "simulation_trace.csv",
                        help="output CSV path")
    args = parser.parse_args(argv)

    rows = run_steps(args.steps)
    written = write_csv(rows, args.out)

    print(f"{len(rows)} steps -> {len(FIELDS)} columns -> {written}")
    print(f"'{FIELDS[0]}' {rows[0]['step']}..{rows[-1]['step']}, "
          f"time {rows[0]['time_s']:.6g}..{rows[-1]['time_s']:.6g} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
