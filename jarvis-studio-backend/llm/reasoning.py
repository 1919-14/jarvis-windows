"""Helpers for reasoning ("thinking") models.

Reasoning models expose their chain of thought in different ways:

* OpenAI-compatible servers (DeepSeek, TokenRouter, OpenRouter, …) return it in
  ``delta.reasoning_content`` / ``message.reasoning_content`` (or ``reasoning``),
  separate from the user-facing ``content``.
* Gemini returns thought parts marked with ``"thought": true``.
* Some models/proxies embed the reasoning inline in the content inside think tags
  (``\\x3cthink\\x3e…\\x3c/think\\x3e`` / ``\\x3cthinking\\x3e…\\x3c/thinking\\x3e``).

JARVIS keeps reasoning separate from the spoken/displayed answer: it is shown in a
collapsible panel in the chat and is never sent to TTS or fed back as history.
"""

from __future__ import annotations

import re

_START_RE = re.compile("\x3c(think|thinking)\x3e", re.IGNORECASE)
_TAG_PREFIXES = ("\x3cthink\x3e", "\x3cthinking\x3e")


def delta_reasoning(delta: dict) -> str:
    """Reasoning text carried by one OpenAI-compatible streaming delta or message."""
    if not isinstance(delta, dict):
        return ""
    out = ""
    for key in ("reasoning_content", "reasoning"):
        val = delta.get(key)
        if isinstance(val, str) and val:
            out += val
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    out += str(item.get("text") or item.get("summary") or "")
                elif isinstance(item, str):
                    out += item
    details = delta.get("reasoning_details")
    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict):
                out += str(item.get("text") or item.get("summary") or "")
    return out


def _partial_suffix_len(buf: str, candidates: tuple[str, ...]) -> int:
    """Length of the longest suffix of ``buf`` that is a proper prefix of any candidate."""
    low = buf.lower()
    best = 0
    for cand in candidates:
        c = cand.lower()
        max_k = min(len(low), len(c) - 1)
        for k in range(max_k, 0, -1):
            if low.endswith(c[:k]):
                best = max(best, k)
                break
    return best


class ThinkTagFilter:
    """Split inline think-tag reasoning out of streamed content, even when tags are
    split across chunks.

    ``feed(delta) -> (thinking_delta, content_delta)``.
    ``flush() -> (thinking_tail, content_tail)``.
    """

    def __init__(self):
        self._buf = ""
        self._mode = "content"      # "content" | "think"
        self._tag = "think"
        self._emitted_content = False

    def feed(self, delta: str) -> "tuple[str, str]":
        if not delta:
            return "", ""
        self._buf += delta
        thinking = ""
        content = ""
        while self._buf:
            if self._mode == "content":
                m = _START_RE.search(self._buf)
                if m:
                    before = self._buf[: m.start()]
                    if before:
                        content += before
                        self._emitted_content = True
                    self._mode = "think"
                    self._tag = m.group(1).lower()
                    self._buf = self._buf[m.end():]
                    continue
                # Hold leading whitespace until we know whether a tag follows.
                if not self._emitted_content and not self._buf.strip():
                    break
                hold = _partial_suffix_len(self._buf, _TAG_PREFIXES)
                if hold:
                    cut = len(self._buf) - hold
                    if cut > 0:
                        content += self._buf[:cut]
                        self._emitted_content = True
                        self._buf = self._buf[cut:]
                else:
                    content += self._buf
                    self._emitted_content = True
                    self._buf = ""
                break
            else:
                closers = (f"\x3c/{self._tag}\x3e",)
                if self._tag == "think":
                    closers = ("\x3c/think\x3e", "\x3c/thinking\x3e")
                m = None
                for closer in closers:
                    idx = self._buf.lower().find(closer.lower())
                    if idx >= 0 and (m is None or idx < m[0]):
                        m = (idx, len(closer))
                if m is not None:
                    thinking += self._buf[: m[0]]
                    self._buf = self._buf[m[0] + m[1]:]
                    self._mode = "content"
                    self._emitted_content = True   # a later tag is just text
                    continue
                hold = _partial_suffix_len(self._buf, closers)
                if hold:
                    cut = len(self._buf) - hold
                    if cut > 0:
                        thinking += self._buf[:cut]
                        self._buf = self._buf[cut:]
                else:
                    thinking += self._buf
                    self._buf = ""
                break
        return thinking, content

    def flush(self) -> "tuple[str, str]":
        if not self._buf:
            return "", ""
        rest = self._buf
        self._buf = ""
        if self._mode == "think":
            self._mode = "content"
            return rest, ""
        return "", rest


def split_inline_thinking(text: str) -> "tuple[str, str]":
    """Return ``(thinking, answer)`` from a complete (non-streamed) text."""
    if not text:
        return "", ""
    f = ThinkTagFilter()
    t1, c1 = f.feed(text)
    t2, c2 = f.flush()
    return t1 + t2, c1 + c2
