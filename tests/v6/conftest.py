import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def no_real_docker(monkeypatch):
    """No test starts a container. What it did not replace behaves like a closed Docker."""
    from muthis.v6 import sandbox

    async def nobody(*command, **_):
        raise FileNotFoundError(command[0])
    keep = sandbox.Sandbox.__init__

    def init(self, *, execute=nobody, **more):
        keep(self, execute=execute, **more)
    monkeypatch.setattr(sandbox.Sandbox, "__init__", init)
