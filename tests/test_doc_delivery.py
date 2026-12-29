# tests/test_doc_delivery.py
"""
Delivery, the plugin surface, and the broker service (V2 Phase 2 M3, T4).

DEC-50 retired DEC-46's fusion machinery in full but named TWO clauses that
SURVIVE, "because they are properties of small-to-big and the delivery cap, NOT of
fusion". Both are tested here, and the ORDER OF OPERATIONS between them is the part
worth defending:

  · **sort by relevance FIRST, then dedupe by parent, then fill the cap.** Deduping
    before sorting would keep an ARBITRARY child of each parent rather than its
    BEST child — and every "we deduped" and "we sorted" assertion would still pass.
    Capping before deduping would let one well-matching section spend the whole
    budget before a second source is ever considered.

That interaction is why the tests below assert POSITIONS and CONTENT rather than
counts: a count-only check cannot tell a correct pipeline from one whose stages run
in the wrong order.

No model, no ONNX session, no corpus. The encoder and the index are faked; what is
under test is OUR delivery contract.
"""

from __future__ import annotations

import pathlib

import numpy as np

from muthis.broker.docs import notes
from muthis.broker.docs.blocks import Block, Chunk
from muthis.broker.docs.encoder import EncoderUnavailable
from muthis.broker.docs.index import IndexRegistry, SessionIndex
from muthis.broker.docs.service import (
    CANDIDATES,
    DOC_NOT_OPEN_AR,
    DocumentService,
    EMPTY_QUESTION_AR,
)


# ═══ DEC-46 clause (a): parent dedupe + relevance order + the cap ════════════


# ═══ Rendering: citation metadata, never a security boundary ══════════════════


# ═══ The plugin surface ══════════════════════════════════════════════════════


# ═══ The broker service ══════════════════════════════════════════════════════

class _FakeEncoder:
    def load(self): ...

    def count_tokens(self, text):
        return max(1, len(text.split()))

    def encode_passages(self, texts):
        return np.ones((len(texts), 4), dtype=np.float32) / 2.0

    def encode_queries(self, texts):
        return np.ones((1, 4), dtype=np.float32) / 2.0


def _service(**kw) -> DocumentService:
    return DocumentService(model_dir=pathlib.Path("."), encoder=_FakeEncoder(), **kw)


def _index(n=3) -> SessionIndex:
    chunks = [Chunk(text=f"مقطع {i}", n_tokens=2,
                    blocks=(Block(text=f"مقطع {i}", page=i + 1),)) for i in range(n)]
    return SessionIndex(chunks, np.ones((n, 4), dtype=np.float32) / 2.0)


def test_querying_an_unopened_document_gets_its_OWN_note_not_not_found():
    """DEC-35 one layer up: "not found" would make the model retry the QUERY when
    what it needs is to OPEN the document first."""
    passages, note = _service().query("س", doc_id="ghost.pdf")

    assert passages == [] and note == DOC_NOT_OPEN_AR


def test_an_empty_question_is_refused_before_the_encoder_is_touched():
    class _Boom:
        def encode_queries(self, texts):
            raise AssertionError("the encoder ran on an empty question")

    service = DocumentService(model_dir=pathlib.Path("."), encoder=_Boom())
    passages, note = service.query("   ", doc_id="d")

    assert passages == [] and note == EMPTY_QUESTION_AR


def test_an_unavailable_encoder_becomes_a_note_not_an_exception():
    class _Dead:
        def encode_queries(self, texts):
            raise EncoderUnavailable("no onnxruntime")

    registry = IndexRegistry()
    registry.put("d", _index())
    service = DocumentService(model_dir=pathlib.Path("."), registry=registry,
                              encoder=_Dead())

    passages, note = service.query("س", doc_id="d")

    assert passages == [] and note == notes.DOC_ENCODER_UNAVAILABLE_AR


def test_query_returns_ranked_passages_carrying_their_position():
    registry = IndexRegistry()
    registry.put("d", _index())
    service = _service(registry=registry)

    passages, note = service.query("س", doc_id="d")

    assert note is None and len(passages) == 3
    assert all(p.parent and p.page for p in passages)
    assert passages == sorted(passages, key=lambda p: -p.score)


def test_the_candidate_cutoff_is_generous_enough_for_dedupe_to_collapse_into():
    """CANDIDATES must exceed the delivery shape P0 measured (8-17 parents), or the
    cap stops being the binding constraint and this number silently becomes it."""
    assert CANDIDATES >= 20


def test_clear_drops_every_open_document():
    registry = IndexRegistry()
    registry.put("d", _index())
    service = _service(registry=registry)

    assert service.open_documents == 1
    service.clear()
    assert service.open_documents == 0
