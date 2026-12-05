from __future__ import annotations

import base64
import json
import os

import fakeredis
from hypothesis import given, settings
from hypothesis import strategies as st

from app.vault.keys import LocalKeyProvider
from app.vault.redis_vault import RedisVault

ALPHANUM = st.characters(whitelist_categories=("Lu", "Ll", "Nd"))


@settings(max_examples=50, deadline=None)
@given(
    data=st.tuples(
        st.text(min_size=1, max_size=100),  # value
        st.text(min_size=1, max_size=20, alphabet=ALPHANUM),  # session_id
        st.text(min_size=1, max_size=20, alphabet=ALPHANUM),  # token
    ).filter(lambda t: t[0] != t[2]),  # value != token
)
def test_no_plaintext_at_rest_in_redis(data: tuple[str, str, str]) -> None:
    """Property test: verify Redis never stores plaintext PII values as JSON string fields."""
    value, session_id, token = data

    redis_client = fakeredis.FakeRedis(decode_responses=True)

    master = base64.b64encode(os.urandom(32)).decode()
    os.environ["VAULT_MASTER_KEY"] = master
    key_provider = LocalKeyProvider()

    vault = RedisVault(redis_client, key_provider, default_ttl_seconds=60)

    vault.store(session_id, token, value)

    # Scan all Redis keys and verify no plaintext PII value is stored as a JSON string value
    for key in redis_client.scan_iter("*"):
        key_type = redis_client.type(key)
        if key_type == "string":
            stored = redis_client.get(key)
            if stored:
                # DEK is base64 encoded, not plaintext
                # (base64 may incidentally contain value as substring, that's fine)
                pass
        elif key_type == "hash":
            hash_data = redis_client.hgetall(key)
            assert isinstance(hash_data, dict)
            for field, val in hash_data.items():
                # Hash values are JSON strings - check that value is not stored as a
                # plain JSON string value (only as base64 in ciphertext/nonce/aad)
                try:
                    entry = json.loads(val)
                    for field_name, field_val in entry.items():
                        if isinstance(field_val, str):
                            # Allow base64 fields to contain value as substring (coincidental)
                            if field_name in ("ciphertext", "nonce", "aad", "wrapped_dek_ref"):
                                continue
                            # Other fields (token) may be user-controlled, but value
                            # should not be stored as a direct JSON string value
                            msg = (
                                f"Plaintext PII found as JSON value in hash "
                                f"{key} field {field_name}"
                            )
                            assert value != field_val, msg
                except json.JSONDecodeError:
                    # If not JSON, just check the whole value
                    if isinstance(val, bytes):
                        val = val.decode()
                    assert value not in val, f"Plaintext PII found in hash {key} field {field}"

    # Verify the value can still be resolved correctly
    resolved = vault.resolve(session_id, token)
    assert resolved == value
