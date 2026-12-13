"""
loganalysis.py - the analysis itself, shared by serial.py and parallel.py.

Both versions use exactly these functions; they differ only in WHO runs
analyse_chunk(): the serial version runs every chunk itself, one after
another; the parallel version hands the chunks to worker processes.

The pieces:
    make_chunks()    split the file into byte ranges that start and end on
                     line boundaries (no line is ever cut in half)
    analyse_chunk()  read one byte range and count everything in it
    merge()          add one chunk's counts into a running total
    make_report()    turn the final counts into the report
"""
import os
import threading
import time
from collections import Counter

TOP_N = 10


# ----------------------------------------------------------------------
# 1. Splitting the file
# ----------------------------------------------------------------------
def make_chunks(path, chunk_bytes):
    """Return a list of (start, end) byte ranges covering the whole file.

    We first cut the file every `chunk_bytes` bytes. A cut can land in the
    middle of a line, so each cut is moved FORWARD to just after the next
    newline character. Now every chunk starts at the beginning of a line and
    ends just after a newline, so each line belongs to exactly one chunk:
    none is lost, none is counted twice, none is cut in half.
    """
    size = os.path.getsize(path)
    if size == 0:
        return []
    bounds = [0]
    with open(path, "rb") as f:
        cut = chunk_bytes
        while cut < size:
            f.seek(cut)
            f.readline()                 # skip to the end of the line we landed in
            pos = f.tell()               # first byte of the next line
            if pos >= size:
                break
            if pos > bounds[-1]:         # a very long line can swallow a cut: skip it
                bounds.append(pos)
            cut += chunk_bytes
    bounds.append(size)
    return list(zip(bounds[:-1], bounds[1:]))


# ----------------------------------------------------------------------
# 2. Parsing one line
# ----------------------------------------------------------------------
def parse_line(line):
    """Return (hour, client, page, status, ms) or None if the line is malformed.

    A good line has 6 fields:  time client method page status ms
    e.g. 2026-12-01T10:15:42 10.4.17.201 GET /courses/csc334 200 87
    """
    parts = line.split()
    if len(parts) != 6:
        return None
    ts, client, _method, page, status, ms = parts
    if len(ts) != 19 or ts[10] != "T":
        return None
    try:
        hour = int(ts[11:13])
        status = int(status)
        ms = int(ms)
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 100 <= status <= 599 and ms >= 0):
        return None
    return hour, client, page, status, ms


# ----------------------------------------------------------------------
# 3. Counting
# ----------------------------------------------------------------------
def new_stats():
    """Empty counts. Everything is an integer, so adding counts in any order
    gives exactly the same total (no floating-point rounding)."""
    return {
        "lines": 0,                  # all lines, good or bad
        "malformed": 0,              # lines we skipped
        "pages": Counter(),          # requests per page
        "clients": Counter(),        # requests per client
        "hour_requests": Counter(),  # requests per hour
        "hour_errors": Counter(),    # responses with status >= 400 per hour
        "page_ms": Counter(),        # total response time per page (ms)
    }


def analyse_chunk(task):
    """WORKER FUNCTION: analyse bytes [start, end) of the file.

    task = (path, start, end). Returns the chunk's counts plus how long the
    reading and the parsing took, so we can see where the time goes.
    Only these small counts travel back to the main process, never the lines.
    """
    path, start, end = task

    t0 = time.perf_counter()
    with open(path, "rb") as f:
        f.seek(start)
        data = f.read(end - start)
    text = data.decode("utf-8", errors="replace")
    t1 = time.perf_counter()

    lines = text.split("\n")
    if lines and lines[-1] == "":    # the chunk ends with "\n": nothing after it
        lines.pop()

    stats = new_stats()
    stats["lines"] = len(lines)
    pages = stats["pages"]
    clients = stats["clients"]
    hour_requests = stats["hour_requests"]
    hour_errors = stats["hour_errors"]
    page_ms = stats["page_ms"]
    malformed_count = 0

    for line in lines:
        record = parse_line(line)
        if record is None:
            malformed_count += 1
            continue
        hour, client, page, status, ms = record
        pages[page] += 1
        clients[client] += 1
        hour_requests[hour] += 1
        if status >= 400:
            hour_errors[hour] += 1
        page_ms[page] += ms

    stats["malformed"] = malformed_count
    t2 = time.perf_counter()

    # which worker did this: process id + thread id (threads share one process)
    worker = f"{os.getpid()}-{threading.get_ident()}"
    return {"stats": stats, "read": t1 - t0, "parse": t2 - t1, "worker": worker}


def merge(total, part):
    """Add the counts of one chunk (`part`) into `total`."""
    total["lines"] += part["lines"]
    total["malformed"] += part["malformed"]
    for key in ("pages", "clients", "hour_requests", "hour_errors", "page_ms"):
        total[key].update(part[key])      # Counter.update ADDS the counts
    return total


# ----------------------------------------------------------------------
# 4. The report
# ----------------------------------------------------------------------
def top(counter, n=TOP_N):
    """The n biggest entries; ties broken by name so the order is always the same."""
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))[:n]


def make_report(stats):
    hours = []
    for hour in range(24):
        req = stats["hour_requests"][hour]
        err = stats["hour_errors"][hour]
        hours.append({
            "hour": hour,
            "requests": req,
            "errors": err,
            "error_rate_percent": round(100 * err / req, 2) if req else 0.0,
        })

    avg_ms = {
        page: round(stats["page_ms"][page] / count, 2)
        for page, count in stats["pages"].items()
    }
    slowest = sorted(avg_ms.items(), key=lambda item: (-item[1], item[0]))[:TOP_N]

    return {
        "total_lines": stats["lines"],
        "valid_lines": stats["lines"] - stats["malformed"],
        "malformed_lines": stats["malformed"],
        "top_pages": [{"page": page, "requests": count} for page, count in top(stats["pages"])],
        "busiest_clients": [{"client": client, "requests": count} for client, count in top(stats["clients"])],
        "errors_per_hour": hours,
        "slowest_endpoints": [
            {"page": page, "avg_ms": avg, "requests": stats["pages"][page]}
            for page, avg in slowest
        ],
    }


def report_text(report):
    """The report as readable text."""
    out = [
        f"Lines: {report['total_lines']:,} total, {report['valid_lines']:,} valid, "
        f"{report['malformed_lines']:,} malformed (skipped)",
        "",
        "Top pages:",
    ]
    out += [f"  {entry['requests']:>9,}  {entry['page']}" for entry in report["top_pages"]]
    out += ["", "Busiest clients:"]
    out += [f"  {entry['requests']:>9,}  {entry['client']}" for entry in report["busiest_clients"]]
    out += ["", "Errors per hour (status >= 400):", "  hour   requests   errors   rate"]
    out += [
        f"  {entry['hour']:>4}  {entry['requests']:>9,}  {entry['errors']:>7,}  {entry['error_rate_percent']:>5.2f}%"
        for entry in report["errors_per_hour"]
    ]
    out += ["", "Slowest endpoints (average response time):"]
    out += [
        f"  {entry['avg_ms']:>8.2f} ms  {entry['page']}  ({entry['requests']:,} requests)"
        for entry in report["slowest_endpoints"]
    ]
    return "\n".join(out) + "\n"


def save_report(report, prefix):
    """Write <prefix>.json (exact, for verification) and <prefix>.txt (readable)."""
    import json
    os.makedirs(os.path.dirname(os.path.abspath(prefix)), exist_ok=True)
    with open(prefix + ".json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, sort_keys=True)
    with open(prefix + ".txt", "w", encoding="utf-8") as f:
        f.write(report_text(report))
