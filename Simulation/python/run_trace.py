# -*- coding: utf-8 -*-
"""
run_trace.py
============

Pull (Time, index, number) triples back out of the dll and write them as a wide
table CSV.

Row shape:

    step, time_s, body1.pos_x, body1.pos_y, ... (one column per metric)

1 second = 100 steps -> 100 rows, one row per step, sorted by step, one header
per file.

Usage:
    python run_trace.py                       # 100 steps -> engine_trace.csv
    python run_trace.py --steps 500 --stream  # write as it runs, watch it grow
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent          # python/
SIM_DIR = HERE.parent                            # Simulation/
BRIDGE = SIM_DIR / "bridge"
OUTPUT = SIM_DIR / "output"
DLL_PATH = BRIDGE / "sim_trace.dll"
BUILD_BAT = BRIDGE / "build_dll.bat"
DEFAULT_CSV = OUTPUT / "engine_trace.csv"

# Wide table layout: one row per step, one column per metric. The metric names
# are only known after the dll is opened, so the full header is built at runtime
# by EngineTrace.header().
BASE_FIELDS = ("step", "time_s")

# C stores these two function pointers and calls back into Python. The signatures
# must match Trace.h exactly.
STEP_SINK = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_float)
VALUE_SINK = ctypes.CFUNCTYPE(None, ctypes.c_float, ctypes.c_int, ctypes.c_float)

_SOURCE_FILES = (
    "Sim_Entry.c", "Trace.c", "Trace.h", "build_dll.bat",
    "../../Physics.c", "../../Physics.h", "../../Math.c", "../../Math.h",
)


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------


def ensure_dll(force: bool = False, quiet: bool = False) -> Path:
    """Rebuild once if the dll is missing or older than any source file."""
    if not BUILD_BAT.exists():
        raise RuntimeError(f"build script not found: {BUILD_BAT}")

    need_build = force or not DLL_PATH.exists()
    if not need_build:
        dll_time = DLL_PATH.stat().st_mtime
        need_build = any(
            (BRIDGE / name).exists() and (BRIDGE / name).stat().st_mtime > dll_time
            for name in _SOURCE_FILES
        )

    if not need_build:
        return DLL_PATH

    result = subprocess.run(
        ["cmd", "/c", str(BUILD_BAT)],
        cwd=str(BRIDGE), capture_output=True, text=True,
    )
    if result.returncode != 0 or not DLL_PATH.exists():
        detail = (result.stdout or "") + (result.stderr or "")
        raise RuntimeError("build failed:\n" + detail.strip())

    if not quiet:
        tail = [line for line in (result.stdout or "").splitlines() if line.strip()]
        print("[build]", tail[-1] if tail else "ok")
    return DLL_PATH


# ---------------------------------------------------------------------------
# Collecting
# ---------------------------------------------------------------------------


class EngineTrace:
    """Python facade over the dll: register sinks -> run -> collect rows."""

    def __init__(self, dll_path: Path | str = DLL_PATH):
        self.lib = ctypes.CDLL(str(dll_path))
        self.lib.Trace_MetricCount.argtypes = []
        self.lib.Trace_MetricCount.restype = ctypes.c_int
        self.lib.Trace_MetricName.argtypes = [ctypes.c_int]
        self.lib.Trace_MetricName.restype = ctypes.c_char_p
        self.lib.Trace_SetStepSink.argtypes = [STEP_SINK]
        self.lib.Trace_SetStepSink.restype = None
        self.lib.Trace_SetValueSink.argtypes = [VALUE_SINK]
        self.lib.Trace_SetValueSink.restype = None
        self.lib.Trace_Reset.argtypes = []
        self.lib.Trace_Reset.restype = None
        self.lib.Sim_Run.argtypes = [ctypes.c_int]
        self.lib.Sim_Run.restype = ctypes.c_int

        self.names = self._read_names()
        # The callback objects must be owned by Python, otherwise the pointer C
        # holds can outlive the object it points at.
        self._step_cb = None
        self._value_cb = None

    def _read_names(self) -> dict:
        """Names come from C only; Python keeps no copy, so an index means one thing."""
        count = int(self.lib.Trace_MetricCount())
        names = {}
        for index in range(count):
            raw = self.lib.Trace_MetricName(index) or b""
            names[index] = raw.decode("utf-8")
        return names

    @property
    def metric_count(self) -> int:
        return len(self.names)

    def header(self) -> tuple:
        """Base fields first, then one column per metric in index order."""
        return BASE_FIELDS + tuple(self.names[i] for i in range(self.metric_count))

    def run(self, steps: int, on_row=None, on_step=None):
        """Run steps steps; return (rows, steps actually executed).

        One row per step: the values of a step are collected first and flushed
        only when the next step header arrives, or when the run ends.
        """
        rows = []
        current = {}
        meta = {"step": 0, "time_s": 0.0}

        def flush_row():
            if not current:
                return
            row = {"step": meta["step"], "time_s": meta["time_s"]}
            for index in range(self.metric_count):
                # A metric this scene does not produce is reported as 0.
                row[self.names[index]] = current.get(index, 0.0)
            rows.append(row)
            if on_row is not None:
                on_row(row)

        def step_cb(step, time_s):
            # The previous step is complete now: flush it before overwriting meta.
            flush_row()
            current.clear()
            meta["step"] = int(step)
            meta["time_s"] = float(time_s)
            if on_step is not None:
                on_step(meta["step"], meta["time_s"])

        def value_cb(time_s, index, value):
            current[int(index)] = float(value)

        self._step_cb = STEP_SINK(step_cb)
        self._value_cb = VALUE_SINK(value_cb)
        self.lib.Trace_SetStepSink(self._step_cb)
        self.lib.Trace_SetValueSink(self._value_cb)
        try:
            ran = int(self.lib.Sim_Run(int(steps)))
            flush_row()   # nobody sends a header for the last step
        finally:
            # Disconnect when done: C must not keep a pointer into Python objects.
            self.lib.Trace_SetValueSink(VALUE_SINK())
            self.lib.Trace_SetStepSink(STEP_SINK())
            self._step_cb = None
            self._value_cb = None

        return rows, ran


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _cell(row: dict, header) -> dict:
    cells = {
        "step": str(int(row["step"])),
        "time_s": format(float(row["time_s"]), ".9g"),
    }
    for name in header:
        if name not in cells:
            cells[name] = format(float(row.get(name, 0.0)), ".9g")
    return cells


def _key(row: dict):
    return int(row["step"])


def check_rows(rows, header):
    """Check field completeness and step uniqueness, then sort by step."""
    for row in rows:
        if set(row) != set(header):
            raise ValueError(f"step={row.get('step')} has wrong fields: {sorted(row)}")

    keys = [_key(row) for row in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("the same step appears twice")
    return sorted(rows, key=_key)


def write_csv(rows, path: Path | str, header) -> Path:
    """One header, no blank lines, atomic replace."""
    ordered = check_rows(rows, header)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    handle, temp_name = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(header), lineterminator="\n")
            writer.writeheader()
            for row in ordered:
                writer.writerow(_cell(row, header))
        os.replace(temp_name, target)
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise

    return target


def write_xlsx(rows, path: Path | str, header) -> Path:
    """Write an .xlsx with numeric cells and columns sized to their content."""
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    ordered = check_rows(rows, header)

    def value_of(row, name):
        if name == "step":
            return int(row["step"])
        return float(row.get(name, 0.0))

    def text_of(value):
        return str(value) if isinstance(value, int) else format(value, ".9g")

    book = Workbook()
    sheet = book.active
    sheet.title = "trace"
    sheet.append([str(name) for name in header])
    for row in ordered:
        sheet.append([value_of(row, name) for name in header])

    # A column is as wide as its longest entry, plus a little padding.
    for position, name in enumerate(header, start=1):
        texts = [text_of(value_of(row, name)) for row in ordered]
        longest = max([len(str(name))] + [len(text) for text in texts])
        sheet.column_dimensions[get_column_letter(position)].width = min(max(longest + 2, 10), 40)

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    book.save(target)
    return target


def write_table(rows, path: Path | str, header) -> Path:
    """Pick the writer from the file suffix."""
    if str(path).lower().endswith(".xlsx"):
        return write_xlsx(rows, path, header)
    return write_csv(rows, path, header)


class CsvStream:
    """Write while running: flush once per step so the file visibly grows."""

    def __init__(self, path: Path | str, header):
        self.path = Path(path)
        self.header = tuple(header)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.path.open("w", encoding="utf-8", newline="")
        self._writer = csv.DictWriter(self._fh, fieldnames=list(self.header), lineterminator="\n")
        self._writer.writeheader()
        self._fh.flush()
        self._last = None
        self.count = 0

    def write(self, row: dict) -> None:
        key = _key(row)
        if self._last is not None and key <= self._last:
            raise ValueError(f"row order broken: {key} after {self._last}")
        self._last = key
        self._writer.writerow(_cell(row, self.header))
        self.count += 1

    def flush(self) -> None:
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()


# ---------------------------------------------------------------------------
# All in one
# ---------------------------------------------------------------------------


def run_and_write(steps: int, out: Path | str = DEFAULT_CSV, stream: bool = False,
                  dll_path: Path | str = DLL_PATH, on_row=None, on_step=None):
    """Run + write. Returns (rows, steps run, output path).

    on_row / on_step carry live feedback to the caller.
    """
    engine = EngineTrace(dll_path)
    header = engine.header()
    target = Path(out)

    if stream and not str(target).lower().endswith(".xlsx"):
        writer = CsvStream(target, header)

        def row_hook(row):
            writer.write(row)
            if on_row is not None:
                on_row(row)

        def step_hook(step, time_s):
            writer.flush()
            if on_step is not None:
                on_step(step, time_s)

        try:
            rows, ran = engine.run(steps, on_row=row_hook, on_step=step_hook)
        finally:
            writer.close()
    else:
        rows, ran = engine.run(steps, on_row=on_row, on_step=on_step)
        write_table(rows, target, header)

    return rows, ran, target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Collect engine metrics from the dll into a wide table CSV")
    parser.add_argument("--steps", type=int, default=100, help="steps to run, 100 steps = 1 second")
    parser.add_argument("--out", type=Path, default=DEFAULT_CSV, help="output CSV path")
    parser.add_argument("--stream", action="store_true", help="write while running (flush every step)")
    parser.add_argument("--rebuild", action="store_true", help="force a rebuild of the dll")
    parser.add_argument("--no-build", action="store_true", help="skip the dll freshness check")
    parser.add_argument("--xlsx", action="store_true", help="also write an .xlsx with auto column widths")
    args = parser.parse_args(argv)

    if not args.no_build:
        ensure_dll(force=args.rebuild)

    rows, ran, path = run_and_write(args.steps, args.out, stream=args.stream)
    columns = len(rows[0]) if rows else 0

    print(f"{ran} steps / {len(rows)} rows / {columns} columns -> {path}")
    if rows:
        print(f"time {rows[0]['time_s']:.6g}..{rows[-1]['time_s']:.6g} s")

    if args.xlsx and rows:
        header = tuple(rows[0].keys())
        xlsx_path = Path(args.out).with_suffix(".xlsx")
        write_table(rows, xlsx_path, header)
        print(f"xlsx -> {xlsx_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
