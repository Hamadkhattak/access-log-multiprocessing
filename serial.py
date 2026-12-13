"""
serial.py - serial baseline: analyse the log with ONE process.

Usage:
    python serial.py data/access.log
    python serial.py data/access.log --out reports/serial_report

It uses the same chunks and the same analyse_chunk() as the parallel
version, but runs them one after another, so the only difference between
the two programs is who does the work.
Writes <out>.json and <out>.txt and prints a time breakdown.
"""
import argparse
import os
import time

from loganalysis import make_chunks, analyse_chunk, new_stats, merge, make_report, save_report


def run_serial(path, chunk_mb=4):
    """Analyse the file serially. Returns (report, timings in seconds)."""
    t_start = time.perf_counter()

    t0 = time.perf_counter()
    chunks = make_chunks(path, int(chunk_mb * 1024 * 1024))
    t_split = time.perf_counter() - t0

    total = new_stats()
    read = parse = t_merge = 0.0
    for start, end in chunks:
        result = analyse_chunk((path, start, end))
        read += result["read"]
        parse += result["parse"]
        t0 = time.perf_counter()
        merge(total, result["stats"])
        t_merge += time.perf_counter() - t0

    t0 = time.perf_counter()
    report = make_report(total)
    t_report = time.perf_counter() - t0

    t_total = time.perf_counter() - t_start
    timings = {"total": t_total, "split": t_split, "startup": 0.0, "read": read,
               "parse": parse, "transfer_wait": 0.0, "merge": t_merge,
               "report": t_report, "chunks": len(chunks)}
    return report, timings


def print_timings(timings):
    print(f"Total {timings['total']:.3f} s  |  split {timings['split']:.3f}  startup {timings['startup']:.3f}  "
          f"read {timings['read']:.3f}  parse {timings['parse']:.3f}  "
          f"transfer/wait {timings['transfer_wait']:.3f}  merge {timings['merge']:.3f}  "
          f"report {timings['report']:.3f}  ({timings['chunks']} chunks)")


def main():
    ap = argparse.ArgumentParser(description="Serial log analysis (baseline).")
    ap.add_argument("logfile")
    ap.add_argument("--chunk-mb", type=float, default=4, help="chunk size in MB (default 4)")
    ap.add_argument("--out", default=os.path.join("reports", "serial_report"))
    args = ap.parse_args()

    report, timings = run_serial(args.logfile, args.chunk_mb)
    save_report(report, args.out)
    print(f"Report written to {args.out}.json and {args.out}.txt")
    print(f"Lines: {report['total_lines']:,}  malformed: {report['malformed_lines']:,}")
    print_timings(timings)


if __name__ == "__main__":
    main()
