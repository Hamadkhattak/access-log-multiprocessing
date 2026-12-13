"""
verify.py - prove that the parallel report equals the serial report EXACTLY.

Usage:
    python verify.py              # all tests, including the main 1M-line log if it exists
    python verify.py --skip-main  # only the small test files (fast)

Checks:
  * The parallel report (every method, many worker counts, many chunk sizes,
    threads too) is identical to the serial report.
  * No line is lost or counted twice: the report's line count equals a count
    of the lines made in a completely different way (counting newlines).
  * Malformed lines are counted, not crashed on: the count equals the number
    the generator damaged on purpose.
  * Awkward files: chunks of a few hundred bytes (cuts land mid-line), a file
    without a final newline, a line longer than a whole chunk, empty lines,
    Windows line endings (CRLF), an empty file, more workers than chunks.

Results are printed and saved to results/verify_log.txt.
"""
import argparse
import datetime
import os
import sys

from generate_logs import generate
from serial import run_serial
from parallel import run_parallel
from loganalysis import analyse_chunk, new_stats, merge, make_report

DATA = "data"
LOG_PATH = os.path.join("results", "verify_log.txt")
MB = 1024 * 1024
passed = failed = 0
log_lines = []


def say(text=""):
    print(text, flush=True)
    log_lines.append(text)


def check(ok, label):
    global passed, failed
    if ok:
        passed += 1
        say(f"   PASS  {label}")
    else:
        failed += 1
        say(f"   FAIL  {label}")


def count_lines_independently(path):
    """Count lines by counting newline bytes: no chunking, no parsing."""
    with open(path, "rb") as f:
        data = f.read()
    n = data.count(b"\n")
    if data and not data.endswith(b"\n"):
        n += 1                       # last line has no newline after it
    return n


def compare_all(path, name, configs, expected_malformed=None):
    """Serial report vs parallel report for every (workers, chunk_bytes, method, threads)."""
    say(f"== {name}  ({os.path.getsize(path):,} bytes)")
    ref, _ = run_serial(path)
    real_lines = count_lines_independently(path)
    check(ref["total_lines"] == real_lines,
          f"serial counts {ref['total_lines']:,} lines; newline count says {real_lines:,}")
    if expected_malformed is not None:
        check(ref["malformed_lines"] == expected_malformed,
              f"malformed lines {ref['malformed_lines']:,}; generator damaged {expected_malformed:,}")
    for workers, chunk_bytes, method, threads in configs:
        rep, t = run_parallel(path, workers, chunk_bytes / (1024 * 1024), method, threads)
        kind = "threads" if threads else "processes"
        check(rep == ref, f"{workers} {kind:9s} {method:14s} chunk {chunk_bytes:>9,} B "
                          f"({t['chunks']} chunks) == serial")


def write_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)


def main():
    ap = argparse.ArgumentParser(description="Correctness check: parallel == serial.")
    ap.add_argument("--skip-main", action="store_true", help="skip the big data/access.log test")
    args = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    os.makedirs("results", exist_ok=True)
    say(f"Correctness check  {datetime.datetime.now():%Y-%m-%d %H:%M}")
    say()

    # 1. A generated log, cut into many different chunk sizes.
    small = os.path.join(DATA, "test_small.log")
    bad = generate(small, 20_000, seed=7)
    configs = []
    for workers in (1, 2, 3, 4, 8):
        configs.append((workers, 997, "map", False))          # cuts land mid-line
    for chunk in (100, 4096, 65_536, 10_000_000):              # tiny ... bigger than the file
        configs.append((4, chunk, "map", False))
    configs += [(4, 3000, "imap_unordered", False), (4, 3000, "map_async", False),
                (4, 3000, "map", True)]
    compare_all(small, "generated log, 20,000 lines", configs, expected_malformed=bad)

    # 2. Hand-made awkward file.
    good = "2026-12-01T09:00:0{} 10.0.0.{} GET /page{} 200 {}\n"
    lines = [good.format(i % 10, i % 7, i % 3, 10 + i) for i in range(40)]
    long_line = "2026-12-01T09:00:00 10.0.0.9 GET /" + "x" * 5000 + " 200 5\n"
    text = "\n\n" + "".join(lines[:20]) + long_line + "garbage line\n" + "".join(lines[20:])
    text = text.rstrip("\n")                                     # no final newline
    awkward = os.path.join(DATA, "test_awkward.log")
    write_bytes(awkward, text.encode())
    compare_all(awkward, "awkward file: empty lines, 5 KB line, garbage, no final newline",
                [(2, 50, "map", False), (3, 333, "imap_unordered", False),
                 (8, 1000, "map", False), (4, 7000, "map_async", False)],
                expected_malformed=3)

    # 3. Windows line endings.
    crlf = os.path.join(DATA, "test_crlf.log")
    write_bytes(crlf, "".join(lines).replace("\n", "\r\n").encode())
    compare_all(crlf, "Windows line endings (CRLF)",
                [(3, 200, "map", False), (4, 128, "imap_unordered", False)],
                expected_malformed=0)

    # 4. Empty file.
    empty = os.path.join(DATA, "test_empty.log")
    write_bytes(empty, b"")
    compare_all(empty, "empty file", [(4, 1000, "map", False)], expected_malformed=0)

    # 5. The checker must be able to FAIL.
    say("== the checker catches mistakes")
    ref, _ = run_serial(small)
    #  (a) a broken split that cuts every 997 bytes WITHOUT moving to a newline
    size = os.path.getsize(small)
    total = new_stats()
    for start in range(0, size, 997):
        merge(total, analyse_chunk((small, start, min(start + 997, size)))["stats"])
    broken = make_report(total)
    check(broken != ref, f"naive split (lines cut in half) is detected: it finds "
                         f"{broken['total_lines']:,} lines and {broken['malformed_lines']:,} "
                         f"malformed instead of {ref['total_lines']:,} and {ref['malformed_lines']:,}")
    #  (b) a different log must give a different report
    other = os.path.join(DATA, "test_other.log")
    generate(other, 20_000, seed=8)
    check(run_serial(other)[0] != ref, "a log made with another seed gives a different report")

    # 6. The real 1,000,000-line log.
    main_log = os.path.join(DATA, "access.log")
    if not args.skip_main and os.path.exists(main_log):
        compare_all(main_log, "main log data/access.log",
                    [(2, 4 * MB, "map", False), (4, 4 * MB, "map", False),
                     (8, 1 * MB, "imap_unordered", False), (4, 16 * MB, "map_async", False),
                     (4, 4 * MB, "map", True)])
    elif not args.skip_main:
        say("== main log: data/access.log not found (run generate_logs.py first) - skipped")

    say()
    say(f"Summary: {passed} passed, {failed} failed")
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print(f"(saved to {LOG_PATH})")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
