from __future__ import annotations

import re
from collections.abc import Callable

_TOKEN_RE = re.compile(r"<[A-Z0-9_]+_[0-9a-fA-F]{6,}(?:_\d+)?>")


class StreamTokenBuffer:
    """Lookahead SSE buffer that holds partial ``<TYPE_...>`` tokens across chunks."""

    def __init__(
        self,
        *,
        detokenize_fn: Callable[[str], str | None] | None = None,
        max_buffer_chars: int = 64,
    ) -> None:
        if max_buffer_chars < 16:
            raise ValueError("max_buffer_chars must be >= 16")
        self._detokenize_fn = detokenize_fn
        self._max_buffer_chars = max_buffer_chars
        self._buf = ""

    def _replace_complete_tokens(self, text: str) -> str:
        if self._detokenize_fn is None:
            return text

        def _repl(match: re.Match[str]) -> str:
            token = match.group(0)
            resolved = self._detokenize_fn(token)  # type: ignore[misc]
            return resolved if resolved is not None else token

        return _TOKEN_RE.sub(_repl, text)

    def feed(self, chunk: str) -> str:
        """Process an incoming chunk and return only safe, complete text to emit."""
        if not chunk:
            return ""
        self._buf += chunk
        out_parts: list[str] = []

        while self._buf:
            lt_idx = self._buf.find("<")
            if lt_idx == -1:
                out_parts.append(self._buf)
                self._buf = ""
                break

            if lt_idx > 0:
                out_parts.append(self._buf[:lt_idx])
                self._buf = self._buf[lt_idx:]

            gt_idx = self._buf.find(">")
            if gt_idx != -1:
                candidate = self._buf[: gt_idx + 1]
                self._buf = self._buf[gt_idx + 1 :]
                out_parts.append(self._replace_complete_tokens(candidate))
                continue

            # No closing '>' yet: hold partial '<' unless buffer cap is exceeded.
            if len(self._buf) > self._max_buffer_chars:
                excess = len(self._buf) - self._max_buffer_chars
                out_parts.append(self._buf[:excess])
                self._buf = self._buf[excess:]
            break

        return "".join(out_parts)

    def flush(self) -> str:
        """Flush any remaining buffered text at the end of the stream."""
        rem = self._replace_complete_tokens(self._buf)
        self._buf = ""
        return rem
