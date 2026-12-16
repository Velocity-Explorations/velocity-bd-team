"""The Writer's model client: streaming, one retry, clear failures, abortable (Writer Plan W0)."""
from __future__ import annotations

import base64
import json
import logging
import re
import subprocess
import threading
import urllib.error
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2 as httpx   # the HTTP library this SDK version uses
import pytest

from drafting import costs, llm

REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def final(stop: str = "end_turn", out_tokens: int = 5) -> SimpleNamespace:
    usage = SimpleNamespace(input_tokens=11, output_tokens=out_tokens, cache_read_input_tokens=0,
                            cache_creation_input_tokens=0)
    return SimpleNamespace(stop_reason=stop, usage=usage, _request_id="req_test")


class FakeStream:
    def __init__(self, chunks: list[str], message: SimpleNamespace, gate: threading.Event | None = None) -> None:
        self.chunks, self.message, self.gate, self.closed = chunks, message, gate, False

    def __enter__(self) -> "FakeStream":
        return self

    def __exit__(self, *exc: Any) -> bool:
        self.closed = True
        return False

    @property
    def text_stream(self) -> Any:
        for chunk in self.chunks:
            if self.gate is not None:
                self.gate.wait(2)
            if self.closed:
                raise httpx.ReadError("stream closed", request=REQUEST)
            yield chunk

    def get_final_message(self) -> SimpleNamespace:
        return self.message

    def close(self) -> None:
        self.closed = True


class FakeClient:
    def __init__(self, script: list[Any]) -> None:
        self.script, self.calls = list(script), []
        self.messages = self
        self.beta = SimpleNamespace(messages=self)   # Claude's calls go through the beta endpoint, for its fallbacks

    def stream(self, **kwargs: Any) -> FakeStream:
        self.calls.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)


def test_generate_streams_the_text_and_reports_usage(caplog: pytest.LogCaptureFixture) -> None:
    client = FakeClient([FakeStream(["Hello ", "world"], final())])
    seen: list[llm.Usage] = []
    with caplog.at_level(logging.INFO, logger="drafting.llm"):
        text = llm.generate("SECRET PROMPT TEXT", system="SYS", phase_label="requirements", client=client,
                            on_usage=seen.append, max_tokens=1234)
    assert text == "Hello world"
    call = client.calls[0]
    assert call["model"] == llm.DEFAULT_MODEL == "claude-opus-5-5"
    # PRO-953: Opus 5.5 at max gets the whole output limit, and is told it as its budget so it leaves room to answer
    assert call["max_tokens"] == llm.MAX_OUTPUT_TOKENS == 128_000
    assert call["output_config"] == {"effort": "max", "task_budget": {"type": "tokens", "total": 128_000}}
    assert call["thinking"] == {"type": "adaptive", "display": "summarized"}       # the stream keeps moving while it thinks
    assert call["fallbacks"] == "default" and call["betas"] == [llm.TASK_BUDGET_BETA, llm.FALLBACK_BETA]
    assert call["system"] == "SYS" and call["messages"] == [{"role": "user", "content": "SECRET PROMPT TEXT"}]
    assert seen[0].input_tokens == 11 and seen[0].output_tokens == 5 and not seen[0].truncated
    assert "requirements" in caplog.text and "SECRET PROMPT TEXT" not in caplog.text


def test_claude_gets_room_to_think_on_top_of_the_answers_budget_up_to_its_output_limit() -> None:
    """Sonnet 5.5 thinks at high effort before it answers, and its thinking counts against max_tokens: in the
    29 Oct trial each reviewer thought through most of a 16,000-token budget and stopped before its changes."""
    client = FakeClient([FakeStream(["ok"], final()), FakeStream(["ok"], final()), FakeStream(["ok"], final())])
    llm.generate("p", client=client, max_tokens=16_000, effort="high")
    llm.generate("p", client=client, max_tokens=120_000, effort="high")
    llm.generate("p", client=client, max_tokens=8_000, effort="max")   # PRO-953: max and xhigh get the whole limit
    assert llm.THINKING_ROOM >= 32_000 and llm.MAX_OUTPUT_TOKENS == 128_000
    assert [c["max_tokens"] for c in client.calls] == [16_000 + llm.THINKING_ROOM, 128_000, 128_000]
    assert [c["output_config"]["task_budget"]["total"] for c in client.calls] == [16_000 + llm.THINKING_ROOM, 128_000, 128_000]


def test_a_prefix_goes_first_in_its_own_block_marked_for_the_cache(caplog: pytest.LogCaptureFixture) -> None:
    """Velocity's facts go first and the same in every call, so the API caches them (PRO-565), for an hour: a
    max-effort step outlasts the default five minutes, and the next starts after the owner approves (PRO-966)."""
    cached = SimpleNamespace(stop_reason="end_turn", _request_id="req_test", usage=SimpleNamespace(
        input_tokens=40, output_tokens=5, cache_read_input_tokens=25_000, cache_creation_input_tokens=0))
    client = FakeClient([FakeStream(["ok"], final()), FakeStream(["ok"], cached)])
    seen: list[llm.Usage] = []
    llm.generate("p", system="SYS", client=client, prefix="FACTS")
    with caplog.at_level(logging.INFO, logger="drafting.llm"):
        llm.generate("p", client=client, prefix="FACTS", on_usage=seen.append, phase_label="alignment")
    first = {"type": "text", "text": "FACTS", "cache_control": {"type": "ephemeral", "ttl": "1h"}}
    assert client.calls[0]["system"] == [first, {"type": "text", "text": "SYS"}] and client.calls[1]["system"] == [first]
    assert seen[0].cache_read_tokens == 25_000 and "25000 from the cache" in caplog.text


def test_the_calls_files_go_after_the_facts_with_a_cache_mark_of_their_own() -> None:
    """PRO-959: a file dropped in the folder changes the files' block, and the facts before it stay in the cache."""
    client = FakeClient([FakeStream(["ok"], final()), FakeStream(["ok"], final())])
    llm.generate("p", system="SYS", client=client, prefix="FACTS", files="FILES")
    llm.generate("p", system="SYS", client=client, files="FILES")
    mark = {"type": "ephemeral", "ttl": "1h"}
    facts, files = ({"type": "text", "text": text, "cache_control": mark} for text in ("FACTS", "FILES"))
    assert client.calls[0]["system"] == [facts, files, {"type": "text", "text": "SYS"}]
    assert client.calls[1]["system"] == [files, {"type": "text", "text": "SYS"}]


def test_a_pdf_goes_to_claude_before_the_prompt_and_never_to_grok(xai: Any) -> None:
    client = FakeClient([FakeStream(["[page 1]"], final())])
    assert llm.generate("Copy it", client=client, documents=[b"%PDF-1.4 scan"]) == "[page 1]"
    assert client.calls[0]["messages"] == [{"role": "user", "content": [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": base64.b64encode(b"%PDF-1.4 scan").decode()}},
        {"type": "text", "text": "Copy it"}]}]
    with pytest.raises(llm.PhaseError, match="reading scanned pages: grok-4.7 reads text alone"):
        llm.generate("Copy it", model="grok-4.7", documents=[b"%PDF-1.4"], phase_label="reading scanned pages")


def test_grok_gets_the_prefix_first_in_its_system_message(xai: Any) -> None:
    fake = xai(FakeResponse(sse(delta("ok"), completed())))
    llm.generate("p", system="SYS", model="grok-4.7", prefix="FACTS", files="FILES")
    assert json.loads(fake.requests[0].data)["input"][0] == {"role": "system", "content": "FACTS\n\nFILES\n\nSYS"}


def test_no_system_prompt_is_sent_when_empty() -> None:
    client = FakeClient([FakeStream(["ok"], final())])
    llm.generate("p", client=client, model="claude-haiku-5-5")
    assert "system" not in client.calls[0] and client.calls[0]["model"] == "claude-haiku-5-5"


def test_a_transient_error_is_retried_once() -> None:
    client = FakeClient([anthropic.APIConnectionError(request=REQUEST), FakeStream(["second try"], final())])
    assert llm.generate("p", client=client, phase_label="draft") == "second try"
    assert len(client.calls) == 2


def test_two_failures_raise_a_phase_error_naming_the_phase() -> None:
    client = FakeClient([anthropic.APIConnectionError(request=REQUEST), anthropic.APIConnectionError(request=REQUEST)])
    with pytest.raises(llm.PhaseError, match="outline"):
        llm.generate("p", client=client, phase_label="outline")


def test_empty_output_is_retried_then_fails() -> None:
    client = FakeClient([FakeStream([], final()), FakeStream(["  "], final())])
    with pytest.raises(llm.PhaseError, match="empty"):
        llm.generate("p", client=client, phase_label="checklist")


def test_a_refusal_fails_without_retrying() -> None:
    client = FakeClient([FakeStream(["no"], final(stop="refusal")), FakeStream(["unused"], final())])
    with pytest.raises(llm.PhaseError, match="refused"):
        llm.generate("p", client=client, phase_label="draft")
    assert len(client.calls) == 1


def test_a_call_that_thinks_through_its_whole_allowance_is_asked_again_at_high_effort() -> None:
    """At max effort a call can think through all it has and write nothing: Discovery on 9 Dec 2026, whose identical retry did
    the same (PRO-953), and the page trim on 10 Dec, after 18 minutes (PRO-979). At high effort it answers."""
    client = FakeClient([FakeStream([], final(stop="max_tokens", out_tokens=128_000)), FakeStream(["the answer"], final())])
    seen: list[llm.Usage] = []
    assert llm.generate("p", "SYS", client=client, max_tokens=8_000, prefix="FACTS", files="FILES", documents=[b"%PDF"],
                        on_usage=seen.append) == "the answer"
    first, second = client.calls
    assert (first["output_config"]["effort"], second["output_config"]["effort"]) == ("max", "high")
    assert (first["messages"], first["system"], first["model"]) == (second["messages"], second["system"], second["model"])
    assert [u.output_tokens for u in seen] == [128_000, 5]   # both are paid for, so both count against the cap


@pytest.mark.parametrize(("effort", "calls"), [("max", 2), ("high", 1)])
def test_a_call_that_runs_out_at_high_effort_fails_saying_so(effort: str, calls: int) -> None:
    client = FakeClient([FakeStream([], final(stop="max_tokens", out_tokens=72_000)) for _ in range(3)])
    with pytest.raises(llm.PhaseError, match="discovery: thought through its whole 72,000-token allowance and wrote no answer"):
        llm.generate("p", client=client, phase_label="discovery", max_tokens=8_000, effort=effort)
    assert len(client.calls) == calls


def test_hitting_max_tokens_returns_the_text_marked_truncated() -> None:
    seen: list[llm.Usage] = []
    client = FakeClient([FakeStream(["cut off"], final(stop="max_tokens"))])
    assert llm.generate("p", client=client, on_usage=seen.append) == "cut off"
    assert seen[0].truncated


def test_a_stream_can_be_aborted_from_another_thread() -> None:
    gate = threading.Event()
    token = llm.AbortToken()
    client = FakeClient([FakeStream(["a", "b", "c"], final(), gate=gate)])
    errors: list[BaseException] = []

    def run() -> None:
        try:
            llm.generate("p", client=client, abort=token)
        except BaseException as exc:   # noqa: BLE001 (collected for the assertion)
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    token.set()
    gate.set()
    worker.join(5)
    assert not worker.is_alive() and len(errors) == 1 and isinstance(errors[0], llm.DraftCancelled)
    assert token.is_set()


# ------------------------------------------------------------------------------ Grok, through xAI (29 Oct)

def sse(*events: dict[str, Any]) -> list[bytes]:
    """xAI's stream as it arrives: an event line, a data line and a blank line per event."""
    lines: list[bytes] = []
    for event in events:
        lines += [f"event: {event['type']}\n".encode(), f"data: {json.dumps(event)}\n".encode(), b"\n"]
    return lines


def delta(text: str) -> dict[str, Any]:
    return {"type": "response.output_text.delta", "delta": text}


def completed(status: str = "completed", prompt: int = 1_253, cached: int = 1_152, out: int = 68) -> dict[str, Any]:
    return {"type": f"response.{status}", "response": {"id": "resp_test", "status": status, "usage": {
        "input_tokens": prompt, "input_tokens_details": {"cached_tokens": cached}, "output_tokens": out}}}


class FakeResponse:
    def __init__(self, lines: list[bytes], gate: threading.Event | None = None) -> None:
        self.lines, self.gate, self.closed = lines, gate, False

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: Any) -> bool:
        self.closed = True
        return False

    def __iter__(self) -> Any:
        for line in self.lines:
            if self.gate is not None:
                self.gate.wait(2)
            if self.closed:
                raise ValueError("I/O operation on closed file")
            yield line

    def close(self) -> None:
        self.closed = True


class FakeXai:
    """Stands in for urlopen on xAI's Responses API: a scripted response, or an error, per call."""

    def __init__(self, script: list[Any]) -> None:
        self.script, self.requests = list(script), []

    def __call__(self, request: Any, timeout: float | None = None) -> FakeResponse:
        self.requests.append(request)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://api.x.ai/v1/responses", code, "error", {}, None)  # type: ignore[arg-type]


@pytest.fixture
def xai(monkeypatch: pytest.MonkeyPatch) -> Any:
    def install(*script: Any) -> FakeXai:
        fake = FakeXai(list(script))
        monkeypatch.setattr(llm, "_open", fake)
        monkeypatch.setenv("BD_XAI_API_KEY", "bd-test-key")
        monkeypatch.setenv("XAI_API_KEY", "another-projects-key")
        return fake
    return install


def test_the_writer_drafts_with_opus_unless_WRITER_MODEL_names_another(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WRITER_MODEL", raising=False)
    assert llm.writer_model() == "claude-opus-5-5"   # David, 9 Dec 2026 (PRO-953); Sonnet 5.5 from 29 Oct
    monkeypatch.setenv("WRITER_MODEL", " grok-4.7 ")
    assert llm.writer_model() == "grok-4.7"


def test_a_grok_model_streams_from_xai_with_the_velocity_key(xai: Any, caplog: pytest.LogCaptureFixture) -> None:
    fake = xai(FakeResponse(sse(delta("Hello "), delta("world"), completed())))
    seen: list[llm.Usage] = []
    with caplog.at_level(logging.INFO, logger="drafting.llm"):
        text = llm.generate("SECRET PROMPT TEXT", system="SYS", model="grok-4.7", phase_label="draft", max_tokens=1234,
                            on_usage=seen.append)
    assert text == "Hello world"
    request = fake.requests[0]
    assert request.full_url == "https://api.x.ai/v1/responses"
    assert request.get_header("Authorization") == "Bearer bd-test-key"   # never XAI_API_KEY
    assert json.loads(request.data) == {"model": "grok-4.7", "max_output_tokens": 1234, "stream": True, "store": False,
                                        "input": [{"role": "system", "content": "SYS"},
                                                  {"role": "user", "content": "SECRET PROMPT TEXT"}]}
    usage = seen[0]
    assert (usage.model, usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens, usage.output_tokens,
            usage.truncated, usage.request_id) == ("grok-4.7", 101, 1_152, 0, 68, False, "resp_test")
    assert "draft" in caplog.text and "SECRET PROMPT TEXT" not in caplog.text


def test_WRITER_MODEL_grok_sends_every_call_to_xai(xai: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WRITER_MODEL", "grok-4.7")
    fake = xai(FakeResponse(sse(delta("ok"), completed())))
    assert llm.generate("p") == "ok"
    assert json.loads(fake.requests[0].data)["model"] == "grok-4.7"
    assert "system" not in [m["role"] for m in json.loads(fake.requests[0].data)["input"]]


def test_grok_rate_limits_and_server_errors_are_retried_once(xai: Any) -> None:
    fake = xai(http_error(429), FakeResponse(sse(delta("second try"), completed())))
    assert llm.generate("p", model="grok-4.7", phase_label="draft") == "second try"
    assert len(fake.requests) == 2
    xai(http_error(503), http_error(503))
    with pytest.raises(llm.PhaseError, match=r"outline: xAI answered 503 \(2 attempts\)"):
        llm.generate("p", model="grok-4.7", phase_label="outline")


def test_a_bad_grok_request_fails_at_once(xai: Any) -> None:
    fake = xai(http_error(400), FakeResponse(sse(delta("unused"), completed())))
    with pytest.raises(llm.PhaseError, match="draft: xAI answered 400"):
        llm.generate("p", model="grok-4.7", phase_label="draft")
    assert len(fake.requests) == 1


def test_a_grok_stream_that_fails_or_stops_early_is_tried_once_more(xai: Any) -> None:
    xai(FakeResponse(sse(delta("half"))), FakeResponse(sse(delta("whole"), completed())))
    assert llm.generate("p", model="grok-4.7") == "whole"
    xai(FakeResponse(sse({"type": "response.failed", "response": {"status": "failed"}})),
        FakeResponse(sse(delta("again"), completed())))
    assert llm.generate("p", model="grok-4.7") == "again"


def test_a_grok_answer_cut_off_at_max_tokens_is_marked_truncated(xai: Any) -> None:
    xai(FakeResponse(sse(delta("cut off"), completed(status="incomplete"))))
    seen: list[llm.Usage] = []
    assert llm.generate("p", model="grok-4.7", on_usage=seen.append) == "cut off"
    assert seen[0].truncated


def test_an_empty_grok_answer_is_retried_then_fails(xai: Any) -> None:
    xai(FakeResponse(sse(completed())), FakeResponse(sse(delta("  "), completed())))
    with pytest.raises(llm.PhaseError, match="empty"):
        llm.generate("p", model="grok-4.7", phase_label="checklist")


def test_a_grok_stream_can_be_aborted_from_another_thread(xai: Any) -> None:
    gate = threading.Event()
    token = llm.AbortToken()
    xai(FakeResponse(sse(delta("a"), delta("b"), completed()), gate=gate))
    errors: list[BaseException] = []

    def run() -> None:
        try:
            llm.generate("p", model="grok-4.7", abort=token)
        except BaseException as exc:   # noqa: BLE001 (collected for the assertion)
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    token.set()
    gate.set()
    worker.join(5)
    assert not worker.is_alive() and len(errors) == 1 and isinstance(errors[0], llm.DraftCancelled)


def test_the_writer_thinks_at_max_effort_unless_WRITER_EFFORT_names_another(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WRITER_EFFORT", raising=False)
    assert llm.writer_effort() == "max"
    monkeypatch.setenv("WRITER_EFFORT", " High ")
    assert llm.writer_effort() == "high"
    monkeypatch.setenv("WRITER_EFFORT", "extreme")   # not a level: the default
    assert llm.writer_effort() == "max"


def test_a_call_can_name_its_own_effort() -> None:
    client = FakeClient([FakeStream(["ok"], final())])
    llm.generate("p", client=client, effort="high")
    assert client.calls[0]["output_config"]["effort"] == "high"


def test_a_calls_time_cap_grows_with_its_effort() -> None:
    """Opus 5.5 at max thinks far longer than Sonnet at high; a cap set for the old Writer would cut it off."""
    assert llm.time_cap(600, "high") == 600
    assert llm.time_cap(600, "xhigh") == 1200
    assert llm.time_cap(600, "max") == 1800


def test_a_model_without_server_side_fallbacks_is_not_asked_for_them() -> None:
    client = FakeClient([FakeStream(["ok"], final())])
    llm.generate("p", client=client, model="claude-haiku-5-5")
    call = client.calls[0]
    assert "fallbacks" not in call and call["betas"] == [llm.TASK_BUDGET_BETA]
    assert call["output_config"] == {"effort": "max", "task_budget": {"type": "tokens", "total": 128_000}}


def test_after_a_fallback_the_answer_is_the_fallback_models_alone() -> None:
    """A model that declines mid-answer hands the turn to the fallback, which answers whole; the declined start is dropped."""
    message = final()
    message.model = "claude-opus-5"
    message.content = [SimpleNamespace(type="text", text="A half "), SimpleNamespace(type="fallback"),
                       SimpleNamespace(type="text", text="The whole answer")]
    client = FakeClient([FakeStream(["A half ", "The whole answer"], message)])
    seen: list[llm.Usage] = []
    assert llm.generate("p", client=client, on_usage=seen.append) == "The whole answer"
    assert seen[0].model == "claude-opus-5"   # priced as the model that answered


# Claude through Claude Code, signed in with David's plan (PRO-993)

RESETS = 1_798_016_400


def plan_events(text: str = "the answer", *, stop: str = "end_turn", error: bool = False, api_status: int | None = None,
                status: str = "allowed", kind: str = "seven_day", overage: bool = False) -> list[dict[str, Any]]:
    """What `claude -p` prints in stream-json for one call on the plan, as Claude Code 2.1.318 did on 16 Dec 2026."""
    window = {"utilization": 0.11, "resetsAt": RESETS, "status": status}
    return [{"type": "system", "subtype": "init", "apiKeySource": "none", "tools": [], "mcp_servers": []},
            {"type": "rate_limit_event", "rate_limit_info": {"status": status, "resetsAt": RESETS, "rateLimitType": kind,
                                                             "overageStatus": "rejected", "isUsingOverage": overage,
                                                             "unifiedWindows": {kind: window}}},
            {"type": "result", "subtype": "error_during_execution" if error else "success", "is_error": error,
             "result": text, "stop_reason": stop, "api_error_status": api_status, "session_id": "sess_test",
             "usage": {"input_tokens": 11, "output_tokens": 5, "cache_read_input_tokens": 3, "cache_creation_input_tokens": 7},
             "modelUsage": {"claude-opus-5-5": {}}}]


class FakeProcess:
    """One `claude -p` run: prints the events it was given, waits to be killed ("hang") or outlasts its cap ("slow")."""

    def __init__(self, run: Any, args: list[str], system: str, kwargs: dict[str, Any]) -> None:
        self.run, self.args, self.system, self.kwargs = run, args, system, kwargs
        self.read, self.killed, self.returncode = b"", False, None
        self.gate = threading.Event()

    def communicate(self, input: bytes | None = None, timeout: float | None = None) -> tuple[bytes, bytes]:
        if input is not None:
            self.read = input
        if self.run == "hang":
            self.gate.wait(timeout=5)
            return b"", b""
        if self.run == "slow":
            if self.killed:
                return b"", b""
            raise subprocess.TimeoutExpired(self.args, timeout or 0)
        self.returncode = 0
        return ("\n".join(json.dumps(event) for event in self.run) + "\n").encode("utf-8"), b""

    def kill(self) -> None:
        self.killed = True
        self.gate.set()

    @property
    def turn(self) -> dict[str, Any]:
        return json.loads(self.read.decode("utf-8"))


class FakeClaudeCode:
    """`claude -p` as the Writer starts it: keeps how each run was started and its system prompt file's text."""

    def __init__(self, runs: list[Any]) -> None:
        self.runs, self.started, self.spawned = list(runs), [], threading.Event()

    def __call__(self, args: list[str], **kwargs: Any) -> FakeProcess:
        system = Path(args[args.index("--system-prompt-file") + 1]).read_text(encoding="utf-8")
        process = FakeProcess(self.runs.pop(0), list(args), system, kwargs)
        self.started.append(process)
        self.spawned.set()
        return process


@pytest.fixture
def claude_code(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeClaudeCode]:
    """Claude calls sent through Claude Code on the plan, to a fake `claude -p` that prints the runs given."""
    monkeypatch.setenv("CLAUDE_ROUTE", "claude-code")
    monkeypatch.setenv("CLAUDE_CODE_BIN", "C:/tools/claude.exe")

    def install(*runs: Any) -> FakeClaudeCode:
        fake = FakeClaudeCode(list(runs))
        monkeypatch.setattr(llm, "_popen", fake)
        return fake

    return install


def _flag(process: FakeProcess, name: str) -> str:
    return process.args[process.args.index(name) + 1]


def test_claude_calls_go_to_the_api_unless_CLAUDE_ROUTE_says_claude_code(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeClient([FakeStream(["ok"], final())])
    monkeypatch.setattr(llm, "default_client", lambda: client)
    assert llm.claude_route() == "api" and llm.generate("p") == "ok" and len(client.calls) == 1
    monkeypatch.setenv("CLAUDE_ROUTE", "Claude-Code")
    assert llm.claude_route() == llm.CLAUDE_CODE == "claude-code"


def test_with_CLAUDE_ROUTE_claude_code_a_call_runs_through_claude_p_on_the_plan(
        claude_code: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    """PRO-993: on 16 Dec 2026 the API key's account ran out of credit, and David chose to run the worker on his plan."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    fake = claude_code(plan_events("Hello world"))
    seen: list[llm.Usage] = []
    with caplog.at_level(logging.INFO, logger="drafting.llm"):
        text = llm.generate("SECRET PROMPT TEXT", system="SYS", prefix="FACTS", files="FILES", phase_label="requirements",
                            on_usage=seen.append)
    assert text == "Hello world"
    [run] = fake.started
    assert run.args[:2] == ["C:/tools/claude.exe", "-p"]
    assert [_flag(run, f) for f in ("--model", "--effort", "--input-format", "--output-format", "--tools", "--setting-sources")] == [
        "claude-opus-5-5", "max", "stream-json", "stream-json", "", ""]                # no tools and no settings
    assert {"--verbose", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"} <= set(run.args)
    assert run.system == "FACTS\n\nFILES\n\nSYS"                     # the facts and the call's files first, as on the API
    assert run.turn == {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "SECRET PROMPT TEXT"}]}}
    env = run.kwargs["env"]
    assert "ANTHROPIC_API_KEY" not in env                             # with a key there, `claude -p` bills the key's account
    assert env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == str(llm.MAX_OUTPUT_TOKENS)
    assert not Path(run.kwargs["cwd"]).resolve().is_relative_to(Path(__file__).resolve().parents[1])   # so no CLAUDE.md is read
    assert (seen[0].input_tokens, seen[0].output_tokens, seen[0].cache_read_tokens, seen[0].cache_write_tokens) == (11, 5, 3, 7)
    assert seen[0].billed is False and costs.cost_of(seen[0]) == 0.0   # nothing is billed to an API account
    assert "on the Claude plan" in caplog.text and "SECRET PROMPT TEXT" not in caplog.text


def test_a_pdf_goes_to_claude_code_before_the_prompt(claude_code: Any) -> None:
    fake = claude_code(plan_events("4817"))
    assert llm.generate("What is the code?", documents=[b"%PDF-1.4 test"]) == "4817"
    assert fake.started[0].turn["message"]["content"] == [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": base64.standard_b64encode(b"%PDF-1.4 test").decode("ascii")}},
        {"type": "text", "text": "What is the code?"}]


def test_a_claude_code_call_carries_the_task_budget_the_api_gives(claude_code: Any) -> None:
    """PRO-993: without one, Final checks' checklist at max effort thought through all 128,000 tokens and wrote nothing,
    Claude Code dropped that and asked again, and the call took 30 minutes and 222,000 tokens where the API took 3 and 22,000."""
    fake = claude_code(plan_events("checked"), plan_events("drafted"))
    assert llm.generate("p") == "checked"
    assert _flag(fake.started[0], "--task-budget") == str(llm.MAX_OUTPUT_TOKENS)
    assert llm.generate("p", model="claude-sonnet-5", max_tokens=4000, effort="high") == "drafted"
    assert "--task-budget" not in fake.started[1].args   # a model the API gives no task budget gets none here either


def test_a_call_that_ran_on_extra_usage_stops_the_step_and_is_not_tried_again(claude_code: Any) -> None:
    """David's rule: no extra usage without his say. A call the plan billed as extra usage stops the step after it."""
    fake = claude_code(plan_events("ok", overage=True), plan_events("ok"))
    seen: list[llm.Usage] = []
    with pytest.raises(llm.PlanStop, match="drafting: .*extra usage"):
        llm.generate("p", phase_label="drafting", on_usage=seen.append)
    assert len(fake.started) == 1 and len(seen) == 1   # its tokens are still counted


def test_a_plan_limit_reached_fails_at_once_saying_when_it_resets(claude_code: Any) -> None:
    fake = claude_code(plan_events("Claude AI usage limit reached", error=True, api_status=429, status="rejected",
                                   kind="five_hour"))
    when = datetime.fromtimestamp(RESETS, timezone.utc).strftime("%d %b %H:%M UTC")
    with pytest.raises(llm.PlanStop, match=re.escape(f"drafting: the Claude plan's five-hour limit is reached; it resets {when}")):
        llm.generate("p", phase_label="drafting")
    assert len(fake.started) == 1


def test_an_overloaded_claude_code_call_is_tried_once_more(claude_code: Any) -> None:
    fake = claude_code(plan_events("API Error: 529 Overloaded", error=True, api_status=529), plan_events("ok"))
    assert llm.generate("p") == "ok" and len(fake.started) == 2


def test_claude_code_signed_out_of_the_plan_fails_saying_how_to_sign_in(claude_code: Any) -> None:
    fake = claude_code(plan_events("Invalid API key · Please run /login", error=True, api_status=401))
    with pytest.raises(llm.PhaseError, match="drafting: Claude Code is not signed in to the Claude plan on this PC"):
        llm.generate("p", phase_label="drafting")
    assert len(fake.started) == 1


def test_a_refusal_through_claude_code_fails_without_retrying(claude_code: Any) -> None:
    fake = claude_code(plan_events("API Error: Claude Opus 5.5 can't help with this. Start a new session to continue.",
                                   error=True))
    with pytest.raises(llm.PhaseError, match="drafting: the model refused this request"):
        llm.generate("p", phase_label="drafting")
    assert len(fake.started) == 1


def test_a_claude_code_call_that_thinks_through_its_whole_allowance_is_asked_again_at_high_effort(claude_code: Any) -> None:
    fake = claude_code(plan_events("", stop="max_tokens"), plan_events("the answer"))
    assert llm.generate("p") == "the answer"
    assert [_flag(run, "--effort") for run in fake.started] == ["max", "high"]


def test_a_claude_code_call_can_be_cancelled_from_another_thread(claude_code: Any) -> None:
    fake = claude_code("hang")
    abort, errors = llm.AbortToken(), []

    def run() -> None:
        try:
            llm.generate("p", abort=abort)
        except BaseException as exc:   # noqa: BLE001 (the test reads what the call raised)
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    assert fake.spawned.wait(5)
    abort.set()
    worker.join(5)
    assert isinstance(errors[0], llm.DraftCancelled) and fake.started[0].killed


def test_a_claude_code_call_past_its_time_cap_is_stopped(claude_code: Any) -> None:
    fake = claude_code("slow")
    with pytest.raises(llm.PhaseError, match="drafting: no complete answer within 1800s"):
        llm.generate("p", phase_label="drafting", timeout=600)
    assert fake.started[0].killed


def test_without_claude_code_on_this_pc_a_call_fails_saying_so(claude_code: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    claude_code()
    monkeypatch.setenv("CLAUDE_CODE_BIN", "")
    monkeypatch.setattr(llm.shutil, "which", lambda name: None)
    with pytest.raises(llm.PhaseError, match="drafting: Claude Code is not installed on this PC"):
        llm.generate("p", phase_label="drafting")
