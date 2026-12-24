"""T7's atlas cut: fixed maps of every subject and their regions (atlas/README.md).

Every computation runs on one thread. t-SNE's gradient sums in whatever order its threads
finish, so the same seed gives a different map on a machine with a different number of cores
(2026-09-28: 1 thread and 14 threads gave maps up to 6.6 map units apart, each repeatable). The
thread counts are fixed here, before numpy or any library that reads them is imported.
"""

import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
              "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_name] = "1"
