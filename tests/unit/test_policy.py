from pathlib import Path

import pytest

from app.detection.models import Candidate
from app.policy import (
    EntityPolicy,
    PolicyBlockedError,
    PolicyConfig,
    PolicyLoadError,
    apply_policy,
    load_default_policy,
    load_policy,
)
from app.vault.base import InMemoryVault


def test_load_default_policy_and_strict_yaml_rejection(tmp_path: Path) -> None:
    default_cfg = load_default_policy()
    assert default_cfg.fail_closed is True
    assert "AADHAAR" in default_cfg.entities
    assert default_cfg.entities["AADHAAR"].action == "tokenize"

    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text("version: 1\nunknown_key: true\n", encoding="utf-8")
    with pytest.raises(PolicyLoadError):
        load_policy(bad_yaml)


def test_apply_policy_actions_and_right_to_left_offsets() -> None:
    text = "PAN ABCPK0000F, Phone 9000000000, DOB 01/01/1990, IFSC DEMO0TEST01"
    candidates = [
        Candidate("PAN", text.index("ABCPK0000F"), text.index("ABCPK0000F") + 10, 0.95, "context"),
        Candidate(
            "PHONE", text.index("9000000000"), text.index("9000000000") + 10, 0.94, "context"
        ),
        Candidate("DOB", text.index("01/01/1990"), text.index("01/01/1990") + 10, 0.90, "context"),
        Candidate(
            "IFSC", text.index("DEMO0TEST01"), text.index("DEMO0TEST01") + 11, 0.94, "context"
        ),
    ]
    policy = PolicyConfig(
        entities={
            "PAN": EntityPolicy(action="tokenize"),
            "PHONE": EntityPolicy(action="mask", keep_last=4),
            "DOB": EntityPolicy(action="redact"),
            "IFSC": EntityPolicy(action="allow"),
        }
    )
    vault = InMemoryVault()
    secret = b"test-session-secret-32-bytes-ok!"
    result = apply_policy(
        text,
        candidates,
        policy,
        session_id="sess-1",
        session_secret=secret,
        vault=vault,
    )

    assert "ABCPK0000F" not in result.text
    assert "9000000000" not in result.text
    assert "01/01/1990" not in result.text
    assert "******0000" in result.text
    assert "[REDACTED:DOB]" in result.text
    assert "IFSC DEMO0TEST01" in result.text
    assert result.tokens_created == 1
    assert result.entity_counts == {"PAN": 1, "PHONE": 1, "DOB": 1, "IFSC": 1}

    # Verify deterministic per-session HMAC token and vault lookup
    token_start = result.text.index("<PAN_")
    token_end = result.text.index(">", token_start) + 1
    token = result.text[token_start:token_end]
    assert vault.resolve("sess-1", token) == "ABCPK0000F"
    assert vault.resolve("sess-2", token) is None

    # Different session secret must produce a different token
    other = apply_policy(
        text,
        candidates,
        policy,
        session_id="sess-2",
        session_secret=b"different-secret",
        vault=vault,
    )
    assert token not in other.text


def test_block_action_and_zero_pii_leak_in_results_and_exceptions() -> None:
    secret_aadhaar = "200000000009"
    text = f"Aadhaar {secret_aadhaar}"
    candidates = [Candidate("AADHAAR", 8, 20, 0.98, "context")]
    policy = PolicyConfig(entities={"AADHAAR": EntityPolicy(action="block")})

    with pytest.raises(PolicyBlockedError) as exc_info:
        apply_policy(text, candidates, policy)

    err_msg = str(exc_info.value)
    assert "AADHAAR=1" in err_msg
    assert secret_aadhaar not in err_msg

    # Also verify PolicyResult never leaks raw PII in repr/fields
    tok_policy = PolicyConfig(entities={"AADHAAR": EntityPolicy(action="tokenize")})
    res = apply_policy(
        text,
        candidates,
        tok_policy,
        session_id="sess-leak",
        session_secret=b"leak-check-secret",
        vault=InMemoryVault(),
    )
    assert secret_aadhaar not in res.text
    assert secret_aadhaar not in repr(res)
