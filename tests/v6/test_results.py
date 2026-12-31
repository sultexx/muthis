"""The messages for results, movement and measurements. The stage reads the same examples."""

import base64
import json
from pathlib import Path

import pytest

from muthis.v6 import contract
from muthis.v6.contract import CORE_TO_STAGE, Bad, check, unpack

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "results" / "results.jsonl"
RESULT = {"id": 1, "kind": "code", "origin": "executed", "title": "a.py"}


def sent(**fields):
    return check(CORE_TO_STAGE, "result", {**RESULT, **fields})


def from_stage(t, **fields):
    return unpack(json.dumps({"v": 1, "turn": 3, "seq": 9, "t": t, **fields}))


def test_every_example_is_kept_as_it_is():
    rows = [json.loads(line) for line in EXAMPLES.read_text(encoding="utf-8").splitlines()]
    for seq, row in enumerate(rows, 1):
        assert (row.pop("v"), row.pop("seq")) == (contract.VERSION, seq)
        t, _ = row.pop("t"), row.pop("turn")
        assert check(CORE_TO_STAGE, t, row) == (row, [])
    assert len(rows) >= 29


def test_code_and_output_arrive_letter_for_letter():
    text = "if a < b and c > d:\n\tprint('<b>', r'C:\\Users\\x\\a.txt')\n"
    body, dropped = sent(body={"text": text, "out": text})[0]["body"], sent(body={"text": text})[1]
    assert (body["text"], body["out"], dropped) == (text, text, [])


def test_only_a_real_picture_passes():
    good = base64.b64encode(b"\x89PNG\r\n\x1a\n0000").decode()
    assert sent(kind="image", body={"data": good, "w": 2, "h": 2})[0]["body"]["data"] == good
    for bad in (base64.b64encode(b"<svg onload=x>").decode(), "not base64!", "C:\\fig.png", "A" * 700_004, 5):
        with pytest.raises(Bad):
            sent(kind="image", body={"data": bad, "w": 2, "h": 2})


@pytest.mark.parametrize("fields", [{"kind": "html"}, {"origin": "true"}, {"body": "x"}, {"kind": "table", "body": {}}])
def test_an_unknown_kind_or_origin_or_an_empty_table_is_refused(fields):
    with pytest.raises(Bad):
        sent(**{"body": {}, **fields})


def test_long_results_are_cut_and_unknown_keys_named():
    clean, dropped = sent(kind="table", body={"rows": [["x"] * 20] * 90, "html": "<p>"})
    assert (len(clean["body"]["rows"]), len(clean["body"]["rows"][0]), dropped) == (60, 12, ["html"])
    assert len(sent(body={"text": "x" * 30_000})[0]["body"]["text"]) == 20_000


def test_what_the_stage_reports():
    assert from_stage("measure", name="stall", value=420, about="engine, first real").fields["value"] == 420
    assert from_stage("measure", name="visible", value=18.4, ref=12).fields["ref"] == 12
    assert from_stage("result.close", id=4).fields == {"id": 4}
    parts = [{"id": "servo", "names": ["محرك سيرفو", "servo"]}]
    assert from_stage("hello", scenes=[], parts=parts).fields["parts"] == parts
    with pytest.raises(Bad):
        from_stage("measure", name="words", value=1)
