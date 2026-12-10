"""The Writer's model client: Claude through the Anthropic API, or Grok through xAI's Responses API for a
grok model (WRITER_MODEL picks the model), streamed, with one retry and an abort handle.

    text = generate(prompt, system, phase_label="drafting response", max_tokens=48_000)

Replaces the reference's `claude -p` subprocess. Responses stream, so a long phase never
leaves a connection idle. A transient failure (connection, rate limit, server error, empty
answer) is retried once; anything else raises PhaseError naming the phase. Prompt text is
logged only at DEBUG; INFO gets lengths, tokens and seconds. An AbortToken set from another
thread closes the stream in flight and raises DraftCancelled, so a cancelled draft stops
spending at once (Writer Plan W2a). Grok calls use BD_XAI_API_KEY and ask xAI not to store them.
"""
from __future__ import annotations

import base64
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import anthropic

log = logging.getLogger("drafting.llm")

DEFAULT_MODEL = "claude-opus-5-5"   # David, 9 Dec 2026 (PRO-953); Claude Sonnet 5.5 from 29 Oct
DEFAULT_EFFORT = "max"               # how hard Claude thinks; WRITER_EFFORT names another level
EFFORTS = ("low", "medium", "high", "xhigh", "max")
EFFORT_TIME = {"xhigh": 2.0, "max": 3.0}   # a call's time cap grows with its effort: max thinks far longer than high
# Server-side fallbacks (beta): when a safety classifier declines, the API reruns the request on a model chosen by the
# refusal's category, inside the same call, rather than the step failing. Only these models take them.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = frozenset({"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"})
# Task budgets (beta): the model sees its token budget (thinking and answer together) counting down and paces itself to
# finish inside it. max_tokens stays the hard cap, which the model cannot see: on 9 Dec 2026 Discovery at max effort thought
# through all 72,000 tokens it had and never wrote its answer (PRO-953). Every model but Sonnet 5 takes one.
TASK_BUDGET_BETA = "task-budgets-2026-03-13"
TASK_BUDGET_MODELS = frozenset({"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2",
                                "claude-fable-5-1", "claude-fable-5", "claude-opus-4-8", "claude-opus-4-7"})
FULL_ROOM = frozenset({"xhigh", "max"})   # at these efforts a call gets the whole output limit to think and answer in
LESS_EFFORT = "high"   # for a call that thinks through all of that and writes nothing (PRO-979)
RETRY_DELAY_S = 2.0
READ_TIMEOUT_S = 300.0   # longest silence tolerated mid-stream; the call's own cap is `timeout`
# Claude thinks before it answers, and the thinking counts against max_tokens. A call's max_tokens is room for its
# answer; generate adds THINKING_ROOM on top, up to the Messages API's output limit.
THINKING_ROOM = 64_000   # at max effort a call can think through 32,000 tokens and more (PRO-953)
MAX_OUTPUT_TOKENS = 128_000
TRANSIENT = tuple(getattr(anthropic, name) for name in (
    "APIConnectionError", "RateLimitError", "InternalServerError", "OverloadedError",
    "ServiceUnavailableError", "DeadlineExceededError", "RetryableError") if hasattr(anthropic, name))
XAI_URL = "https://api.x.ai/v1/responses"
XAI_READ_TIMEOUT_S = 600.0   # Grok may think in silence before its first word
XAI_TRANSIENT = (408, 429, 500, 502, 503, 504)
_open = urllib.request.urlopen   # tests put a fake stream here


class PhaseError(RuntimeError):
    """A model call that failed for good; the message starts with the phase label."""


class DraftCancelled(Exception):
    """The draft was cancelled while a call was in flight. Never caught by a phase."""


class _EmptyOutput(Exception):
    pass


class _OutOfRoom(Exception):
    """A call that thought through its whole allowance and wrote no answer."""


class _Transient(Exception):
    """A Grok failure worth one more try: a rate limit, a server error, a stream that broke off."""


@dataclass
class Usage:
    phase_label: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    seconds: float
    truncated: bool
    request_id: str


class AbortToken:
    """Set from any thread to stop the call in flight and every call after it."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._stream: Any = None

    def set(self) -> None:
        self._event.set()
        with self._lock:
            stream = self._stream
        if stream is not None:
            try:
                stream.close()
            except Exception:   # noqa: BLE001 (closing a dying stream may fail; the flag is what counts)
                pass

    def is_set(self) -> bool:
        return self._event.is_set()

    def attach(self, stream: Any) -> None:
        with self._lock:
            self._stream = stream
        if self.is_set():
            self.set()

    def detach(self) -> None:
        with self._lock:
            self._stream = None


_client: Any = None


def writer_model() -> str:
    """The model every Writer call uses: WRITER_MODEL, else Claude Opus 5.5."""
    from config import get

    return (get("WRITER_MODEL") or "").strip() or DEFAULT_MODEL


def writer_effort() -> str:
    """How hard Claude thinks on every Writer call: WRITER_EFFORT (low, medium, high, xhigh or max), else max."""
    from config import get

    value = (get("WRITER_EFFORT") or "").strip().lower()
    return value if value in EFFORTS else DEFAULT_EFFORT


def at_most(effort: str) -> str:
    """This effort, or the Writer's when that is lower."""
    return min(effort, writer_effort(), key=EFFORTS.index)


def time_cap(timeout: float, effort: str) -> float:
    """A call's time cap at this effort: the caller's cap, doubled at xhigh and tripled at max."""
    return timeout * EFFORT_TIME.get(effort, 1.0)


def is_grok(model: str) -> bool:
    return model.startswith("grok-")


def default_client() -> Any:
    """The shared Anthropic client, keyed from ANTHROPIC_API_KEY. Retries are ours, not the SDK's."""
    global _client
    if _client is None:
        from config import require

        _client = anthropic.Anthropic(api_key=require("ANTHROPIC_API_KEY"), max_retries=0)
    return _client


def _usage(message: Any, label: str, model: str, seconds: float) -> Usage:
    u = getattr(message, "usage", None)

    def tokens(name: str) -> int:
        return int(getattr(u, name, 0) or 0)

    return Usage(phase_label=label, model=model, input_tokens=tokens("input_tokens"),
                 output_tokens=tokens("output_tokens"), cache_read_tokens=tokens("cache_read_input_tokens"),
                 cache_write_tokens=tokens("cache_creation_input_tokens"), seconds=round(seconds, 1),
                 truncated=getattr(message, "stop_reason", "") == "max_tokens",
                 request_id=str(getattr(message, "_request_id", "") or ""))


def _stream_once(client: Any, kwargs: dict[str, Any], label: str, timeout: float, abort: AbortToken | None,
                 on_usage: Callable[[Usage], None] | None) -> str:
    started = time.monotonic()
    parts: list[str] = []
    with client.beta.messages.stream(**kwargs) as stream:   # the beta endpoint carries server-side fallbacks
        if abort is not None:
            abort.attach(stream)
        try:
            for text in stream.text_stream:
                parts.append(text)
                if abort is not None and abort.is_set():
                    raise DraftCancelled(f"{label}: cancelled")
                if time.monotonic() - started > timeout:
                    raise PhaseError(f"{label}: no complete answer within {timeout:.0f}s")
            message = stream.get_final_message()
        finally:
            if abort is not None:
                abort.detach()
    # Priced as the model that answered: a fallback's rates, when one took over.
    usage = _usage(message, label, str(getattr(message, "model", "") or kwargs["model"]), time.monotonic() - started)
    if getattr(message, "stop_reason", "") == "refusal":
        raise PhaseError(f"{label}: the model refused this request")
    if on_usage is not None:
        on_usage(usage)
    text = "".join(parts).strip()
    blocks = list(getattr(message, "content", None) or [])
    switched = [i for i, block in enumerate(blocks) if getattr(block, "type", "") == "fallback"]
    if switched:   # a model declined mid-answer and the fallback answered whole: keep only the fallback's words
        text = "".join(getattr(b, "text", "") for b in blocks[switched[-1] + 1:] if getattr(b, "type", "") == "text").strip()
        log.warning("%s: a fallback model answered (%s)", label, getattr(message, "model", "unknown"))
    log.info("%s: %d chars out, %d tokens in (%d from the cache, %d written to it), %d out, %.1fs%s", label, len(text),
             usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens, usage.output_tokens, usage.seconds,
             " (hit max_tokens, output cut off)" if usage.truncated else "")
    if not text:
        raise _OutOfRoom() if usage.truncated else _EmptyOutput()
    return text


def _xai_usage(final: dict[str, Any], label: str, model: str, seconds: float) -> Usage:
    usage = final.get("usage") or {}
    cached = int((usage.get("input_tokens_details") or {}).get("cached_tokens") or 0)
    return Usage(phase_label=label, model=model, input_tokens=max(int(usage.get("input_tokens") or 0) - cached, 0),
                 output_tokens=int(usage.get("output_tokens") or 0), cache_read_tokens=cached, cache_write_tokens=0,
                 seconds=round(seconds, 1), truncated=final.get("status") == "incomplete",
                 request_id=str(final.get("id") or ""))


def _xai_once(model: str, prompt: str, system: str, max_tokens: int, label: str, timeout: float,
              abort: AbortToken | None, on_usage: Callable[[Usage], None] | None) -> str:
    """One streamed Grok answer from xAI's Responses API, which is asked not to store it."""
    from config import require

    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": model, "input": messages, "max_output_tokens": max_tokens, "stream": True, "store": False}
    request = urllib.request.Request(XAI_URL, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        # BD_XAI_API_KEY, never XAI_API_KEY: on David's PC that name holds another project's key
        "Authorization": f"Bearer {require('BD_XAI_API_KEY')}", "Content-Type": "application/json",
        "Accept": "text/event-stream"})
    started = time.monotonic()
    try:
        response = _open(request, timeout=XAI_READ_TIMEOUT_S)
    except urllib.error.HTTPError as exc:
        if exc.code in XAI_TRANSIENT:
            raise _Transient(f"xAI answered {exc.code}") from exc
        raise PhaseError(f"{label}: xAI answered {exc.code}") from exc
    except OSError as exc:   # unreachable, refused or timed out
        raise _Transient(f"xAI could not be reached ({type(exc).__name__})") from exc
    parts: list[str] = []
    final: dict[str, Any] | None = None
    with response:
        if abort is not None:
            abort.attach(response)
        try:
            for raw in response:
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                event = json.loads(line[len("data:"):])
                kind = event.get("type")
                if kind == "response.output_text.delta":
                    parts.append(str(event.get("delta") or ""))
                elif kind in ("response.completed", "response.incomplete"):
                    final = event.get("response") or {}
                elif kind in ("response.failed", "error"):
                    raise _Transient(f"xAI reported {kind}")
                if abort is not None and abort.is_set():
                    raise DraftCancelled(f"{label}: cancelled")
                if time.monotonic() - started > timeout:
                    raise PhaseError(f"{label}: no complete answer within {timeout:.0f}s")
        except (DraftCancelled, PhaseError, _Transient):
            raise
        except Exception as exc:   # the stream closed by an abort, or dropped mid-answer
            if abort is not None and abort.is_set():
                raise DraftCancelled(f"{label}: cancelled") from exc
            raise _Transient(f"the xAI stream broke off ({type(exc).__name__})") from exc
        finally:
            if abort is not None:
                abort.detach()
    if final is None:
        raise _Transient("the xAI stream ended before its answer did")
    usage = _xai_usage(final, label, model, time.monotonic() - started)
    if on_usage is not None:
        on_usage(usage)
    text = "".join(parts).strip()
    log.info("%s: %d chars out, %d tokens in (%d cached), %d out, %.1fs%s", label, len(text), usage.input_tokens,
             usage.cache_read_tokens, usage.output_tokens, usage.seconds,
             " (hit max_tokens, output cut off)" if usage.truncated else "")
    if not text:
        raise _EmptyOutput()
    return text


def _content(prompt: str, documents: Sequence[bytes]) -> str | list[dict[str, Any]]:
    """The user's turn: the prompt alone, or each PDF and then the prompt, the order Claude reads them best in."""
    if not documents:
        return prompt
    return [*({"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                              "data": base64.standard_b64encode(pdf).decode("ascii")}} for pdf in documents),
            {"type": "text", "text": prompt}]


def generate(prompt: str, system: str = "", model: str | None = None, max_tokens: int = 8000,
             timeout: float = 600, phase_label: str = "", *, abort: AbortToken | None = None,
             on_usage: Callable[[Usage], None] | None = None, client: Any = None, prefix: str = "", files: str = "",
             documents: Sequence[bytes] = (), effort: str | None = None) -> str:
    """The model's answer to one prompt, streamed. Raises PhaseError or DraftCancelled. A prefix, Velocity's facts
    in the worker, goes first and the same in every call, marked for Claude's prompt cache for an hour: a call that
    starts within the hour of the last one that sent it reads it at a twentieth of the input price. Five minutes,
    the default, runs out before the next step starts at max effort (PRO-966). `files`, the text of the call's own files,
    goes after it with a mark of its own, so a file that changes leaves the facts in the cache (PRO-959). `documents` are
    PDFs for Claude to look at, before the prompt; Grok's path takes text alone."""
    label = phase_label or "generating"
    model = model or writer_model()
    if documents and is_grok(model):
        raise PhaseError(f"{label}: {model} reads text alone, not a PDF")
    effort = effort if effort in EFFORTS else writer_effort()
    cap = timeout if is_grok(model) else time_cap(timeout, effort)
    room = MAX_OUTPUT_TOKENS if effort in FULL_ROOM else min(max_tokens + THINKING_ROOM, MAX_OUTPUT_TOKENS)
    kwargs: dict[str, Any] = {"model": model, "max_tokens": room,
                              "timeout": READ_TIMEOUT_S, "messages": [{"role": "user", "content": _content(prompt, documents)}],
                              # Adaptive thinking at the Writer's effort; a summary of the thinking streams as it goes, so
                              # a long think never reads as a silent connection (READ_TIMEOUT_S).
                              "thinking": {"type": "adaptive", "display": "summarized"},
                              "output_config": {"effort": effort}}
    betas: list[str] = []
    if model in TASK_BUDGET_MODELS:
        kwargs["output_config"]["task_budget"] = {"type": "tokens", "total": room}
        betas.append(TASK_BUDGET_BETA)
    if model in FALLBACK_MODELS:
        betas.append(FALLBACK_BETA)
        kwargs["fallbacks"] = "default"
    if betas:
        kwargs["betas"] = betas
    first = [text for text in (prefix, files) if text]
    if first:
        kwargs["system"] = [*({"type": "text", "text": text, "cache_control": {"type": "ephemeral", "ttl": "1h"}} for text in first),
                            *([{"type": "text", "text": system}] if system else [])]
    elif system:
        kwargs["system"] = system
    log.info("%s: prompt %d chars%s, system %d chars after %d cached first, model %s%s", label, len(prompt),
             f" and {len(documents)} PDF" if documents else "", len(system), sum(map(len, first)), model,
             "" if is_grok(model) else f" at effort {effort}")
    log.debug("%s system prompt:\n%s\n%s user prompt:\n%s", label, system, label, prompt)
    problem = ""
    for attempt in (1, 2):
        if abort is not None and abort.is_set():
            raise DraftCancelled(f"{label}: cancelled")
        try:
            if is_grok(model):   # xAI caches a repeated start by itself
                return _xai_once(model, prompt, "\n\n".join([*first, *([system] if system else [])]), max_tokens, label,
                                 cap, abort, on_usage)
            return _stream_once(client or default_client(), kwargs, label, cap, abort, on_usage)
        except (DraftCancelled, PhaseError):
            raise
        except _OutOfRoom:   # the same request again would only do the same (PRO-953), so it is asked at less effort (PRO-979)
            spent = f"thought through its whole {room:,}-token allowance and wrote no answer"
            if effort not in FULL_ROOM:
                raise PhaseError(f"{label}: {spent}; Retry runs it again") from None
            log.warning("%s: %s at effort %s; asking again at %s", label, spent, effort, LESS_EFFORT)
            return generate(prompt, system, model, max_tokens, timeout, phase_label, abort=abort, on_usage=on_usage, client=client,
                            prefix=prefix, files=files, documents=documents, effort=LESS_EFFORT)
        except _EmptyOutput:
            problem = "the model returned empty output"
        except _Transient as exc:
            problem = str(exc)
        except TRANSIENT as exc:
            problem = f"{type(exc).__name__}: {str(exc)[:200]}"
        except anthropic.APIStatusError as exc:
            raise PhaseError(f"{label}: {type(exc).__name__} {exc.status_code}: {str(exc.message)[:200]}") from exc
        except Exception as exc:
            if abort is not None and abort.is_set():
                raise DraftCancelled(f"{label}: cancelled") from exc
            raise PhaseError(f"{label}: {type(exc).__name__}: {str(exc)[:200]}") from exc
        log.warning("%s: attempt %d failed: %s", label, attempt, problem)
        if attempt == 1:
            time.sleep(RETRY_DELAY_S)
    raise PhaseError(f"{label}: {problem} (2 attempts)")
