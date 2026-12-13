"""
generate_logs.py - make a realistic web-server access log for testing.

Usage:
    python generate_logs.py                      # 1,000,000 lines -> data/access.log
    python generate_logs.py --lines 200000 --out data/small.log
    python generate_logs.py --lines 1000000 --seed 334

Each good line looks like:
    2026-12-01T10:15:42 10.4.17.201 GET /courses/csc334 200 87
    <time>              <client>    <method> <page> <status> <response ms>

About 0.5% of lines are damaged on purpose (cut short, missing fields,
non-numeric status, random garbage, empty lines) so the analysis must
count and skip them instead of crashing.

The same --seed always gives exactly the same file.
"""
import argparse
import os
import random

# (page, popularity weight, typical response time in ms)
PAGES = [
    ("/", 120, 25), ("/login", 60, 40), ("/logout", 15, 15),
    ("/dashboard", 70, 90), ("/courses", 50, 60),
    ("/courses/csc334", 35, 70), ("/courses/csc301", 25, 70),
    ("/courses/mth104", 20, 70), ("/timetable", 45, 55),
    ("/results", 30, 160), ("/results/transcript", 12, 420),
    ("/library", 18, 50), ("/library/search", 22, 380),
    ("/admissions", 25, 45), ("/admissions/apply", 10, 260),
    ("/fees", 20, 80), ("/fees/challan", 14, 310),
    ("/news", 30, 35), ("/events", 16, 40), ("/contact", 8, 20),
    ("/api/grades", 28, 210), ("/api/attendance", 26, 180),
    ("/api/notifications", 40, 30), ("/api/report", 6, 900),
    ("/static/style.css", 90, 5), ("/static/app.js", 85, 8),
    ("/static/logo.png", 80, 6), ("/favicon.ico", 55, 3),
    ("/old-portal", 5, 30), ("/robots.txt", 10, 2),
]
METHODS = (["GET"] * 90) + (["POST"] * 9) + ["PUT"]
# Share of traffic per hour of the day (more during university hours).
HOUR_WEIGHTS = [2, 1, 1, 1, 1, 2, 4, 7, 10, 12, 13, 13, 12, 12, 11, 10, 9, 8, 8, 9, 9, 7, 5, 3]
DATE = "2026-12-01"
MALFORMED_SHARE = 0.005


def make_clients(rng, n=3000):
    """n client IP addresses; a few of them (bots, labs) are very busy."""
    ips = [f"10.{rng.randint(0, 31)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
           for _ in range(n)]
    weights = [1.0 / (i + 1) ** 0.8 for i in range(n)]   # long-tail popularity
    return ips, weights


def status_for(rng, page, hour):
    r = rng.random()
    if page == "/old-portal":
        return 404 if r < 0.7 else 301
    # the server struggles a bit at the busiest hours (10:00-13:59)
    server_error = 0.04 if 10 <= hour <= 13 else 0.01
    if r < server_error:
        return rng.choice([500, 502, 503])
    if r < server_error + 0.03:
        return rng.choice([401, 403, 404])
    if page.startswith("/static") and r < 0.35:
        return 304
    return 200


def damage(rng, line):
    """Turn a good line into one of several kinds of malformed line."""
    kind = rng.randint(0, 4)
    if kind == 0:                         # cut short (half-written line)
        return line[: rng.randint(1, line.rfind(" "))]   # always loses a field
    if kind == 1:                         # a field missing
        parts = line.split()
        del parts[rng.randint(0, len(parts) - 1)]
        return " ".join(parts)
    if kind == 2:                         # status is not a number
        parts = line.split()
        parts[4] = "2O0"
        return " ".join(parts)
    if kind == 3:                         # random garbage
        return "".join(rng.choice("abcxyz#@!%&*0123456789 ") for _ in range(rng.randint(5, 60)))
    return ""                             # empty line


def generate(path, lines, seed):
    """Write the log. Returns how many malformed lines were written."""
    rng = random.Random(seed)
    clients, client_w = make_clients(rng)
    pages = [p[0] for p in PAGES]
    page_w = [p[1] for p in PAGES]
    latency = {p[0]: p[2] for p in PAGES}

    # how many lines fall in each hour
    total_w = sum(HOUR_WEIGHTS)
    per_hour = [lines * w // total_w for w in HOUR_WEIGHTS]
    per_hour[10] += lines - sum(per_hour)          # put the rounding remainder somewhere

    malformed = 0
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for hour, n in enumerate(per_hour):
            seconds = sorted(rng.randrange(3600) for _ in range(n))
            who = rng.choices(clients, client_w, k=n)
            what = rng.choices(pages, page_w, k=n)
            out = []
            for sec, ip, page in zip(seconds, who, what):
                ts = f"{DATE}T{hour:02d}:{sec // 60:02d}:{sec % 60:02d}"
                ms = max(1, int(rng.gauss(latency[page], latency[page] * 0.3)))
                line = (f"{ts} {ip} {rng.choice(METHODS)} {page} "
                        f"{status_for(rng, page, hour)} {ms}")
                if rng.random() < MALFORMED_SHARE:
                    line = damage(rng, line)
                    malformed += 1
                out.append(line)
            f.write("\n".join(out) + "\n")
    return malformed


def main():
    ap = argparse.ArgumentParser(description="Generate a test access log.")
    ap.add_argument("--lines", type=int, default=1_000_000)
    ap.add_argument("--seed", type=int, default=334)
    ap.add_argument("--out", default=os.path.join("data", "access.log"))
    args = ap.parse_args()

    bad = generate(args.out, args.lines, args.seed)
    size_mb = os.path.getsize(args.out) / 1e6
    print(f"Wrote {args.lines:,} lines ({size_mb:.1f} MB) to {args.out}, "
          f"seed {args.seed}, {bad:,} malformed on purpose")


if __name__ == "__main__":
    main()
