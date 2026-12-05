from __future__ import annotations

import base64
import os
import time
from typing import cast

import redis

from app.vault.crypto import VaultEntry, decrypt, derive_keys, encrypt, generate_dek
from app.vault.keys import KeyProvider


class RedisVault:
    """Redis-backed Vault implementation with envelope encryption."""

    _SESSION_PREFIX = "vault:session:"
    _DEK_KEY_SUFFIX = ":dek"

    def __init__(
        self,
        client: redis.Redis,
        key_provider: KeyProvider,
        default_kek_id: str = "default",
        default_ttl_seconds: int = 3600,
    ) -> None:
        self._client = client
        self._key_provider = key_provider
        self._default_kek_id = default_kek_id
        self._default_ttl = default_ttl_seconds

    def _session_key(self, session_id: str) -> str:
        return f"{self._SESSION_PREFIX}{session_id}"

    def _dek_key(self, session_id: str) -> str:
        return f"{self._session_key(session_id)}{self._DEK_KEY_SUFFIX}"

    def _get_or_create_dek(self, session_id: str) -> tuple[bytes, bytes]:
        """Get or create a DEK for the session, returning (dek, wrapped_dek)."""
        dek_key = self._dek_key(session_id)
        wrapped_b64 = cast(bytes | str | None, self._client.get(dek_key))
        if wrapped_b64:
            wrapped = base64.b64decode(wrapped_b64)
            dek = self._key_provider.unwrap_dek(wrapped, self._default_kek_id)
            return dek, wrapped

        dek = generate_dek()
        wrapped = self._key_provider.wrap_dek(dek, self._default_kek_id)
        pipe = self._client.pipeline()
        pipe.set(dek_key, base64.b64encode(wrapped).decode())
        pipe.expire(dek_key, self._default_ttl)
        pipe.execute()  # type: ignore[no-untyped-call]
        return dek, wrapped

    def store(
        self,
        session_id: str,
        token: str,
        value: str,
        *,
        kek_id: str | None = None,
        ttl_seconds: int | None = None,
    ) -> None:
        """Store a token -> value mapping with envelope encryption."""
        kek_id = kek_id or self._default_kek_id
        ttl = ttl_seconds or self._default_ttl

        dek, wrapped_dek = self._get_or_create_dek(session_id)
        derived = derive_keys(dek)

        nonce = os.urandom(12)
        aad = f"{session_id}:{token}".encode()
        ciphertext = encrypt(derived.enc_key, value.encode(), nonce, aad)

        entry = VaultEntry(
            token=token,
            nonce=base64.b64encode(nonce).decode(),
            ciphertext=base64.b64encode(ciphertext).decode(),
            aad=base64.b64encode(aad).decode(),
            wrapped_dek_ref=kek_id,
            created_at=time.time(),
            ttl_seconds=ttl,
        )

        session_key = self._session_key(session_id)
        pipe = self._client.pipeline()
        pipe.hset(session_key, token, entry.to_json())
        pipe.expire(session_key, ttl)
        pipe.execute()  # type: ignore[no-untyped-call]

    def resolve(self, session_id: str, token: str) -> str | None:
        """Resolve a token to its original value."""
        session_key = self._session_key(session_id)
        data = cast(bytes | str | None, self._client.hget(session_key, token))
        if not data:
            return None

        if isinstance(data, bytes):
            data = data.decode()
        entry = VaultEntry.from_json(data)
        wrapped_b64 = cast(bytes | str | None, self._client.get(self._dek_key(session_id)))
        if not wrapped_b64:
            return None
        wrapped_dek = base64.b64decode(wrapped_b64)

        dek = self._key_provider.unwrap_dek(wrapped_dek, entry.wrapped_dek_ref)
        derived = derive_keys(dek)

        nonce = base64.b64decode(entry.nonce)
        ciphertext = base64.b64decode(entry.ciphertext)
        aad = base64.b64decode(entry.aad)

        try:
            plaintext = decrypt(derived.enc_key, ciphertext, nonce, aad)
            return plaintext.decode()
        except Exception:
            return None

    def delete_session(self, session_id: str) -> None:
        """Delete all data for a session."""
        session_key = self._session_key(session_id)
        dek_key = self._dek_key(session_id)
        self._client.delete(session_key, dek_key)

    def rotate_kek(self, new_kek_id: str) -> int:
        """Rotate KEK by re-wrapping all session DEKs and updating entry references."""
        pattern = f"{self._SESSION_PREFIX}*{self._DEK_KEY_SUFFIX}"
        count = 0
        for dek_key in self._client.scan_iter(match=pattern):
            wrapped_b64 = cast(bytes | str | None, self._client.get(dek_key))
            if not wrapped_b64:
                continue
            wrapped = base64.b64decode(wrapped_b64)
            prefix_removed = dek_key.removeprefix(self._SESSION_PREFIX)
            session_id = prefix_removed.removesuffix(self._DEK_KEY_SUFFIX)
            dek = self._key_provider.unwrap_dek(wrapped, self._default_kek_id)
            new_wrapped = self._key_provider.wrap_dek(dek, new_kek_id)
            self._client.set(dek_key, base64.b64encode(new_wrapped).decode())

            # Update all entries in this session to reference the new KEK ID
            session_key = self._session_key(session_id)
            entries = cast(
                dict[bytes | str, bytes | str],
                self._client.hgetall(session_key),
            )
            if entries:
                pipe = self._client.pipeline()
                for token, entry_json in entries.items():
                    if isinstance(token, bytes):
                        token = token.decode()
                    if isinstance(entry_json, bytes):
                        entry_json = entry_json.decode()
                    entry = VaultEntry.from_json(entry_json)
                    # Create new entry with updated wrapped_dek_ref
                    updated_entry = VaultEntry(
                        token=entry.token,
                        nonce=entry.nonce,
                        ciphertext=entry.ciphertext,
                        aad=entry.aad,
                        wrapped_dek_ref=new_kek_id,
                        created_at=entry.created_at,
                        ttl_seconds=entry.ttl_seconds,
                    )
                    pipe.hset(session_key, token, updated_entry.to_json())
                pipe.execute()  # type: ignore[no-untyped-call]
            count += 1
        self._default_kek_id = new_kek_id
        return count