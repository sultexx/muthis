"""What must stay small, separate and secret."""

import ast
import re
import subprocess
import sys
from pathlib import Path

from muthis.v6 import contract, prompt, vendors

ROOT = Path(__file__).resolve().parents[2]


def test_the_fixed_text_does_not_grow():
    """4,156 characters, then 4,943 in one milestone. A new rule replaces an old one. The scene may take 400 more."""
    assert prompt.fixed_characters() <= 5300 < prompt.BUDGET == 6000
    assert prompt.fixed_characters(stage=False) <= 4700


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


# ── a tool result is a status and data ──

def _calls(tree, name):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == name]


def test_no_words_for_the_model_live_outside_the_prompt():
    """In a ToolResult only the status may be written on the spot. Labels come from `prompt`, the rest is data."""
    used, statuses = set(), {"ok", "empty", "error", "stopped", *contract.REASONS}
    for path in sorted((ROOT / "src/muthis/v6").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        used |= {a.value for c in _calls(tree, "says") for n in c.args[:1] for a in ast.walk(n) if isinstance(a, ast.Constant)}
        for call in _calls(tree, "ToolResult"):
            for number, arg in enumerate(call.args):
                labels = {id(k) for s in _calls(arg, "says") for k in ast.walk(s)}
                for piece in ast.walk(arg):
                    if isinstance(piece, ast.Constant) and isinstance(piece.value, str) and id(piece) not in labels:
                        if re.search(r"\w{2}", piece.value) and path.name != "openai_models.py":
                            assert number == 0 and piece.value in statuses, f"{path.name}:{piece.lineno} {piece.value!r}"
    assert used - {"output", "errors"} <= set(prompt.RESULTS)


def test_the_labels_of_a_result_are_no_sentences():
    """An order to the model behind the search results made its answers shorter and wrong in another place."""
    for label, words in prompt.RESULTS.items():
        assert len(words) <= 60 and not re.search(r"[.!?]\s*$|\b(?:you|your|please|must|never|always|now)\b", words, re.I), label
