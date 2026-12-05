import os

import pytest
from cryptography.exceptions import InvalidTag

from app.vault.crypto import (
    VaultEntry,
    build_aad,
    decrypt,
    derive_keys,
    encrypt,
    generate_dek,
    hmac_token,
)
from app.vault.keys import LocalKeyProvider


def test_generate_dek_length_and_uniqueness() -> None:
    dek1 = generate_dek()
    dek2 = generate_dek()
    assert len(dek1) == 32
    assert len(dek2) == 32
    assert dek1 != dek2


def test_derive_keys_distinct_and_hidden_from_repr() -> None:
    dek = generate_dek()
    keys = derive_keys(dek)
    assert len(keys.enc_key) == 32
    assert len(keys.token_hmac_key) == 32
    assert keys.enc_key != keys.token_hmac_key
    assert keys.enc_key.hex() not in repr(keys)
    assert keys.token_hmac_key.hex() not in repr(keys)


def test_local_key_provider_hides_master_key_from_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    import base64

    raw_master = os.urandom(32)
    monkeypatch.setenv("VAULT_MASTER_KEY", base64.b64encode(raw_master).decode())
    provider = LocalKeyProvider()
    assert repr(provider) == "LocalKeyProvider(<redacted>)"
    assert raw_master.hex() not in repr(provider)


def test_encrypt_decrypt_roundtrip_and_length_validation() -> None:
    dek = generate_dek()
    keys = derive_keys(dek)
    plaintext = b"sensitive PII value"
    aad = build_aad("kek-1", "session-123", "<PAN_0123456789>")

    nonce, ciphertext = encrypt(keys.enc_key, plaintext, aad)
    assert len(nonce) == 12
    assert ciphertext != plaintext
    assert decrypt(keys.enc_key, ciphertext, nonce, aad) == plaintext

    with pytest.raises(ValueError):
        encrypt(b"short-key", plaintext, aad)
    with pytest.raises(ValueError):
        decrypt(b"short-key", ciphertext, nonce, aad)
    with pytest.raises(ValueError):
        decrypt(keys.enc_key, ciphertext, b"bad-nonce", aad)


def test_encrypt_decrypt_wrong_nonce_aad_or_key_fails() -> None:
    dek1 = generate_dek()
    dek2 = generate_dek()
    keys1 = derive_keys(dek1)
    keys2 = derive_keys(dek2)
    plaintext = b"test"
    aad1 = build_aad("kek-1", "s1", "t1")
    aad2 = build_aad("kek-1", "s1", "t2")

    nonce, ciphertext = encrypt(keys1.enc_key, plaintext, aad1)

    with pytest.raises(InvalidTag):
        decrypt(keys1.enc_key, ciphertext, os.urandom(12), aad1)
    with pytest.raises(InvalidTag):
        decrypt(keys1.enc_key, ciphertext, nonce, aad2)
    with pytest.raises(InvalidTag):
        decrypt(keys2.enc_key, ciphertext, nonce, aad1)


def test_hmac_token_and_vault_entry_without_aad() -> None:
    dek = generate_dek()
    keys = derive_keys(dek)
    mac = hmac_token(keys.token_hmac_key, "<PAN_0123456789>")
    assert len(mac) == 64

    entry = VaultEntry(
        token="<AADHAAR_0123456789>",
        nonce="nonce_b64",
        ciphertext="cipher_b64",
        wrapped_dek_ref="kek-1",
        created_at=1234567890.0,
        ttl_seconds=3600,
    )
    serialized = entry.to_json()
    assert "aad" not in serialized
    assert VaultEntry.from_json(serialized) == entry
