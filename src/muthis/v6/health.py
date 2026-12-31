"""Whether each service works, only after a real check that costs nothing. The stage shows it, the model never sees it."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

logger = logging.getLogger("muthis.v6.health")

LIMIT_S = 8.0
Found = tuple[bool, str]                 # does it work, and a hint for him
Check = Callable[[], Awaitable[Found]]
MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")

READY = "جاهز."
NO_ANSWER = "ما رد. تأكد من الإنترنت."
NO_MIC = "ما لقيت مايك. تأكد إنه موصول."
BAD_KEY = "المفتاح مرفوض. راجعه في ملف .env."
NO_MONEY = "رصيد OpenAI خلص. اشحنه من صفحة الفوترة."
DOCKER_CLOSED = "Docker مو شغّال. افتحه وأعد الطلب."
NO_IMAGE = "صورة بايثون ناقصة. نزّلها مرة وحدة: docker pull python:3.12-slim"
FIRST_DOCUMENT = "يحمّل نموذج القراءة مع أول مستند."
RESERVE_SPEAKS = "يتكلم الآن صوت ويندوز."


class Health:
    def __init__(self, tell: Callable[..., Any], checks: dict[str, Check], *, clock: Callable[[], float] = time.time) -> None:
        self._tell, self._checks, self._clock = tell, checks, clock
        self._running: set[asyncio.Task] = set()

    def note(self, service: str, ok: bool, hint: str = READY) -> None:
        """What a real use of the service has just shown."""
        self._tell(service=service, ok=ok, checked_ms=int(self._clock() * 1000), hint=hint)

    async def check(self, *services: str) -> None:
        async def one(service: str) -> None:
            try:
                ok, hint = await asyncio.wait_for(self._checks[service](), LIMIT_S)
            except Exception as error:  # noqa: BLE001 - no answer is an answer
                logger.info("[health] %s gave no answer (%s)", service, type(error).__name__)
                ok, hint = False, NO_ANSWER
            self.note(service, ok, hint)
        await asyncio.gather(*(one(s) for s in services or self._checks))

    def soon(self, *services: str) -> None:
        if services and not set(services) <= set(self._checks):
            services = tuple(s for s in services if s in self._checks) or ("voice",)
        task = asyncio.ensure_future(self.check(*services))
        self._running.add(task)
        task.add_done_callback(self._running.discard)


class Credits:
    """The ElevenLabs account: hearing and speaking are paid from it."""

    def __init__(self, get: Optional[Callable[..., Awaitable[Any]]] = None) -> None:
        self._get = get or get_json
        self.left: Optional[int] = None          # None: not known yet

    @property
    def gone(self) -> bool:
        return self.left is not None and self.left <= 0

    async def __call__(self) -> Found:
        status, data = await self._get("https://api.elevenlabs.io/v1/user/subscription",
                                       {"xi-api-key": os.getenv("ELEVENLABS_API_KEY", "")})
        if status != 200:
            return False, BAD_KEY if status in (401, 403) else NO_ANSWER
        self.left = max(0, int(data["character_limit"]) - int(data["character_count"]))
        renewed = datetime.fromtimestamp(data.get("next_character_count_reset_unix") or 0)
        hint = f"باقي {self.left:,} من {int(data['character_limit']):,}، ويتجدد {renewed.day} {MONTHS[renewed.month - 1]}."
        return not self.gone, f"{hint} {RESERVE_SPEAKS}" if self.gone else hint


async def get_json(url: str, headers: dict) -> tuple[int, Any]:
    import httpx
    from .net import tls
    async with httpx.AsyncClient(timeout=LIMIT_S, verify=tls()) as client:
        answer = await client.get(url, headers=headers)
        return answer.status_code, answer.json() if answer.status_code == 200 else None


async def microphone() -> Found:
    """Asks Windows whether this format can be recorded. Nothing is recorded."""
    def ask() -> None:
        import sounddevice
        from ..mic import CHANNELS, SAMPLE_RATE
        sounddevice.check_input_settings(channels=CHANNELS, dtype="int16", samplerate=SAMPLE_RATE)
    try:
        await asyncio.to_thread(ask)
        return True, READY
    except Exception:  # noqa: BLE001 - no device, or one that cannot do it
        return False, NO_MIC


def model(name: str, get: Callable[..., Awaitable[Any]] = get_json) -> Check:
    async def check() -> Found:
        status, _ = await get(f"https://api.openai.com/v1/models/{name}", {"Authorization": f"Bearer {os.getenv('OPENAI_API_KEY', '')}"})
        return status == 200, READY if status == 200 else BAD_KEY if status in (401, 403) else NO_ANSWER
    return check


async def search(get: Callable[..., Awaitable[Any]] = get_json) -> Found:
    status, data = await get("https://api.tavily.com/usage", {"Authorization": f"Bearer {os.getenv('TAVILY_API_KEY', '')}"})
    if status != 200:
        return False, BAD_KEY if status in (401, 403) else NO_ANSWER
    account = data.get("account") or {}
    used, limit = account.get("plan_usage"), account.get("plan_limit")
    if used is None or not limit:
        return True, READY
    return used < limit, f"باقي {max(0, limit - used):,} بحث من {limit:,} هذا الشهر."


async def _docker(*command: str) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec("docker", *command, stdout=asyncio.subprocess.PIPE,
                                                   stderr=asyncio.subprocess.DEVNULL)
    out, _ = await process.communicate()
    return process.returncode or 0, out.decode("utf-8", "replace").strip()


async def docker(ask: Callable[..., Awaitable[tuple[int, str]]] = _docker) -> Found:
    """The list of images answers both questions: does the engine run, and is the image there. `image inspect` with the
    short name said on 30 December 2026 that an image was missing which ran."""
    from muthis_plugins.sandbox_exec.runner import DEFAULT_IMAGE
    code, found = await ask("images", "-q", DEFAULT_IMAGE)
    return (False, DOCKER_CLOSED) if code else (True, READY) if found else (False, NO_IMAGE)


def documents(folder: Path) -> Check:
    async def check() -> Found:
        from ..broker.docs.model_pin import E5_SMALL_INT8
        there = all((folder / E5_SMALL_INT8.local_name(name)).is_file() for name in E5_SMALL_INT8.files)
        return True, READY if there else FIRST_DOCUMENT
    return check


__all__ = ["Credits", "DOCKER_CLOSED", "Health", "NO_ANSWER", "NO_MIC", "READY", "documents", "docker", "microphone", "model", "search"]
