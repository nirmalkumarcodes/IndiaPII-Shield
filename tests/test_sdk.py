"""Unit tests for indiapii_shield standalone SDK and CLI."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from indiapii_shield import ShieldClient, __version__, detokenize, sanitize
from indiapii_shield.cli import main as cli_main


@dataclass
class _Msg:
    content: str


@dataclass
class _Choice:
    message: _Msg


@dataclass
class _Resp:
    choices: list[_Choice]


@dataclass
class _Delta:
    content: str


@dataclass
class _StreamChoice:
    delta: _Delta


@dataclass
class _Chunk:
    choices: list[_StreamChoice]


class _FakeCompletions:
    def __init__(self) -> None:
        self.last_messages: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.last_messages = kwargs.get("messages", [])
        prompt_text = self.last_messages[0]["content"]
        if kwargs.get("stream"):
            # Split response across chunks to test StreamTokenBuffer
            mid = len(prompt_text) // 2
            return iter([
                _Chunk(choices=[_StreamChoice(delta=_Delta(content=prompt_text[:mid]))]),
                _Chunk(choices=[_StreamChoice(delta=_Delta(content=prompt_text[mid:]))]),
            ])
        return _Resp(choices=[_Choice(message=_Msg(content=f"Echo: {prompt_text}"))])


class _FakeChat:
    def __init__(self) -> None:
        self.completions = _FakeCompletions()


class _FakeOpenAI:
    def __init__(self) -> None:
        self.chat = _FakeChat()


def test_sdk_version_and_sanitize_detokenize() -> None:
    assert __version__ == "1.2.0"
    res = sanitize("PAN ABCPK1234F", use_ner=False)
    assert "ABCPK1234F" not in res.text
    assert res.entity_counts.get("PAN") == 1
    restored = detokenize(res.text)
    assert "ABCPK1234F" in restored


def test_shield_client_restore_tokens_true_and_false() -> None:
    upstream = _FakeOpenAI()
    shield = ShieldClient(upstream, restore_tokens=True, use_ner=False)
    resp = shield.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "My PAN is ABCPK1234F"}],
    )
    # Upstream never saw raw PAN
    assert "ABCPK1234F" not in upstream.chat.completions.last_messages[0]["content"]
    # Caller got restored PAN
    assert "ABCPK1234F" in resp.choices[0].message.content

    shield_no_restore = ShieldClient(upstream, restore_tokens=False, use_ner=False)
    resp2 = shield_no_restore.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "My PAN is ABCPK1234F"}],
    )
    assert "ABCPK1234F" not in resp2.choices[0].message.content


def test_shield_client_streaming() -> None:
    upstream = _FakeOpenAI()
    shield = ShieldClient(upstream, restore_tokens=True, use_ner=False)
    stream = shield.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "PAN ABCPK1234F"}],
        stream=True,
    )
    collected = "".join(
        chunk.choices[0].delta.content if hasattr(chunk, "choices") else str(chunk)
        for chunk in stream
    )
    assert "ABCPK1234F" in collected


def test_cli_sanitize_and_verify_policy(tmp_path: Path, capsys: Any) -> None:
    assert cli_main(["verify-policy"]) == 0
    out = capsys.readouterr().out
    assert "valid" in out

    sample = tmp_path / "sample.txt"
    sample.write_text("PAN ABCPK1234F", encoding="utf-8")
    assert cli_main(["sanitize", "--file", str(sample), "--json", "--no-ner"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "ABCPK1234F" not in payload["text"]
    assert payload["entity_counts"]["PAN"] == 1
