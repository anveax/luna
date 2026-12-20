#!/usr/bin/env python3
import argparse
from array import array
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def build(tmp, gpu):
    subprocess.run(["cc", "-O3", "-c", HERE / "field_cpu/field.c", "-o", "cpu.o"],
                   cwd=tmp, check=True)
    compiler = ["c++"]
    if gpu:
        manifest = json.loads((HERE / "field_gpu/manifest.json").read_text())
        x, y = manifest["launch"]["block"]
        compiler = [os.getenv("NVCC", "nvcc"), "-arch=" + os.getenv("AZ_CUDA_ARCH", "native"),
                    f"-DBLOCK_X={x}", f"-DBLOCK_Y={y}", "-x", "cu"]
    subprocess.run([*compiler, "-O3", "-std=c++14", "-c", HERE / "benchmark.cpp",
                    "-o", "bench.o"], cwd=tmp, check=True)
    subprocess.run([compiler[0], "bench.o", "cpu.o", "-o", "bench"], cwd=tmp, check=True)


def run_luna(tmp, mode, args):
    build_dir = tmp / mode
    build_dir.mkdir()
    output = tmp / f"luna_{mode}.bin"
    data = f"{tmp / 'bodies.bin'}\n{args.bodies}\n{args.width}\n{args.height}\n{output}\n"
    env = dict(os.environ, AZ=str(ROOT), BUILD_DIR=str(build_dir))
    times = []
    for _ in range(args.luna_runs):
        if output.exists():
            output.unlink()
        start = time.perf_counter()
        subprocess.run([ROOT / "bin/luna", HERE / f"{mode}.luna"], env=env,
                       cwd=HERE, input=data, text=True, check=True)
        times.append(1000 * (time.perf_counter() - start))
        if output.stat().st_size != args.width * args.height * 8:
            raise ValueError(f"{mode}: wrong output size")
    return statistics.median(times)


def reference(i, width, bodies):
    y, x = divmod(i, width)
    gx = gy = 0.0
    for px, py, mass in bodies:
        dx, dy = px - x, py - y
        scale = mass / (dx**2 + dy**2 + 0.25)**1.5
        gx += dx * scale
        gy += dy * scale
    return math.hypot(gx, gy)


def verify(tmp, args, bodies, modes):
    size = args.width * args.height
    def read(name):
        values = array("d")
        with (tmp / (name + ".bin")).open("rb") as f:
            values.fromfile(f, size)
            if f.read(1):
                raise ValueError(f"{name}: extra data")
        return values

    def error(name, i, actual, expected):
        if not math.isfinite(actual) or not math.isclose(
                actual, expected, rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError(f"{name} at index {i}: {actual} vs {expected}")
        return abs(actual - expected)

    cpu = read("luna_cpu")
    indices = range(size) if size * args.bodies <= 1000000 else sorted(
        {i * (size - 1) // 16 for i in range(17)})
    for i in indices:
        error("luna_cpu", i, cpu[i], reference(i, args.width, bodies))
    print(f"Python reference: {len(indices)} points OK")
    for name in modes:
        values = read(name)
        worst = max(error(name, i, v, cpu[i]) for i, v in enumerate(values))
        print(f"{name} vs luna_cpu: {size} points OK, max abs error {worst:.3g}")


def main():
    parser = argparse.ArgumentParser()
    for flag, default in [("width", 512), ("height", 512), ("bodies", 1000),
                          ("runs", 5), ("luna-runs", 1)]:
        parser.add_argument("--" + flag, type=int, default=default)
    parser.add_argument("--cpu-only", action="store_true")
    args = parser.parse_args()
    w, h, n = args.width, args.height, args.bodies
    if not all(0 < v < 2**31 for v in (w, h, n, args.runs, args.luna_runs)):
        parser.error("dimensions, body count and runs must be positive int32")
    gpu = not args.cpu_only
    rng = random.Random(42)
    bodies = [(rng.uniform(0, w-1), rng.uniform(0, h-1), rng.uniform(0.1, 10))
              for _ in range(n)]
    print(f"{w} x {h}, N={n}, seed=42")
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        with (tmp / "bodies.bin").open("wb") as f:
            for row in zip(*bodies):
                array("d", row).tofile(f)
        build(tmp, gpu)
        direct = list(map(float, subprocess.check_output(
            [tmp / "bench", *map(str, (w, h, n, args.runs))], cwd=tmp).split()))
        modes = ["cpu", "gpu"] if gpu else ["cpu"]
        full = [run_luna(tmp, mode, args) for mode in modes]
        verify(tmp, args, bodies, ["direct_cpu"] + (["luna_gpu", "direct_gpu"] if gpu else []))
        for label, times in [(f"Compute ({args.runs})", direct),
                             (f"LuNA total ({args.luna_runs})", full)]:
            line = f"{label}: CPU {times[0]:.4f} ms"
            if gpu:
                line += f", GPU {times[1]:.4f} ms, speedup {times[0]/times[1]:.3f}x"
            print(line)


if __name__ == "__main__":
    main()
