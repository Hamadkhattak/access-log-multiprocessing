# Design Note: Access-Log Analytics with multiprocessing

**Group (3):** [names, registration numbers]  **Hardware:** 13th Gen Intel(R) Core(TM) i5-1345U, 10 physical cores / 12 logical CPUs, 15.7 GiB RAM, Windows 11, Python 3.14.4 (from `results/hardware.txt`)

## 1. Chosen design

**Pipeline.** The main process splits the file into byte ranges, a `Pool` of worker processes analyses one range each, and the main process merges their counts into the report. The serial baseline runs the *same* `analyse_chunk()` on the *same* ranges one after another, so the two versions differ only in who does the work.

**Splitting by bytes, on line boundaries.** We cut the file every *chunk size* bytes, then move each cut forward to just after the next newline. Every chunk therefore starts at the beginning of a line and ends after a newline, so a line can never be split between two chunks, lost, or counted twice. The main process never reads the file's contents (it only seeks); each worker reads only its own range. Memory use stays at about one chunk per worker, whatever the file size.

**What workers return.** A small summary, not lines: integer counters per page, client and hour, plus total response time per page. About 3,000 clients and 30 pages means a few kilobytes per chunk instead of megabytes of text, so little time is spent passing data back.

**Merging.** Counts are added with `Counter.update`. Addition of integers gives the same result in any order, so `imap_unordered` can merge results as they arrive. Averages are computed once at the end from the integer totals, so there is no floating-point rounding difference between versions. Ties in the top-10 lists are broken by name, so the ordering is fixed.

**Malformed lines.** A line is valid only with 6 fields, a timestamp of the right shape, a numeric status from 100 to 599 and a non-negative response time. Anything else is counted as malformed and skipped, never fatal.

**Correctness evidence.** `verify.py`: 35/35 checks pass. Reports are identical across 1–8 processes, threads, all three pool methods, and chunks from 100 bytes to larger than the file. They also hold for a file with a 5 KB line, empty lines, no final newline, CRLF line endings, and an empty file. Line counts match an independent newline count, and malformed counts match the generator. A deliberately naive split (no newline adjustment) is detected as wrong.

## 2. Alternatives rejected

- **Splitting by line number.** This needs one pass over the whole file to find line starts before any parallel work begins, which is a serial bottleneck. Byte ranges need only one seek per cut.
- **Main process reads the file and sends lines to workers.** Every line would be pickled and sent between processes, costing more than parsing it. Workers reading their own range avoids this.
- **Threads.** Measured (1M lines, 4 MB chunks): 3.380 s (S = 0.75) with 4 threads vs 1.040 s (S = 2.43) with 4 processes. Python's Global Interpreter Lock lets only one thread run Python code at a time, so parsing (pure Python) does not speed up with threads and even slows down due to thread contention.
- **Reading the whole file into memory in one go.** Fast for 55 MB, but memory then grows with the file. Chunks keep memory bounded.

## 3. Where the time goes (bottleneck)

From Table E and `breakdown.png` (1,000,000 lines, 4 MB chunks): in serial (`2.526 s`), parsing is 93.8% (`2.369 s`) and reading is only 3.1% (`0.078 s`), so the job is CPU-bound and worth parallelising. With 8 workers (`1.066 s`), start-up (`0.116 s`, 10.9%) and transfer/wait (`0.300 s`, 28.1%) grow to 39.0% of total time.

- On 1,000,000 lines (Table A), speed-up plateaus around 4–8 workers (S = 2.43 at 4 workers, 2.37 at 8 workers; on 2,000,000 lines it reaches S = 3.00 at 8 workers), well below the 10 physical cores because process spawn, IPC/waiting, and shared memory/hybrid core limits dominate once parse time drops below ~0.7 s. In Table B, 16 workers (> 10 physical cores) is slower than 8 workers on 1 MB, 4 MB, and 16 MB chunks (`0.676 s` vs `0.556 s` at 4 MB).
- Pool start-up costs 0.116 s with 8 workers (vs 0.018 s for 1 and 0.073 s for 4). On Windows each worker starts a fresh Python interpreter ("spawn"), so start-up grows with the number of workers.
- Reading is a small share because the file is in the operating system's cache after the first run. On a cold disk, reading would take a larger share, and extra workers would then compete for the disk.
- Estimated serial fraction (Amdahl): S(p) = 1 / (s + (1 − s)/p) solved for s on 1,000,000 lines (Table A) gives s ≈ 0.215 at p = 4 (S = 2.43) and s ≈ 0.339 at p = 8 (S = 2.37), or s ≈ 0.238 on 2,000,000 lines at p = 8 (S = 3.00).

## 4. Trade-offs and recommendation

- **Chunk size.** Small chunks balance the load (no worker sits idle at the end) but add per-task overhead (`0.25 MB` took `1.307–2.019 s`). Large chunks have little overhead, but with few chunks (`16 MB` = only 4 chunks for 55.6 MB) some workers finish early and wait (`0.749–0.839 s` at 8–16 workers). From Table B: 4 MB was best (`0.556 s` at 8 workers, `0.637 s` at 4 workers), closely followed by 1 MB (`0.604 s` at 8 workers).
- **map vs imap_unordered vs map_async.** All give identical reports. `imap_unordered` overlaps merging with work, and in Table C (4 workers, 1 MB chunks) it was fastest at `0.629 s` (merge `0.0478 s`) vs `map` `0.692 s` and `map_async` `0.712 s`, a ~9% gain.
- **Order.** The report needs no "first" or "last" request, so line order is never needed and results can be merged in any order. If it were needed, using the earliest and latest timestamp (min/max) would keep it order-independent.
- **Recommendation to the web team:** Use 4–8 worker processes with 1–4 MB chunks and `imap_unordered`: on 1M lines, 4 workers in Table A is 2.43× faster than serial (`1.040 s` vs `2.526 s`, and 4 MB / 8 workers reaches `0.556 s` in Table B); on 2M lines, 8 workers is 3.00× faster (`1.744 s` vs `5.237 s`). More workers than the 10 physical cores (16) adds spawn overhead and slows down.
