"""What must stay small, separate and secret."""

import subprocess
import sys
from pathlib import Path

from muthis.v6 import prompt, vendors

ROOT = Path(__file__).resolve().parents[2]


def test_all_fixed_text_stays_under_six_thousand_characters():
    assert prompt.fixed_characters() <= prompt.BUDGET == 6000


def test_seven_tools_at_most_with_one_line_each():
    assert len(prompt.TOOLS) <= 7 and all("\n" not in t["description"] for t in prompt.TOOLS)


def test_v6_does_not_load_the_old_brain():
    code = ("import sys, muthis.v6.app, muthis.v6.overlay_stage, muthis.v6.vendors.openai_models, "
            "muthis.v6.vendors.anthropic_models; from muthis.v6.app import make_toolbox; make_toolbox();"
            "print('\\n'.join(sorted(m for m in sys.modules if m.startswith('muthis'))))")
    env = {**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")}
    loaded = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=ROOT)
    assert loaded.returncode == 0, loaded.stderr[-800:]
    old = ("muthis.kernel.orchestrator", "muthis.kernel.turn_pass", "muthis.kernel.highlight_gate",
           "muthis.kernel.tool_router", "muthis.persona", "muthis.instructions", "muthis.trust", "muthis.broker.mcp")
    assert [m for m in loaded.stdout.split() if m.startswith(old)] == []


def test_an_unknown_model_is_an_error_and_never_a_silent_price():
    import pytest
    with pytest.raises(KeyError):
        vendors.brain("gpt-9/none", {"openai": "", "anthropic": ""})
    for setting in vendors.settings().values():
        assert setting.price.checked and setting.price.source.startswith("https://") and setting.price.out > 0


def test_every_dependency_is_pinned():
    for line in (ROOT / "requirements-v6.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        assert not line or line.startswith("-") or "==" in line, line
