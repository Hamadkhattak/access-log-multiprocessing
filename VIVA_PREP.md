# Viva preparation: Project 3

All three partners should be able to answer these without looking at the code; the examiner can ask anyone about any part. All numbers below are filled from `results/tables.md`.

## The design

**Walk me through the program.**
The main process cuts the file into byte ranges on line boundaries. A Pool of worker processes each read their own range, parse the lines and count pages, clients, hours, errors and response times. They send back only these counts. The main process adds them up and builds the report.

**How do you make sure no line is cut in half, lost or counted twice?**
After cutting every N bytes, each cut is moved forward to just after the next newline (`f.seek(cut)`, `f.readline()`, `f.tell()`). So every chunk starts at the start of a line and ends after a newline, and every line is in exactly one chunk. `verify.py` proves it: the line count equals an independent newline count. A naive split without this step is shown to give wrong counts (more lines and many extra malformed ones).

**Why split by bytes and not by lines?**
To split by lines you must first read the whole file to find where each line starts, which is serial work before any parallel work. A byte position needs one seek.

**Why does each worker read the file itself instead of the main process sending lines?**
Sending data between processes means pickling it, which costs more than parsing it. Sending only "start, end" is a few bytes.

**What does a worker send back?**
Small Counters (requests per page, client, hour; errors per hour; total ms per page), a few kilobytes, not the lines.

**Why is the parallel report exactly equal to the serial one?**
Everything is an integer count, and adding integers gives the same total in any order. The average response time is computed once at the end from the totals. Ties in top-10 lists are sorted by name.

## multiprocessing

**Why processes and not threads?**
Python's Global Interpreter Lock (GIL) lets only one thread run Python code at a time. Parsing is pure Python, so threads take turns and do not speed it up. Measured (1M lines, 4 MB chunks): 4 threads 3.380 s (S = 0.75) vs 4 processes 1.040 s (S = 2.43). Each process has its own interpreter and its own GIL.

**When would threads be fine?**
When the work waits on I/O (network, disk), because the GIL is released while waiting.

**map vs imap_unordered vs map_async?**
`map` waits for all results and returns them in order. `imap_unordered` gives each result as soon as any worker finishes, so we merge while others still work. `map_async` returns immediately and we call `.get()` later, so the main process could do something else meanwhile. Same report from all three; times (4 workers, 1 MB chunks): `map` 0.692 s / `imap_unordered` 0.629 s / `map_async` 0.712 s.

**What is `chunksize=1` in `pool.map`?**
It means "give a worker one of my chunks at a time". Without it, Pool would bundle several of our chunks together, and `--chunk-mb` would no longer be the real unit of work.

**Why `if __name__ == "__main__":`?**
On Windows, worker processes start by importing the script again ("spawn"). Without the guard, each worker would try to create its own Pool.

## Performance

**Where does the time go?**
Mostly parsing (93.8% in serial: 2.369 s out of 2.526 s), reading only 3.1% (0.078 s), so the job is CPU-bound and worth parallelising. With more workers, start-up and transfer/wait grow (39.0% combined at 8 workers).

**Why doesn't speed-up keep growing?**
(1) Only 10 physical cores; more workers just share them. (2) Pool start-up grows with workers (a new Python interpreter each on Windows: 0.116 s at 8 workers). (3) Load imbalance at the end: with few chunks, some workers finish early and wait. (4) Serial parts: splitting, merging, the report.

**More workers than cores?**
Measured in table B: 16 workers was slower than 8 workers on 1 MB (0.654 s vs 0.604 s), 4 MB (0.676 s vs 0.556 s), and 16 MB (0.839 s vs 0.749 s) chunks, because the processes compete for the 10 physical cores and each extra worker costs start-up time.

**Small vs large chunks?**
Small chunks: good balance, more overhead per task. Large chunks: little overhead, but with few chunks some workers sit idle at the end. Best here: 4 MB (`0.556 s` at 8 workers, `0.637 s` at 4 workers).

**What if the disk was the bottleneck?**
Then extra workers would wait for the disk and add no speed. In our runs the file is in the OS cache after the first read, so reading is cheap; on a cold, slow disk it would not be.

**What did you give up?**
Simplicity of line-by-line reading, in exchange for byte-range splitting that needs no serial pre-pass. We also do not report "first/last request time" per client, so order never matters. If we had to, min/max timestamps would keep it order-independent.

## Live demo (5 minutes)

1. **A:** `python generate_logs.py` (1M lines, seed 334, malformed count shown), then `python serial.py data/access.log`.
2. **B:** `python parallel.py data/access.log --workers 4`: same line counts, lower time. Then `--threads`, which is slower.
3. **A:** `python verify.py --skip-main` (29 PASS lines, including the naive split being caught).
4. **C:** open `speedup.png` and `breakdown.png`; one sentence on why speed-up stops growing.

Rotate once in rehearsal so each person can present every part.
