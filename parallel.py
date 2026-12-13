"""
parallel.py - parallel log analysis with Python multiprocessing.

Usage:
    python parallel.py data/access.log                          # 4 workers, 4 MB chunks, map
    python parallel.py data/access.log --workers 8 --chunk-mb 1
    python parallel.py data/access.log --method imap_unordered
    python parallel.py data/access.log --method map_async
    python parallel.py data/access.log --threads                # threads instead of processes

How it works:
  1. The main process splits the file into byte ranges on line boundaries
     (make_chunks). It does NOT read the file's contents.
  2. A Pool of worker processes runs analyse_chunk() on the ranges. Each
     worker opens the file and reads only its own range.
  3. Each worker sends back small counts (not the lines), which the main
     process adds together (merge) and turns into the report.

Writes <out>.json and <out>.txt and prints a time breakdown.
"""
import argparse
import os
import time
from multiprocessing import Pool
from multiprocessing.pool import ThreadPool

from loganalysis import make_chunks, analyse_chunk, new_stats, merge, make_report, save_report
from serial import print_timings

METHODS = ("map", "imap_unordered", "map_async")


def run_parallel(path, workers=4, chunk_mb=4, method="map", threads=False):
    """Analyse the file with `workers` processes (or threads).
    Returns (report, timings in seconds)."""
    t_start = time.perf_counter()

    # Step 1: Split the file into byte ranges on line boundaries
    t0 = time.perf_counter()
    chunks = make_chunks(path, int(chunk_mb * 1024 * 1024))
    tasks = [(path, start, end) for start, end in chunks]
    t_split = time.perf_counter() - t0

    # Step 2: Run worker pool on the byte-range tasks
    t0 = time.perf_counter()
    pool = ThreadPool(workers) if threads else Pool(workers)
    t_startup = time.perf_counter() - t0

    total = new_stats()
    t_merge = 0.0
    results = []
    # chunksize=1: hand out one of OUR chunks at a time, so --chunk-mb really
    # is the unit of work a worker gets.
    if method == "map":
        results = pool.map(analyse_chunk, tasks, chunksize=1)
    elif method == "map_async":
        results = pool.map_async(analyse_chunk, tasks, chunksize=1).get()
    elif method == "imap_unordered":
        # results arrive as soon as any worker finishes: merge while others work
        for r in pool.imap_unordered(analyse_chunk, tasks, chunksize=1):
            results.append(r)
            t0 = time.perf_counter()
            merge(total, r["stats"])
            t_merge += time.perf_counter() - t0
    else:
        raise ValueError(f"unknown method {method!r}")
    pool.close()
    pool.join()

    # Step 3: Merge chunk results into the global totals
    if method != "imap_unordered":
        t0 = time.perf_counter()
        for r in results:
            merge(total, r["stats"])
        t_merge += time.perf_counter() - t0

    # Step 4: Build the final report
    t0 = time.perf_counter()
    report = make_report(total)
    t_report = time.perf_counter() - t0
    t_total = time.perf_counter() - t_start

    # Workers run at the same time, so what matters is the BUSIEST worker:
    # add up read and parse time per worker and take the largest.
    worker_read = {}
    worker_parse = {}
    for result in results:
        worker_id = result["worker"]
        worker_read[worker_id] = worker_read.get(worker_id, 0.0) + result["read"]
        worker_parse[worker_id] = worker_parse.get(worker_id, 0.0) + result["parse"]

    busiest_read = 0.0
    busiest_parse = 0.0
    busiest_total = -1.0
    for worker_id in worker_read:
        worker_time = worker_read[worker_id] + worker_parse[worker_id]
        if worker_time > busiest_total:
            busiest_total = worker_time
            busiest_read = worker_read[worker_id]
            busiest_parse = worker_parse[worker_id]

    # Everything else: sending tasks, pickling results back, workers waiting
    # for work or for each other at the end.
    other = t_total - (t_split + t_startup + busiest_read + busiest_parse + t_merge + t_report)
    timings = {"total": t_total, "split": t_split, "startup": t_startup, "read": busiest_read,
               "parse": busiest_parse, "transfer_wait": max(other, 0.0), "merge": t_merge,
               "report": t_report, "chunks": len(chunks)}
    return report, timings


def main():
    ap = argparse.ArgumentParser(description="Parallel log analysis with multiprocessing.")
    ap.add_argument("logfile")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--chunk-mb", type=float, default=4, help="chunk size in MB (default 4)")
    ap.add_argument("--method", choices=METHODS, default="map")
    ap.add_argument("--threads", action="store_true", help="use threads instead of processes")
    ap.add_argument("--out", default=os.path.join("reports", "parallel_report"))
    args = ap.parse_args()

    report, t = run_parallel(args.logfile, args.workers, args.chunk_mb,
                             args.method, args.threads)
    save_report(report, args.out)
    kind = "threads" if args.threads else "processes"
    print(f"{args.workers} {kind}, {args.method}, {args.chunk_mb} MB chunks")
    print(f"Report written to {args.out}.json and {args.out}.txt")
    print(f"Lines: {report['total_lines']:,}  malformed: {report['malformed_lines']:,}")
    print_timings(t)


# On Windows, worker processes start by importing this file again; this
# guard stops each of them from starting a pool of its own.
if __name__ == "__main__":
    main()
