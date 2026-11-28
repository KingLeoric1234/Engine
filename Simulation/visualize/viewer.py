# -*- coding: utf-8 -*-
"""
viewer.py
=========

Minimal trace viewer, 3D.

Window layout (fixed, 16:9):

    +--------------------------------------+  <- 1280 x 720 px  = 16:9
    | read |   +------------------+   | key |
    |  out |   |   3D wire scene  |   |     |
    |      |   +------------------+   |     |
    |   [============o=================]   |  <- one slider, 100 steps
    +--------------------------------------+

A 3D axes can only be square without distorting the world, so the scene sits
in the centre of the 16:9 canvas and the free space either side carries the
read-out and the legend.

The bodies are drawn as three great circles (wire rings, not solid balls):
that is the smallest shape that still reads as a sphere, and when two of
them overlap you can see the intersection instead of guessing.

Run:
    python viewer.py
"""

from __future__ import annotations

import csv
import os
from datetime import datetime
from pathlib import Path

import numpy as np
import matplotlib

# A real window in normal use; Agg only when a test wants a picture instead.
matplotlib.use("Agg" if os.environ.get("VERDHEIM_VIEWER_AGG") else "TkAgg")

import matplotlib.pyplot as plt
from matplotlib.widgets import Button, Slider
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401  registers the 3d projection

HERE = Path(__file__).resolve().parent
CSV_PATH = HERE.parent / "output" / "simulation_trace.csv"
GIF_DIR = HERE.parent / "output" / "GIF"

# --- geometry: the window is exactly 16:9 -----------------------------------
DPI = 100
W_PX = 1280
H_PX = 720                        # 1280 / 720 = 1.7778 = 16:9
SCENE = 620                       # the 3D scene must stay square -> 620 x 620
VIEW_BOTTOM = 90                  # room under the scene for labels and slider

# --- scene constants --------------------------------------------------------
BODY_RADIUS = 0.5                 # Shape length 1.0 -> radius 0.5
WORLD_EDGE = 4.6                  # a little past the farthest body position
SEGMENTS = 40                     # points per ring

# --- palette ----------------------------------------------------------------
BG = "#0f1116"
PANE = (0.10, 0.11, 0.14, 1.0)
FG = "#d8dee9"
GRID = "#2a2f3a"
BODY1 = "#4c9eeb"
BODY2 = "#f2a65a"
HIT = "#e05c5c"


def load_trace(path: Path) -> dict:
    """Read the wide csv: one row per step, columns named by metric."""
    if not path.exists():
        raise SystemExit(f"trace not found: {path}")

    with path.open("r", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise SystemExit(f"trace is empty: {path}")

    return {
        "step": [int(row["step"]) for row in rows],
        "time": [float(row["time_s"]) for row in rows],
        "body1": [
            (float(row["pos_x"]), float(row["pos_y"]), float(row["pos_z"]))
            for row in rows
        ],
        "body2": [
            (float(row["driven_x"]), float(row["driven_y"]), float(row["driven_z"]))
            for row in rows
        ],
        "dist": [float(row["dist_a_b"]) for row in rows],
        "hit": [int(float(row["sphere_hit"])) for row in rows],
    }


LATITUDES = (-np.pi / 6.0, 0.0, np.pi / 6.0)   # -30, 0, +30 degrees
VIEW_ELEV, VIEW_AZIM = 24.0, -45.0


def view_basis(elev=VIEW_ELEV, azim=VIEW_AZIM):
    """Two unit vectors spanning the plane facing the camera."""
    e, a = np.radians(elev), np.radians(azim)
    facing = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    side = np.cross([0.0, 0.0, 1.0], facing)
    if np.linalg.norm(side) < 1e-9:
        side = np.array([1.0, 0.0, 0.0])
    side /= np.linalg.norm(side)
    up = np.cross(facing, side)
    return side, up


def sphere_curves(center, radius, segments=SEGMENTS):
    """A wire globe: three latitudes plus two meridians, in a fixed order."""
    cx, cy, cz = center
    angle = np.linspace(0.0, 2.0 * np.pi, segments)
    cos_a, sin_a = np.cos(angle), np.sin(angle)
    curves = []

    for phi in LATITUDES:
        ring_radius = radius * np.cos(phi)
        curves.append((
            cx + ring_radius * cos_a,
            cy + ring_radius * sin_a,
            np.full(segments, cz + radius * np.sin(phi)),
        ))

    # Two meridians, in the xz and yz planes.
    curves.append((cx + radius * cos_a, np.full(segments, cy), cz + radius * sin_a))
    curves.append((np.full(segments, cx), cy + radius * cos_a, cz + radius * sin_a))
    return curves


def outline_curve(center, radius, basis, segments=SEGMENTS):
    """The circle seen as the sphere's rim: it sits in the view plane."""
    side, up = basis
    angle = np.linspace(0.0, 2.0 * np.pi, segments)
    point = (np.array(center, dtype=float)[None, :]
             + radius * (np.cos(angle)[:, None] * side
                         + np.sin(angle)[:, None] * up))
    return point[:, 0], point[:, 1], point[:, 2]


def make_sphere(ax, center, color, basis):
    """Wire globe plus its rim. Returns what place_sphere needs to move it."""
    lines = []
    for xs, ys, zs in sphere_curves(center, BODY_RADIUS):
        line, = ax.plot(xs, ys, zs, color=color, linewidth=1.1, alpha=0.95)
        lines.append(line)
    xs, ys, zs = outline_curve(center, BODY_RADIUS, basis)
    rim, = ax.plot(xs, ys, zs, color=color, linewidth=1.8, alpha=0.55)
    return lines, rim


def place_sphere(lines, rim, center, color, basis):
    """Move an existing sphere: rewrite the points, never rebuild objects."""
    for line, (xs, ys, zs) in zip(lines, sphere_curves(center, BODY_RADIUS)):
        line.set_data_3d(xs, ys, zs)
        line.set_color(color)
    xs, ys, zs = outline_curve(center, BODY_RADIUS, basis)
    rim.set_data_3d(xs, ys, zs)
    rim.set_color(color)


def save_gif(fig, draw_step, count, path, fps=20):
    """Render every step of the trace into one animated GIF."""
    from matplotlib.animation import FuncAnimation, PillowWriter

    def frame(index):
        draw_step(index)
        return []

    animation = FuncAnimation(
        fig, frame, frames=count,
        interval=int(1000 / fps), repeat=False, blit=False,
    )
    animation.save(str(path), writer=PillowWriter(fps=fps))
    # Keep it from warning that the animation was never rendered.
    animation._draw_was_started = True
    return path


def build():
    """Build the figure. Returns (figure, slider); does not call show()."""
    data = load_trace(CSV_PATH)
    count = len(data["step"])

    fig = plt.figure(figsize=(W_PX / DPI, H_PX / DPI), dpi=DPI, facecolor=BG)
    fig.canvas.manager.set_window_title("Verdheim Engine — 3D Trace Viewer")

    # The 3D scene: a square, centred horizontally, sitting above the slider.
    left = ((W_PX - SCENE) // 2) / W_PX
    ax = fig.add_axes(
        [left, VIEW_BOTTOM / H_PX, SCENE / W_PX, SCENE / H_PX],
        projection="3d",
    )
    ax.set_facecolor(BG)
    # Look across the (1,1,1) diagonal, not along it: the two bodies then
    # separate on screen instead of collapsing into one blob.
    ax.view_init(elev=VIEW_ELEV, azim=VIEW_AZIM)
    ax.set_box_aspect((1.0, 1.0, 1.0))
    # Orthographic: equal-sized bodies stay equal-sized, whatever their depth.
    ax.set_proj_type("ortho")
    ax.set_xlim(0.0, WORLD_EDGE)
    ax.set_ylim(0.0, WORLD_EDGE)
    ax.set_zlim(0.0, WORLD_EDGE)

    ticks = [0.0, 1.0, 2.0, 3.0, 4.0]
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    ax.set_zticks(ticks)
    ax.tick_params(colors=FG, labelsize=8, pad=1)
    ax.set_xlabel("x", color=FG, fontsize=9, labelpad=-6)
    ax.set_ylabel("y", color=FG, fontsize=9, labelpad=-6)
    ax.set_zlabel("z", color=FG, fontsize=9, labelpad=-6)

    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_pane_color(PANE)
        axis.line.set_color(GRID)
        axis._axinfo["grid"]["color"] = (0.18, 0.20, 0.24, 0.55)
        axis._axinfo["grid"]["linewidth"] = 0.6

    # The whole path in a dim colour, so the destination is always visible.
    p1 = data["body1"]
    p2 = data["body2"]
    ax.plot([q[0] for q in p1], [q[1] for q in p1], [q[2] for q in p1],
            color=BODY1, linewidth=1.6, alpha=0.30)
    ax.plot([q[0] for q in p2], [q[1] for q in p2], [q[2] for q in p2],
            color=BODY2, linewidth=1.6, alpha=0.30)

    # The part already travelled.
    trail1, = ax.plot([], [], [], color=BODY1, linewidth=2.6)
    trail2, = ax.plot([], [], [], color=BODY2, linewidth=2.6)

    # Wire spheres at the first step, moved later with set_data_3d.
    basis = view_basis()
    rings1, rim1 = make_sphere(ax, p1[0], BODY1, basis)
    rings2, rim2 = make_sphere(ax, p2[0], BODY2, basis)

    # Read-out and key live in the free strips beside the square scene.
    info = fig.text(
        0.018, 0.92, "", color=FG, fontsize=8.5, family="monospace",
        va="top", ha="left", linespacing=1.6,
    )
    fig.legend(
        [trail1, trail2],
        ["body1 (driven)", "body2 (implicit euler)"],
        loc="upper right",
        bbox_to_anchor=(0.985, 0.92),
        fontsize=9,
        facecolor=BG,
        edgecolor=GRID,
        labelcolor=FG,
    )

    # The slider strip, centred under the scene.
    ax_slider = fig.add_axes([0.12, 0.012, 0.76, 0.022], facecolor=GRID)
    slider = Slider(
        ax_slider, "step", 0, count - 1,
        valinit=0, valstep=1, color=BODY1,
    )
    slider.label.set_color(FG)
    slider.valtext.set_color(FG)

    def draw_step(value):
        index = int(value)
        hit = data["hit"][index] == 1

        walked1 = p1[: index + 1]
        walked2 = p2[: index + 1]
        trail1.set_data_3d(
            [q[0] for q in walked1], [q[1] for q in walked1], [q[2] for q in walked1])
        trail2.set_data_3d(
            [q[0] for q in walked2], [q[1] for q in walked2], [q[2] for q in walked2])

        # Red rings the moment the two spheres overlap, so contact is obvious.
        place_sphere(rings1, rim1, p1[index], HIT if hit else BODY1, basis)
        place_sphere(rings2, rim2, p2[index], HIT if hit else BODY2, basis)

        info.set_text(
            f"step  {data['step'][index]:>3} / {count}\n"
            f"t     {data['time'][index]:.3f} s\n"
            f"b1  ({p1[index][0]:.2f}, {p1[index][1]:.2f}, {p1[index][2]:.2f})\n"
            f"b2  ({p2[index][0]:.2f}, {p2[index][1]:.2f}, {p2[index][2]:.2f})\n"
            f"dist  {data['dist'][index]:.4f}\n"
            f"hit   {'yes' if hit else 'no'}"
        )
        fig.canvas.draw_idle()

    slider.on_changed(draw_step)
    draw_step(0)

    # Save-gif button, to the right of the slider.
    ax_button = fig.add_axes([0.885, 0.008, 0.100, 0.030], facecolor=GRID)
    button = Button(ax_button, "save gif", color=GRID, hovercolor="#3d4553")
    button.label.set_color(FG)
    button.label.set_fontsize(9)

    def on_export(_event=None):
        GIF_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = GIF_DIR / f"trace_{stamp}.gif"
        keep = int(round(slider.val))
        button.label.set_text("saving...")
        fig.canvas.draw()
        try:
            save_gif(fig, draw_step, count, path)
        finally:
            button.label.set_text("save gif")
            draw_step(keep)
        print(f"gif written: {path}")

    button.on_clicked(on_export)

    # "<" and ">" (or , and .) step one frame back / forward.
    def step_by(delta):
        current = int(round(slider.val))
        target = min(count - 1, max(0, current + delta))
        if target != current:
            slider.set_val(target)

    def on_key(event):
        base = (event.key or "").lower().split("+")[-1]
        if base in ("<", ",", "comma", "less"):
            step_by(-1)
        elif base in (">", ".", "period", "greater", "right"):
            step_by(1)

    fig.canvas.mpl_connect("key_press_event", on_key)

    # Keep the window at its designed size: no dragging it bigger or smaller.
    # (The off-screen Agg backend used by tests has no window to touch.)
    window = getattr(fig.canvas.manager, "window", None)
    if window is not None:
        window.update_idletasks()
        window.resizable(False, False)

    return fig, slider, draw_step


def main():
    fig, slider, draw_step = build()
    plt.show()


if __name__ == "__main__":
    main()
