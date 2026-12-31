"""The container that waits, the way back without it, and what a program leaves behind. Docker is a stand-in here."""

import asyncio
import base64
import json

import pytest

from muthis.v6.sandbox import LABEL, SLIM, WITH_PLOTS, Sandbox


class Pipe:
    def __init__(self, process=None):
        self._process = process

    def write(self, data):
        self._process.payload += data

    async def drain(self): ...

    def close(self):
        self._process.ready.set()


class Process:
    """One `docker ...` command."""

    def __init__(self, docker, words):
        self.docker, self.words, self.payload, self.ready, self.returncode = docker, words, b"", asyncio.Event(), 0
        self.stdin, self.stdout, self.stderr = Pipe(self), asyncio.StreamReader(), asyncio.StreamReader()

    async def communicate(self):
        out = b""
        if self.docker.meets(self.words[0]):
            self.returncode = 1
            return 1, b"", IN_USE
        if self.docker.closed:
            self.returncode = 1
        elif self.words[0] == "images":
            out = b"abc123\n" if self.docker.plots else b""
        elif self.words[0] == "ps":
            out = "".join(f"{name} {owner}\n" for name, owner in self.docker.left.items()).encode()
        elif self.words[0] == "create":
            self.docker.made.append(self.words[self.words.index("--name") + 1])
        elif self.words[0] == "rm":
            self.docker.removed += self.words[2:]
        elif self.words[0] == "kill":
            self.docker.stop.set()
        return self.returncode, b"" if False else out, b""

    async def run(self):
        name = self.words[-1]
        if self.docker.meets("start"):
            self.stderr.feed_data(IN_USE)
            self.returncode = 1
        elif self.docker.closed or name in self.docker.gone:
            self.stderr.feed_data(b"Error response from daemon: No such container: " + name.encode())
            self.returncode = 1
        else:
            await self.ready.wait()
            asked = json.loads(self.payload)
            self.docker.ran.append((name, base64.b64decode(asked["files"]["main.py"]).decode()))
            for chunk in self.docker.output:
                self.stdout.feed_data(chunk)
                await asyncio.sleep(0)
            if self.docker.hangs:
                await self.docker.stop.wait()
            else:
                made = [[n, len(d), base64.b64encode(d).decode() if n.endswith((".png", ".csv")) else None] for n, d in self.docker.files.items()]
                self.stdout.feed_data(b"\n" + asked["end"].encode() + json.dumps(made).encode())
            self.returncode = self.docker.code
        self.stdout.feed_eof()
        self.stderr.feed_eof()

    async def wait(self):
        return self.returncode

    def kill(self): ...


IN_USE = b"Failed to initialize: unable to resolve docker endpoint: open meta.json: The process cannot access the file because it is being used by another process."


class Docker:
    busy: dict = {}                                    # command -> how often it meets a locked settings file

    def meets(self, word):
        self.busy = {**self.busy, word: self.busy.get(word, 0) - 1}
        return self.busy[word] >= 0

    def __init__(self):
        self.calls, self.made, self.removed, self.ran, self.left, self.gone = [], [], [], [], {}, set()
        self.closed = self.plots = self.hangs = False
        self.output, self.files, self.code, self.stop = [b"42\n"], {}, 0, asyncio.Event()

    async def __call__(self, *words, **_):
        assert words[0] == "docker"
        self.calls.append(words[1:])
        process = Process(self, words[1:])
        if words[1] == "start":
            self.task = asyncio.ensure_future(process.run())
        else:
            async def answer():
                code, out, err = await Process.communicate(process)
                process.returncode = code
                return out, err
            process.communicate = answer
        return process

    def said(self, word):
        return [c for c in self.calls if c[0] == word]


def box(docker, now=None, **more):
    now = now or [1000.0]
    return Sandbox(execute=docker, clock=lambda: now[0], **more)


async def test_a_run_has_every_restriction_and_leaves_one_waiting():
    from muthis_plugins.sandbox_exec.docker_cmd import DEC3_FLAGS
    docker, active = Docker(), []
    sandbox = box(docker)
    outcome = await sandbox.run({"code": "print(42)"}, active.append)
    assert (outcome.exit_code, outcome.stdout_tail.strip(), docker.ran[0][1]) == (0, "42", "print(42)")
    await sandbox.settle()
    await asyncio.sleep(0.01)
    assert len(docker.made) == 2 and docker.removed == docker.made[:1], "the used one is gone, a new one waits"
    for call in docker.said("create"):
        text = " ".join(call)
        assert all(flag in call for flag in DEC3_FLAGS) and "--network none" in text and SLIM in call and f"{LABEL}=" in text
    assert active == [docker.made[0], None]
    await sandbox.run({"code": "print(43)"})
    assert docker.ran[1][0] == docker.made[1], "the waiting one did the second run"
    await sandbox.aclose()
    assert sorted(docker.removed) == sorted(docker.made), "nothing is left at the end"


async def test_a_waiting_container_that_is_gone_costs_nothing_but_time():
    docker = Docker()
    sandbox = box(docker)
    sandbox.ready()
    await asyncio.sleep(0.01)
    docker.gone.add(docker.made[0])
    outcome = await sandbox.run({"code": "print(42)"})
    assert outcome.exit_code == 0 and docker.ran[0][0] == docker.made[1]
    await sandbox.aclose()


async def test_docker_that_is_closed_is_a_reason_and_not_a_crash():
    from muthis_plugins.sandbox_exec.runner import DOCKER_UNAVAILABLE_AR
    docker = Docker()
    docker.closed = True
    outcome = await box(docker).run({"code": "print(42)"})
    assert outcome.exit_code is None and outcome.note_ar == DOCKER_UNAVAILABLE_AR


async def test_a_program_that_does_not_end_is_stopped():
    docker = Docker()
    docker.hangs, docker.code = True, 137
    outcome = await box(docker, limit_s=0.05).run({"code": "while True: pass"})
    assert outcome.timed_out and outcome.stdout_tail.strip() == "42" and docker.said("kill")


async def test_what_the_program_left_comes_back_and_is_not_part_of_its_output():
    docker = Docker()
    docker.files, docker.output = {"fig1.png": b"\x89PNG" + b"x" * 200_000, "notes.bin": b"1"}, [b"a" * 70_000, b"done\n"]
    outcome = await box(docker).run({"code": "x"})
    assert [(m.name, m.size, bool(m.data)) for m in outcome.made] == [("fig1.png", 200_004, True), ("notes.bin", 1, False)]
    assert outcome.stdout_tail.endswith("done\n") and len(outcome.stdout_tail) <= 64 * 1024 and "PNG" not in outcome.stdout_tail


async def test_f9_wakes_docker_only_when_code_may_come_and_it_may_sleep():
    docker, now = Docker(), [1000.0]
    sandbox = box(docker, now)
    sandbox.key_down(editor=False)
    await sandbox.settle()
    assert docker.calls == [], "he is not in an editor and nothing ran"
    sandbox.key_down(editor=True)
    await sandbox.settle()
    assert len(docker.said("run")) == 1 and "true" in docker.said("run")[0]
    now[0] += 60
    sandbox.key_down(editor=True)
    await sandbox.settle()
    assert len(docker.said("run")) == 1, "it was used a minute ago"
    now[0] += 300
    sandbox.key_down(editor=True)
    await sandbox.settle()
    assert len(docker.said("run")) == 2
    await sandbox.aclose()


async def test_only_what_a_dead_program_left_is_removed():
    import os
    docker = Docker()
    docker.left = {"muthis-old": "999999", "muthis-mine": str(os.getpid())}
    assert await box(docker).sweep() == 1 and docker.removed == ["muthis-old"]


async def test_the_image_with_plots_is_used_when_he_has_made_it():
    docker = Docker()
    docker.plots = True
    sandbox = box(docker)
    await sandbox.run({"code": "x"})
    assert WITH_PLOTS in docker.said("create")[0] and SLIM not in docker.said("create")[0]
    await sandbox.aclose()


@pytest.mark.parametrize("word", ["create", "start"])
async def test_a_locked_settings_file_of_docker_is_not_a_mistake_in_his_program(word):
    docker = Docker()
    docker.busy = {word: 1}
    sandbox = box(docker)
    outcome = await sandbox.run({"language": "python", "code": "print(1)"})
    assert outcome.exit_code == 0 and len(docker.ran) == 1
    docker.busy = {"create": 9, "start": 9}
    outcome = await box(docker).run({"language": "python", "code": "print(1)"})
    assert outcome.exit_code is None and outcome.note_ar, "it never ran, and that is what is said"
    await sandbox.aclose()
