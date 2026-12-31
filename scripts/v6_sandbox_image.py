"""Makes the local Docker image in which his programs can draw: Python 3.12 slim with numpy and matplotlib. Once, on this PC.

    python scripts/v6_sandbox_image.py             makes it, about two minutes, and prints its size
    python scripts/v6_sandbox_image.py --remove    takes it away again; then runs use the slim image, as before

Only the building uses the network. Every run stays without one, with all the flags that it had.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from muthis.v6.sandbox import SLIM, WITH_PLOTS  # noqa: E402

# numpy: BSD-3-Clause. matplotlib: its own licence, like that of Python. Fixed versions, so that the image of today is the image of tomorrow.
NUMPY, MATPLOTLIB = "2.3.5", "3.10.7"
# The list of fonts is made once here: without it the first figure of every run takes seconds longer.
FILE = f"""FROM {SLIM}
RUN pip install --no-cache-dir --only-binary=:all: numpy=={NUMPY} matplotlib=={MATPLOTLIB}
RUN MPLCONFIGDIR=/opt/mpl MPLBACKEND=agg python -c "import matplotlib.pyplot as p; p.plot([1]); p.savefig('/tmp/x.png')" && rm /tmp/x.png && chmod -R a+rX /opt/mpl
"""


def docker(*words: str, **more) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *words], capture_output=True, text=True, encoding="utf-8", errors="replace", **more)


def size(image: str) -> str:
    return docker("images", "--format", "{{.Size}}", image).stdout.strip() or "unknown size"


def main() -> int:
    if docker("info").returncode:
        print("Docker Desktop is closed. Open it and try again.")
        return 1
    if "--remove" in sys.argv:
        print("removed" if docker("rmi", WITH_PLOTS).returncode == 0 else "it was not there")
        return 0
    began = time.monotonic()
    made = docker("build", "-t", WITH_PLOTS, "-", input=FILE)
    if made.returncode:
        print(made.stderr[-1500:])
        return 1
    print(f"{WITH_PLOTS}: numpy {NUMPY}, matplotlib {MATPLOTLIB}, {size(WITH_PLOTS)} on the disk ({SLIM} has {size(SLIM)}, which it shares), made in {time.monotonic() - began:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
