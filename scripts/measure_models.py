"""
measure_models.py — the three-model SPEED probe (DEC-161 ③, stage one: speed only;
accuracy and tool use are the behaviour harness's, on the new instructions).

    .venv\\Scripts\\python.exe scripts\\measure_models.py plan    projection only, no call
    .venv\\Scripts\\python.exe scripts\\measure_models.py run

DEC-160's reasoner probe in APP SHAPE with the MODEL as the only variable: the real
agent, the production persona at the sent size, the pinned v8 catalogue (12 tools),
DEC-98's desktop shot through the app's own downscale to 1280x720, an empty history,
`tool_choice="auto"`, a NEW client per run and a fresh image per call (one pixel). The
pixel counter starts at a per-run offset: a second run that restarted at 0 re-sent the
first run's images inside the provider's cache window (8,948 cached tokens, not 7,831).

MODELS — every API id read from the account's own model list before the run (DEC-88;
DEC-143's plan, step 2), never typed from a brief:
  luna   gpt-5.6-luna      the real LunaAgent at REASONING_EFFORT "high" (today)
  luna6  gpt-6-luna        the same agent, the same settings, only the id changed
  haiku  claude-haiku-5-5  the real ClaudeAgent with the Claude path's production
         settings: no thinking parameter and no effort, exactly what the app sends
Each agent gets the app's own max output: `.env`'s value when it sets one (the app
loads `.env` before importing the agents, `main.py:53`), else the module default.

SCENARIOS, on ONE frame:
  toolfree  B0's tool-free phrase, timed to the first event (DEC-160's first_token)
  pointing  DEC-74's target #11 (not ambiguous; its question read at run time), timed to
            the completed tool call; a highlight_target box is scored by DEC-74's own
            `classify` (HIT · NEAR · MISS), loaded from the fixture home, never re-typed.
            INDICATIVE ONLY — accuracy is the harness's job.
  The brief named `editor_save`: that screen was never captured (its MANIFEST sha256 is
  null) and B0 kept no frame, so the pointing question is DEC-74's, on the frame the
  tool-free scenario already uses — only the question differs between the two.
RUNS: rep 0 is COLD (the first call per model and scenario: the provider's cache write,
and for the first call of each SDK its one-time setup) and is reported apart; reps 1–10
are warm, round-robin across models so drift spreads. A model whose first call is
refused (any 4xx) is recorded as refused and not called again.
THE ECHO: every call keeps the model id the PROVIDER wrote into its own stream, read
from the response bytes at the transport (DEC-155 ⑤: `TurnComplete.model` is the
agent's configured id, never an echo).
PRICE: each vendor's published Standard rate (fetched 2026-10-30), never `pricing.py`'s
silent fallback. STOP: a call whose worst case would cross the $1.00 share is refused
BEFORE it is made. Overrides live in THIS process only; nothing under `src/` changes.
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import pathlib
import re
import sys
import time
import zlib

import latency_common as lc
from measure_reasoner import encode, phases, SENT, SHOT_INDEX

RUNS = 10
WORST_INPUT_TOKENS = 15_000
POINT_TARGET = 11                     # DEC-74's targets.py id on shot 2; the list stays outside the repo
MODELS = {"luna": ("luna", "gpt-5.6-luna"), "luna6": ("luna", "gpt-6-luna"),
          "haiku": ("claude", "claude-haiku-5-5")}
PRICES = {  # USD per 1M tokens, Standard tier: input, cached input, cache write, output
    "gpt-5.6-luna": (0.20, 0.02, 0.0, 1.20),          # developers.openai.com/api/docs/pricing
    "gpt-6-luna": (0.10, 0.01, 0.0, 0.50),            # the same page, 2026-10-30
    "claude-haiku-5-5": (0.10, 0.01, 0.125, 0.50),    # platform.claude.com pricing, prompt ≤100K
}
ECHO = re.compile(rb'"model"\s*:\s*"([^"]{1,80})"')


def price_usd(model: str, row: dict) -> float | None:
    """Luna's input count INCLUDES its cached tokens (DEC-88 ③); Claude's excludes them."""
    if model not in PRICES or row.get("input_tokens") is None:
        return None
    p_in, p_cached, p_write, p_out = PRICES[model]
    cached, written = row.get("cached_tokens") or 0, row.get("cache_write_tokens") or 0
    uncached = row["input_tokens"] - cached if MODELS_KIND[model] == "luna" else row["input_tokens"]
    return (uncached * p_in + cached * p_cached + written * p_write + (row.get("output_tokens") or 0) * p_out) / 1e6


MODELS_KIND = {model: kind for kind, model in MODELS.values()}


def worst_usd(model: str, input_tokens: int, max_out: int) -> float:
    p_in, _, p_write, p_out = PRICES[model]
    return (input_tokens * max(p_in, p_write) + max_out * p_out) / 1e6


def echo_transport(head: bytearray):
    """The app's transport, its response bytes teed into `head` (gzip undone) until the
    provider's own `"model"` has passed, so it can be read; nothing else changes. Luna's
    first event echoes the whole `instructions` BEFORE `"model"` (~30 KB of persona)."""
    import httpx

    class Tee(httpx.AsyncByteStream):
        def __init__(self, inner, gzipped):
            self.inner, self.unzip = inner, zlib.decompressobj(16 + zlib.MAX_WBITS) if gzipped else None

        async def __aiter__(self):
            async for chunk in self.inner:
                if len(head) < 262_144 and not ECHO.search(head):
                    head.extend(self.unzip.decompress(chunk) if self.unzip else chunk)
                yield chunk

        async def aclose(self):
            await self.inner.aclose()

    class Transport(httpx.AsyncHTTPTransport):
        async def handle_async_request(self, request):
            response = await super().handle_async_request(request)
            gzipped = response.headers.get("content-encoding", "").lower() == "gzip"
            return httpx.Response(response.status_code, headers=response.headers, extensions=response.extensions,
                                  stream=Tee(response.stream, gzipped))
    return Transport()


def provider_echo(head: bytes) -> str | None:
    found = ECHO.search(bytes(head))
    return found.group(1).decode("utf-8", "replace") if found else None


def fixture(name: str):
    path = pathlib.Path.home() / "Desktop" / "muthis_grounding" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"grounding_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def app_max_tokens(name: str, default: int) -> int:
    from dotenv import dotenv_values
    return int((dotenv_values(lc.REPO / ".env").get(name) or "").strip() or default)


def build_agent(arm: str, setup: dict, client):
    kind, model = MODELS[arm]
    if kind == "luna":
        from muthis.cloud import luna_agent
        luna_agent.REASONING_EFFORT = "high"
        return luna_agent.LunaAgent(api_key=setup["openai"], model=model, system_prompt=setup["persona"],
                                    tools=setup["catalogue"], http_client=client,
                                    max_tokens=app_max_tokens("MUTHIS_LUNA_MAX_TOKENS", luna_agent.DEFAULT_MAX_TOKENS))
    from muthis.cloud import claude_agent
    return claude_agent.ClaudeAgent(api_key=setup["anthropic"], model=model, system_prompt=setup["persona"],
                                    tools=setup["catalogue"], http_client=client,
                                    max_tokens=app_max_tokens("MUTHIS_CLAUDE_MAX_TOKENS", claude_agent.DEFAULT_MAX_TOKENS))


async def one(arm: str, scenario: str, image_bytes: bytes, setup: dict) -> dict:
    import httpx
    from muthis.cloud.protocol import TurnComplete, UserInput, ToolCall
    marks, head = {}, bytearray()

    async def trace(name, info):
        marks.setdefault(name, time.perf_counter())

    async def hook(request):
        marks.setdefault("request", time.perf_counter())
        request.extensions["trace"] = trace
    client = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0), event_hooks={"request": [hook]},
                               transport=echo_transport(head))
    agent = build_agent(arm, setup, client)
    row, first, call, done = {"error": None}, None, None, None
    t0 = time.perf_counter()
    try:
        async for event in agent.run(UserInput(text=setup["phrases"][scenario]), image_bytes, [], tool_choice="auto"):
            if isinstance(event, TurnComplete):
                done = event
                continue
            first = first or time.perf_counter()
            if isinstance(event, ToolCall) and call is None:
                call = (time.perf_counter(), event)
    except Exception as exc:  # noqa: BLE001 — a refused model is a result, not a crash
        row["error"] = {"type": type(exc).__name__, "status": getattr(exc, "status_code", None),
                        "code": getattr(exc, "code", None)}
    finally:
        await client.aclose()
    row.update(phases(marks, t0, first, time.perf_counter()))
    row["provider_model"] = provider_echo(head)
    if call is not None:
        row["tool_call_ms"], row["tool"] = (call[0] - t0) * 1000, call[1].name
        if scenario == "pointing" and call[1].name == "highlight_target":
            a, (sx, sy) = call[1].args, setup["scale"]
            box = (a["x1"] * sx, a["y1"] * sy, a["x2"] * sx, a["y2"] * sy)
            row["box_sent"] = [a["x1"], a["y1"], a["x2"], a["y2"]]
            row["pointing"] = setup["classify"](box, setup["truth"])
    if done is not None:
        cached = done.cache_read_input_tokens or 0
        written = getattr(done, "cache_creation_input_tokens", None) or 0
        row.update({"input_tokens": done.input_tokens, "cached_tokens": cached, "cache_write_tokens": written,
                    "output_tokens": done.output_tokens, "stop_reason": done.stop_reason})
        row["prompt_tokens"] = done.input_tokens + (0 if MODELS_KIND[MODELS[arm][1]] == "luna" else cached + written)
        row["price_usd"] = price_usd(MODELS[arm][1], row)
    return row


def plan() -> dict:
    calls = len(MODELS) * 2 * (RUNS + 1)
    worst = sum(2 * (RUNS + 1) * worst_usd(model, WORST_INPUT_TOKENS, 4096) for _, model in MODELS.values())
    return {"models": {arm: model for arm, (_, model) in MODELS.items()}, "scenarios": ["toolfree", "pointing"],
            "cold": 1, "warm": RUNS, "calls_at_most": calls, "worst_usd": round(worst, 3),
            "share_usd": lc.SHARES["models"][0]}


async def run() -> int:
    from PIL import Image
    from harness.config import V8_SNAPSHOT, production_persona
    from muthis.vision.downscale import downscale_to_max_width
    from voice_b0 import PLAN
    lc.console()
    shots = sorted((pathlib.Path.home() / "Desktop" / "muthis_grounding" / "shots").glob("*.png"))
    targets = fixture("targets")
    tid, shot, question, truth, ambiguous = targets.TARGETS[POINT_TARGET - 1]
    assert (tid, shot, ambiguous) == (POINT_TARGET, SHOT_INDEX, False)
    scaled = await downscale_to_max_width(shots[SHOT_INDEX].read_bytes())
    base = Image.open(io.BytesIO(scaled.sent_bytes)).convert("RGB")
    assert base.size == SENT, base.size
    setup = {"openai": lc.key("OPENAI_API_KEY"), "anthropic": lc.key("ANTHROPIC_API_KEY"),
             "persona": production_persona(SENT), "catalogue": json.loads(V8_SNAPSHOT.read_text(encoding="utf-8")),
             "phrases": {"toolfree": PLAN[0].phrase, "pointing": question}, "truth": truth,
             "scale": (scaled.scale_x, scaled.scale_y), "classify": fixture("d1_classify").classify}
    spend, refused, rows = lc.Spend("models"), {}, []
    call = int(time.time()) % (SENT[0] * (SENT[1] - 1))     # never a pixel an earlier run changed
    worst = {arm: worst_usd(model, WORST_INPUT_TOKENS, 4096) for arm, (_, model) in MODELS.items()}
    before, folder = lc.log_guard(), lc.results_dir("models")
    print(json.dumps(plan(), indent=1))
    for rep in range(RUNS + 1):
        for scenario in ("toolfree", "pointing"):
            for arm in MODELS:
                if arm in refused:
                    continue
                spend.allow(usd=worst[arm])
                data, _ = encode(base, "png", call)
                call += 1
                row = {"arm": arm, "model": MODELS[arm][1], "scenario": scenario, "rep": rep,
                       **await one(arm, scenario, data, setup)}
                spend.add(usd=row.get("price_usd") or 0.0)
                if row.get("prompt_tokens"):
                    worst[arm] = worst_usd(MODELS[arm][1], row["prompt_tokens"], 4096)
                status = (row["error"] or {}).get("status")
                if status and 400 <= status < 500:
                    refused[arm] = row["error"]
                rows.append(row)
                print(f"{arm:5} {scenario:8} rep {rep:2}: first {row['first_token'] or 0:6.0f} "
                      f"tool {row.get('tool_call_ms') or 0:6.0f} ms (connect {row['connect'] or 0:4.0f} "
                      f"server {row['server'] or 0:5.0f}) {row.get('tool') or '-'} {row.get('pointing') or ''} "
                      f"echo={row['provider_model']} {row['error'] or ''}")
    keys = ("first_token", "tool_call_ms", "connect", "server", "stream", "build", "end", "prompt_tokens",
            "cached_tokens", "output_tokens", "price_usd")
    summary = {}
    for arm, (_, model) in MODELS.items():
        for scenario in ("toolfree", "pointing"):
            mine = [r for r in rows if r["arm"] == arm and r["scenario"] == scenario and not r["error"]]
            warm = [r for r in mine if r["rep"] > 0]
            summary[f"{arm}/{scenario}"] = {
                "model": model, "echo": sorted({r["provider_model"] or "none" for r in mine}),
                "cold": {k: mine[0].get(k) for k in keys} if mine and mine[0]["rep"] == 0 else None,
                "warm": {k: lc.stats([r.get(k) for r in warm]) for k in keys},
                "tools": {t: sum(r.get("tool") == t for r in warm) for t in sorted({r.get("tool") or "none" for r in warm})},
                "pointing": {c: sum(r.get("pointing") == c for r in warm) for c in ("HIT", "NEAR", "MISS")}}
    out = lc.write(folder, "models.json", {
        "schema": "latency-models/1", "created_utc": lc.utc_stamp(), "plan": plan(), "refused": refused,
        "prices_usd_per_mtok": PRICES, "summary": summary, "rows": rows, "spend": spend.as_dict(),
        "durable_log_changes": lc.log_changes(before)})
    print(f"\nspend ${spend.usd:.4f}; refused {sorted(refused)}; record {out}")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["plan"]:
        print(json.dumps(plan(), indent=1))
        sys.exit(0)
    sys.exit(asyncio.run(run()) if sys.argv[1:] == ["run"] else print(__doc__) or 2)
