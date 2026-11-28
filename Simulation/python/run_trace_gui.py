# -*- coding: utf-8 -*-
"""
run_trace_gui.py
================

Click Run, get a CSV. Standard library tkinter only, no extra dependencies.

    python run_trace_gui.py

The run happens on a background thread so the window stays responsive; the step
counter updates while rows are being written.
"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import run_trace as rt


class TraceWindow:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Simulation -> CSV")
        self.root.resizable(False, False)

        frame = ttk.Frame(self.root, padding=14)
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frame, text="步数").grid(row=0, column=0, sticky="w")
        self.steps = tk.StringVar(value="100")
        ttk.Entry(frame, textvariable=self.steps, width=12).grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(frame, text="（100 步 = 1 秒）").grid(row=0, column=2, sticky="w", padx=(8, 0))

        ttk.Label(frame, text="输出").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.out = tk.StringVar(value=str(rt.DEFAULT_CSV))
        ttk.Entry(frame, textvariable=self.out, width=52).grid(
            row=1, column=1, columnspan=2, sticky="we", padx=(8, 0), pady=(10, 0))

        self.stream = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text="边跑边写（每步 flush，外面能看到文件在长）",
                        variable=self.stream).grid(
            row=2, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=(8, 0))

        self.button = ttk.Button(frame, text="运行", command=self.on_run)
        self.button.grid(row=3, column=1, sticky="w", padx=(8, 0), pady=(12, 0))

        self.status = tk.StringVar(value="就绪：点「运行」出一份 CSV")
        ttk.Label(frame, textvariable=self.status, foreground="#333",
                  wraplength=520, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))

    # --- interaction ------------------------------------------------------
    def on_run(self):
        try:
            steps = int(self.steps.get())
        except ValueError:
            self.status.set("步数要填整数")
            return
        if steps <= 0:
            self.status.set("步数要大于 0")
            return

        output = Path(self.out.get().strip() or rt.DEFAULT_CSV)
        self.button.state(["disabled"])
        self.status.set(f"跑 {steps} 步 …")

        thread = threading.Thread(
            target=self._work, args=(steps, output, self.stream.get()), daemon=True)
        thread.start()

    def _work(self, steps: int, output: Path, stream: bool):
        """Body of the worker thread: build, run, report back to the UI thread."""
        try:
            rt.ensure_dll(quiet=True)
            rows, ran, path = rt.run_and_write(
                steps, output, stream=stream,
                on_step=lambda step, _time: self.root.after(
                    0, self._progress, step, steps),
            )
            self.root.after(0, self._done, rows, ran, path)
        except Exception as exc:                      # noqa: BLE001 - surface it in the UI
            self.root.after(0, self._failed, exc)

    def _progress(self, step, steps):
        self.status.set(f"跑第 {step} / {steps} 步 …")

    def _done(self, rows, ran, path):
        self.button.state(["!disabled"])
        columns = len(rows[0]) - 2 if rows else 0
        self.status.set(
            f"完成：{ran} 步 / {len(rows)} 行 / {columns} 个指标列\n{path}")

    def _failed(self, exc):
        self.button.state(["!disabled"])
        self.status.set(f"出错：{exc}")

    def run(self):
        self.root.mainloop()


def main() -> int:
    TraceWindow().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
