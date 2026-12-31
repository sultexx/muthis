"""The messages for an explanation that he can follow, for a sheet that is still being written, and for an object that is being made."""

import json
from pathlib import Path

import pytest

from muthis.v6 import contract
from muthis.v6.contract import CORE_TO_STAGE, Bad, check, unpack

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "walk" / "walk.jsonl"


def test_every_example_is_kept_as_it_is():
    rows = [json.loads(line) for line in EXAMPLES.read_text(encoding="utf-8").splitlines()]
    for seq, row in enumerate(rows, 1):
        assert (row.pop("v"), row.pop("seq")) == (contract.VERSION, seq)
        t, _ = row.pop("t"), row.pop("turn")
        assert check(CORE_TO_STAGE, t, row) == (row, [])
    assert {"trace", "circle"} <= set(contract.KINDS)


def test_a_path_is_made_of_whole_points():
    mark = {"id": 1, "kind": "trace", "box": [0, 0, 9, 9]}
    assert check(CORE_TO_STAGE, "mark", {**mark, "paths": [[[1.4, 2.6], [90_000, 3]]]})[0]["paths"] == [[[1, 3], [32767, 3]]]
    assert "paths" in check(CORE_TO_STAGE, "mark", {**mark, "paths": [[[1, 2, 3]]]})[1]


def test_values_of_a_step_stay_letter_for_letter():
    step = {"line": 3, "vars": [["s", "'<b>'"], ["path", "'C:\\\\Users\\\\x'"]], "out": "a < b\n"}
    body, _ = check(contract.RESULT_BODIES, "code", {"text": "x", "steps": [step]})
    assert body["steps"] == [step]
    with pytest.raises(Bad):
        contract.list_of(contract._trace_step, 3)([{"vars": []}])


def test_what_the_stage_says_about_an_object():
    row = {"v": 1, "turn": 2, "seq": 4, "t": "build.state", "id": 1, "parts": 5, "state": "building"}
    assert unpack(json.dumps(row)).fields == {"id": 1, "parts": 5, "state": "building"}
    with pytest.raises(Bad):
        unpack(json.dumps({**row, "state": "done"}))


def test_the_stage_says_what_it_can():
    row = {"v": 1, "turn": 0, "seq": 1, "t": "hello", "scenes": [], "can": ["timed", "trace"]}
    assert unpack(json.dumps(row)).fields["can"] == ["timed", "trace"]
    assert {"timed", "trace", "steps", "live", "recipes"} <= set(contract.CAN)
