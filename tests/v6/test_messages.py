"""The recorded messages of five generated screens are what the contract allows, and a stage can replay them."""

import json
from pathlib import Path

import pytest

from muthis.v6 import contract

FILES = sorted((Path(__file__).parent / "messages").glob("*.jsonl"))


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_a_recorded_turn_is_valid_and_in_order(path):
    rows = lines(path)
    assert [r["seq"] for r in rows] == list(range(1, len(rows) + 1)) and rows[0]["t"] == "turn.start"
    said, live = {}, 0
    for row in rows:
        fields = {k: v for k, v in row.items() if k not in ("v", "turn", "seq", "t")}
        clean, dropped = contract.check(contract.CORE_TO_STAGE, row["t"], fields)
        assert clean == fields and not dropped and row["v"] == contract.VERSION
        if row["t"] == "turn.start":
            said, live = {}, row["turn"]
        assert row["turn"] == live                       # nothing arrives for a turn that is over
        if row["t"] == "say":
            assert not said or row["at_ms"] >= max(said.values())
            said[row["id"]] = row["at_ms"] + row["dur_ms"] - 1
        if row["t"] == "mark":
            x1, y1, x2, y2 = row["box"]
            assert 0 <= x1 < x2 <= 1920 and 0 <= y1 < y2 <= 1080


def test_the_five_screens_show_marks_a_tool_and_a_cut():
    rows = [row for path in FILES for row in lines(path)]
    assert len(FILES) == 5
    assert {"mark", "say", "heard", "tool", "turn.cancel"} <= {row["t"] for row in rows}
    assert any(row["t"] == "tool" and row["state"] == "finished" and row["detail"].endswith("exit 1") for row in rows)
