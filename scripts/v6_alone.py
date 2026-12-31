"""One measurement at a time on this laptop. Waits until the other lane is done, keeps 127.0.0.1:47613 open, runs a command.

    python scripts/v6_alone.py python scripts/v6_joint.py --times 2
    python scripts/v6_alone.py --minutes 35 python scripts/v6_endure.py

The command is stopped after its minutes (20 when nothing is said), so that nobody waits for ever.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time

PORT = 47613


def lease(wait_s: float = 1800.0) -> socket.socket:
    """The open port. Close it afterwards. Raises TimeoutError when the other lane keeps it for so long."""
    end, told = time.monotonic() + wait_s, False
    while True:
        server = socket.socket()
        server.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
        try:
            server.bind(("127.0.0.1", PORT))
            server.listen()
            return server
        except OSError:
            server.close()
            if time.monotonic() > end:
                raise TimeoutError("the other lane still measures") from None
            if not told:
                print("waiting for the other lane", flush=True)
                told = True
            time.sleep(0.1)                     # the other lane asks again as soon as it has let go


def main() -> int:
    words, minutes = sys.argv[1:], 20.0
    if words[:1] == ["--minutes"]:
        minutes, words = float(words[1]), words[2:]
    if not words:
        print(__doc__)
        return 2
    held = lease()
    began = time.monotonic()
    try:
        process = subprocess.Popen([sys.executable if words[0] == "python" else words[0], *words[1:]])     # the same Python as this one
        try:
            return process.wait(minutes * 60)
        except subprocess.TimeoutExpired:
            process.kill()
            print(f"stopped after {minutes:.0f} minutes")
            return 1
    finally:
        held.close()
        print(f"the laptop was taken for {time.monotonic() - began:.0f} s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
