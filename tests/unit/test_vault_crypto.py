from __future__ import annotations

import os

import pytest
from cryptography.exceptions import InvalidTag

from app.vault.crypto import (
    DerivedKeys,
    VaultEntry,
    decrypt,
    derive_keys,
    encrypt,
    generate_dek,
    hmac_token,
)


def test_generate_dek_returns_32_bytes() -> None:
    dek = generate_dek()
    assert len(dek) == 32


def test_generate_dek_is_random() -> None:
    dek1 = generate_dek()
    dek2 = generate_dek()
    assert dek1 != dek2


def test_derive_keys_produces_two_distinct_32_byte_keys() -> None:
    dek = generate_dek()
    keys = derive_keys(dek)

    assert isinstance(keys, DerivedKeys)
    assert len(keys.enc_key) == 32
    assert len(keys.token_hmac_key) == 32
    assert keys.enc_key != keys.token_hmac_key


def test_derive_keys_is_deterministic() -> None:
    dek = generate_dek()
    keys1 = derive_keys(dek)
    keys2 = derive_keys(dek)
    assert keys1.enc_key == keys2.enc_key
    assert keys1.token_hmac_key == keys2.token_hmac_key


def test_encrypt_decrypt_roundtrip() -> None:
    dek = generate_dek()
    keys = derive_keys(dek)
    plaintext = b"sensitive PII value"
    nonce = os.urandom(12)
    aad = b"session-123:token-456"

    ciphertext = encrypt(keys.enc_key, plaintext, nonce, aad)
    decrypted = decrypt(keys.enc_key, ciphertext, nonce, aad)

    assert decrypted == plaintext


def test_encrypt_decrypt_wrong_nonce_fails() -> None:
    dek = generate_dek()
    keys = derive_keys(dek)
    plaintext = b"test"
    nonce1 = os.urandom(12)
    nonce2 = os.urandom(12)
    aad = b"aad"

    ciphertext = encrypt(keys.enc_key, plaintext, nonce1, aad)
    with pytest.raises(InvalidTag):
        decrypt(keys.enc_key, ciphertext, nonce2, aad)


def test_encrypt_decrypt_wrong_aad_fails() -> None:
    dek = generate_dek()
    keys = derive_keys(dek)
    plaintext = b"test"
    nonce = os.urandom(12)
    aad1 = b"aad1"
    aad2 = b"aad2"

    ciphertext = encrypt(keys.enc_key, plaintext, nonce, aad1)
    with pytest.raises(InvalidTag):
        decrypt(keys.enc_key, ciphertext, nonce, aad2)


def test_encrypt_decrypt_wrong_key_fails() -> None:
    dek1 = generate_dek()
    dek2 = generate_dek()
    keys1 = derive_keys(dek1)
    keys2 = derive_keys(dek2)
    plaintext = b"test"
    nonce = os.urandom(12)
    aad = b"aad"

    ciphertext = encrypt(keys1.enc_key, plaintext, nonce, aad)
    with pytest.raises(InvalidTag):
        decrypt(keys2.enc_key, ciphertext, nonce, aad)


def test_hmac_token_deterministic() -> None:
    key = os.urandom(32)
    token = "<AADHAAR_abc123>"
    hmac1 = hmac_token(key, token)
    hmac2 = hmac_token(key, token)
    assert hmac1 == hmac2


def test_hmac_token_different_keys_different_output() -> None:
    key1 = os.urandom(32)
    key2 = os.urandom(32)
    token = "<AADHAAR_abc123>"
    assert hmac_token(key1, token) != hmac_token(key2, token)


def test_vault_entry_serialization() -> None:
    entry = VaultEntry(
        token="<AADHAAR_abc123>",
        nonce="nonce_b64",
        ciphertext="cipher_b64",
        aad="aad_b64",
        wrapped_dek_ref="kek-1",
        created_at=1234567890.0,
        ttl_seconds=3600,
    )
    json_str = entry.to_json()
    parsed = VaultEntry.from_json(json_str)

    assert parsed.token == entry.token
    assert parsed.nonce == entry.nonce
    assert parsed.ciphertext == entry.ciphertext
    assert parsed.aad == entry.aad
    assert parsed.wrapped_dek_ref == entry.wrapped_dek_ref
    assert parsed.created_at == entry.created_at
    assert parsed.ttl_seconds == entry.ttl_seconds