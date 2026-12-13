"""
benchmark.py - all the measurements the project asks for, in one go.

Usage:
    python benchmark.py             # full run (about 5-10 minutes; charger in, other apps closed)
    python benchmark.py --quick     # small and fast, just to test that everything works
    python benchmark.py --reps 3    # fewer repetitions

Every measurement is repeated --reps times (default 5) and the MEDIAN is kept.

Experiments:
  A. speed-up and efficiency against workers (1, 2, 4, 8) for three log sizes
  B. chunk size x number of workers (including more workers than cores)
  C. map vs imap_unordered vs map_async
  D. threads vs processes
  E. time breakdown: read, parse, transfer/wait, merge (serial and 1-8 workers)

Writes to results/:
  hardware.txt, benchmark_raw.csv, tables.md
  speedup.png, breakdown.png, chunks.png, threads_vs_processes.png, methods.png
  (charts need matplotlib: pip install matplotlib)
"""
import argparse
import csv
import os
import platform
import statistics
import subprocess

from generate_logs import generate
from serial import run_serial
from parallel import run_parallel

RESULTS = "results"
STAGES = ["startup", "read", "parse", "transfer_wait", "merge"]


# ----------------------------------------------------------------------
# Hardware description (the handout requires it)
# ----------------------------------------------------------------------
def _cmd(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def run_powershell(expr):
    return _cmd(["powershell", "-NoProfile", "-Command", expr])


def physical_cores():
    if os.name == "nt":
        out = run_powershell("(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum")
    else:
        out = str(len({l for l in _cmd(["lscpu", "-p=core,socket"]).splitlines()
                       if l and not l.startswith("#")}))
    return int(out) if out.isdigit() and int(out) > 0 else os.cpu_count()


def hardware(reps):
    if os.name == "nt":
        cpu = run_powershell("(Get-CimInstance Win32_Processor | Select-Object -First 1).Name")
        ram_bytes = run_powershell("(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory")
        ram = f"{int(ram_bytes) / 2**30:.1f} GiB" if ram_bytes.isdigit() else "unknown"
    else:
        cpu = next((l.split(":", 1)[1].strip() for l in _cmd(["lscpu"]).splitlines()
                    if l.startswith("Model name")), "")
        ram = "unknown"
        if os.path.exists("/proc/meminfo"):
            ram_kb = open("/proc/meminfo").readline().split()[1]
            ram = f"{int(ram_kb) / 2**20:.1f} GiB"
    return (f"CPU model      : {cpu or platform.processor()}\n"
            f"Physical cores : {physical_cores()}\n"
            f"Logical CPUs   : {os.cpu_count()}\n"
            f"RAM            : {ram}\n"
            f"OS             : {platform.platform()}\n"
            f"Python         : {platform.python_version()}\n"
            f"Repetitions    : {reps} (median reported)\n")


# ----------------------------------------------------------------------
# Running one configuration several times
# ----------------------------------------------------------------------
def measure_config(rows, writer, reps, experiment, log_path, line_count,
                   kind, workers=1, chunk_mb=4, method="map"):
    """Run one configuration `reps` times, log raw timings, and store the median."""
    runs = []
    for rep in range(reps):
        if kind == "serial":
            _, timings = run_serial(log_path, chunk_mb)
        else:
            use_threads = (kind == "threads")
            _, timings = run_parallel(log_path, workers, chunk_mb, method, threads=use_threads)
        runs.append(timings)
        writer.writerow([experiment, line_count, kind, workers, chunk_mb, method, rep + 1] +
                        [f"{timings[stage]:.6f}" for stage in ["total"] + STAGES] +
                        [timings["chunks"]])

    medians = {
        stage: statistics.median(run[stage] for run in runs)
        for stage in ["total"] + STAGES
    }
    row = {
        "experiment": experiment,
        "lines": line_count,
        "kind": kind,
        "workers": workers,
        "chunk_mb": chunk_mb,
        "method": method,
        **medians,
    }
    rows.append(row)
    print(f"  {experiment}: {kind:9s} workers={workers:<2} chunk={chunk_mb:>5} MB "
          f"{method:14s} lines={line_count:>9,}  median {medians['total']:.3f} s", flush=True)
    return row


def find(rows, **want):
    return [row for row in rows if all(row[k] == v for k, v in want.items())]


# ----------------------------------------------------------------------
# Tables and charts
# ----------------------------------------------------------------------
def write_tables(rows, cores, hw_text, main_lines):
    main_label = f"{main_lines:,} lines"
    md = ["# Benchmark results", "", "```", hw_text.strip(), "```", "",
          "All times are medians in seconds. Speed-up S = T(serial) / T(parallel), "
          "efficiency E = S / workers.", ""]

    speedup_rows = find(rows, experiment="A")
    md += ["## A. Speed-up and efficiency (processes, map, 4 MB chunks)", "",
           "| Lines | Workers | Time (s) | Speed-up | Efficiency |", "|---|---|---|---|---|"]
    for line_count in sorted({row["lines"] for row in speedup_rows}):
        serial_time = find(speedup_rows, lines=line_count, kind="serial")[0]["total"]
        md.append(f"| {line_count:,} | serial | {serial_time:.3f} | 1.00 | 1.00 |")
        proc_rows = sorted(
            find(speedup_rows, lines=line_count, kind="processes"),
            key=lambda row: row["workers"],
        )
        for row in proc_rows:
            speedup = serial_time / row["total"]
            efficiency = speedup / row["workers"]
            md.append(f"| {line_count:,} | {row['workers']} | {row['total']:.3f} | "
                      f"{speedup:.2f} | {efficiency:.2f} |")
    md.append("")

    chunk_rows = find(rows, experiment="B")
    if chunk_rows:
        chunk_sizes = sorted({row["chunk_mb"] for row in chunk_rows})
        worker_counts = sorted({row["workers"] for row in chunk_rows})
        header = " | ".join(f"{w} worker{'s' if w > 1 else ''}" for w in worker_counts)
        md += [f"## B. Chunk size x workers (total time in seconds, {main_label})", "",
               f"| Chunk size | {header} |",
               "|---|" + "---|" * len(worker_counts)]
        for chunk_mb in chunk_sizes:
            cells = []
            for w in worker_counts:
                total_time = find(chunk_rows, chunk_mb=chunk_mb, workers=w)[0]["total"]
                cells.append(f"{total_time:.3f}")
            md.append(f"| {chunk_mb} MB | " + " | ".join(cells) + " |")
        md += ["", f"This machine has {cores} physical cores; columns above that "
                   "use more workers than cores.", ""]

    method_rows = find(rows, experiment="C")
    if method_rows:
        md += [f"## C. Pool methods (processes, 1 MB chunks, {main_label})", "",
               "| Method | Workers | Time (s) | Merge (s) |", "|---|---|---|---|"]
        for row in method_rows:
            md.append(f"| {row['method']} | {row['workers']} | {row['total']:.3f} | {row['merge']:.4f} |")
        md.append("")

    thread_rows = find(rows, experiment="D")
    if thread_rows:
        serial_time = find(thread_rows, kind="serial")[0]["total"]
        worker_counts = sorted({row["workers"] for row in thread_rows if row["kind"] != "serial"})
        md += [f"## D. Threads vs processes (map, 4 MB chunks, {main_label})", "",
               "| Workers | Threads (s) | Processes (s) | Speed-up threads | Speed-up processes |",
               "|---|---|---|---|---|", f"| serial | {serial_time:.3f} | {serial_time:.3f} | 1.00 | 1.00 |"]
        for w in worker_counts:
            thread_time = find(thread_rows, kind="threads", workers=w)[0]["total"]
            proc_time = find(thread_rows, kind="processes", workers=w)[0]["total"]
            md.append(f"| {w} | {thread_time:.3f} | {proc_time:.3f} | "
                      f"{serial_time / thread_time:.2f} | {serial_time / proc_time:.2f} |")
        md.append("")

    breakdown_rows = find(rows, experiment="E")
    if breakdown_rows:
        md += [f"## E. Where the time goes ({main_label}, map, 4 MB chunks)", "",
               "| Version | Total | Start-up | Read | Parse | Transfer/wait | Merge |",
               "|---|---|---|---|---|---|---|"]
        for row in breakdown_rows:
            if row["kind"] == "serial":
                name = "serial"
            else:
                name = f"{row['workers']} worker{'s' if row['workers'] > 1 else ''}"
            stage_cells = " | ".join(f"{row[stage]:.3f}" for stage in STAGES)
            md.append(f"| {name} | {row['total']:.3f} | {stage_cells} |")
        md += ["", "Read and parse are for the busiest worker (workers run at the same time). "
                   "Transfer/wait is everything else: sending tasks, returning results, "
                   "and workers waiting at the end.", ""]

    with open(os.path.join(RESULTS, "tables.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def make_charts(rows, hw_line, main_lines):
    main_label = f"{main_lines:,} lines"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed - tables written, charts skipped "
              "(pip install matplotlib)")
        return

    colors = ["#257de0", "#f47230", "#00b894", "#f2a600", "#6a4ce2"]
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#e6e6e6", "font.size": 10,
                         "legend.frameon": False})

    def finish(fig, name):
        fig.text(0.01, 0.005, hw_line, fontsize=7.5, color="#666666")
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        fig.savefig(os.path.join(RESULTS, name), dpi=150)
        plt.close(fig)

    # A. speed-up and efficiency
    speedup_rows = find(rows, experiment="A")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
    worker_counts = sorted({row["workers"] for row in speedup_rows if row["kind"] == "processes"})
    for i, line_count in enumerate(sorted({row["lines"] for row in speedup_rows})):
        serial_time = find(speedup_rows, lines=line_count, kind="serial")[0]["total"]
        pts = sorted(find(speedup_rows, lines=line_count, kind="processes"),
                     key=lambda row: row["workers"])
        speedups = [serial_time / row["total"] for row in pts]
        efficiencies = [s / w for s, w in zip(speedups, worker_counts)]
        ax1.plot(worker_counts, speedups, marker="o", lw=2, color=colors[i], label=f"{line_count:,} lines")
        ax2.plot(worker_counts, efficiencies, marker="o", lw=2, color=colors[i], label=f"{line_count:,} lines")
    ax1.plot(worker_counts, worker_counts, ":", color="#666666", label="ideal")
    ax1.set(title="Speed-up vs serial", xlabel="Worker processes", ylabel="Speed-up")
    ax2.axhline(1, ls=":", color="#666666")
    ax2.set(title="Efficiency", xlabel="Worker processes", ylabel="Speed-up / workers",
            ylim=(0, 1.15))
    for ax in (ax1, ax2):
        ax.set_xticks(worker_counts)
    ax1.legend()
    finish(fig, "speedup.png")

    # E. time breakdown (stacked bars)
    breakdown_rows = find(rows, experiment="E")
    if breakdown_rows:
        fig, ax = plt.subplots(figsize=(8, 4))
        labels = []
        for row in breakdown_rows:
            if row["kind"] == "serial":
                labels.append("serial")
            else:
                labels.append(f"{row['workers']} worker{'s' if row['workers'] > 1 else ''}")
        bottom = [0.0] * len(breakdown_rows)
        for i, stage in enumerate(STAGES):
            vals = [row[stage] for row in breakdown_rows]
            ax.bar(labels, vals, 0.65, bottom=bottom, color=colors[i],
                   label=stage.replace("_", "/"), edgecolor="white", linewidth=1.5)
            bottom = [b + v for b, v in zip(bottom, vals)]
        ax.set(title=f"Where the time goes ({main_label})", ylabel="Seconds")
        ax.set_ylim(0, max(bottom) * 1.3)
        ax.grid(axis="x", visible=False)
        ax.legend(ncol=5, loc="upper center", fontsize=8.5)
        finish(fig, "breakdown.png")

    # B. chunk size x workers
    chunk_rows = find(rows, experiment="B")
    if chunk_rows:
        fig, ax = plt.subplots(figsize=(7, 4))
        worker_counts = sorted({row["workers"] for row in chunk_rows})
        for i, chunk_mb in enumerate(sorted({row["chunk_mb"] for row in chunk_rows})):
            totals = [find(chunk_rows, chunk_mb=chunk_mb, workers=w)[0]["total"] for w in worker_counts]
            ax.plot(worker_counts, totals, marker="o", lw=2, color=colors[i], label=f"{chunk_mb} MB chunks")
        ax.set(title=f"Chunk size and number of workers ({main_label})",
               xlabel="Worker processes", ylabel="Total time (s)")
        ax.set_xticks(worker_counts)
        ax.legend()
        finish(fig, "chunks.png")

    # D. threads vs processes
    thread_rows = find(rows, experiment="D")
    if thread_rows:
        fig, ax = plt.subplots(figsize=(7, 4))
        serial_time = find(thread_rows, kind="serial")[0]["total"]
        worker_counts = sorted({row["workers"] for row in thread_rows if row["kind"] != "serial"})
        for i, kind in enumerate(("processes", "threads")):
            totals = [find(thread_rows, kind=kind, workers=w)[0]["total"] for w in worker_counts]
            ax.plot(worker_counts, totals, marker="o", lw=2, color=colors[i], label=kind)
        ax.axhline(serial_time, ls=":", color="#666666", label="serial")
        ax.set(title=f"Threads vs processes ({main_label})", xlabel="Workers",
               ylabel="Total time (s)", ylim=(0, None))
        ax.set_xticks(worker_counts)
        ax.legend()
        finish(fig, "threads_vs_processes.png")

    # C. methods
    method_rows = find(rows, experiment="C")
    if method_rows:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar([row["method"] for row in method_rows], [row["total"] for row in method_rows],
               0.55, color=colors[0])
        for i, row in enumerate(method_rows):
            ax.text(i, row["total"], f"{row['total']:.3f} s", ha="center", va="bottom", fontsize=8.5)
        ax.set(title=f"Pool methods, {method_rows[0]['workers']} workers, 1 MB chunks",
               ylabel="Total time (s)")
        ax.set_ylim(0, max(row["total"] for row in method_rows) * 1.2)
        ax.grid(axis="x", visible=False)
        finish(fig, "methods.png")


# ----------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Run all benchmarks.")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--quick", action="store_true", help="small sizes, to test the set-up")
    args = ap.parse_args()

    if args.quick:
        sizes, workers, many = [50_000, 200_000], [1, 2, 4], [1, 2, 4, 8]
        chunk_sizes, main_lines = [0.25, 1, 4], 200_000
    else:
        sizes, workers, many = [250_000, 1_000_000, 2_000_000], [1, 2, 4, 8], [1, 2, 4, 8, 16]
        chunk_sizes, main_lines = [0.25, 1, 4, 16], 1_000_000

    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs("data", exist_ok=True)
    cores = physical_cores()
    hw = hardware(args.reps)
    with open(os.path.join(RESULTS, "hardware.txt"), "w", encoding="utf-8") as f:
        f.write(hw)
    print(hw)

    logs = {}
    for line_count in sizes:
        path = os.path.join("data", "access.log" if line_count == 1_000_000 else f"bench_{line_count}.log")
        if not os.path.exists(path):
            print(f"Generating {path} ...")
            generate(path, line_count, seed=334)
        logs[line_count] = path
    main_log = logs[main_lines]

    rows = []
    with open(os.path.join(RESULTS, "benchmark_raw.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["experiment", "lines", "kind", "workers", "chunk_mb", "method", "rep",
                         "total"] + STAGES + ["chunks"])

        print("\nA. speed-up against workers, for each log size")
        for line_count in sizes:
            measure_config(rows, writer, args.reps, "A", logs[line_count], line_count, "serial")
            for p in workers:
                measure_config(rows, writer, args.reps, "A", logs[line_count], line_count, "processes", p)

        print("\nB. chunk size x workers")
        for chunk_mb in chunk_sizes:
            for p in many:
                measure_config(rows, writer, args.reps, "B", main_log, main_lines, "processes", p, chunk_mb)

        print("\nC. pool methods")
        for method in ("map", "imap_unordered", "map_async"):
            measure_config(rows, writer, args.reps, "C", main_log, main_lines, "processes", 4, 1, method)

        print("\nD. threads vs processes (reuses serial & process baselines from A)")
        for row in find(rows, experiment="A", lines=main_lines):
            rows.append(dict(row, experiment="D"))
        for p in workers:
            measure_config(rows, writer, args.reps, "D", main_log, main_lines, "threads", p)

        # E reuses the 1M-line measurements from A (same settings)
        for row in find(rows, experiment="A", lines=main_lines):
            rows.append(dict(row, experiment="E"))

    write_tables(rows, cores, hw, main_lines)
    first = hw.splitlines()
    hw_line = (f"{first[0].split(':', 1)[1].strip()}, {cores} cores, "
               f"median of {args.reps} runs")
    make_charts(rows, hw_line, main_lines)
    print(f"\nDone. See {RESULTS}/tables.md and the charts in {RESULTS}/")


if __name__ == "__main__":
    main()
