from __future__ import annotations

import base64
import json
import time
from typing import cast

import redis
from cryptography.exceptions import InvalidTag

from app.vault.crypto import (
    VaultEntry,
    VaultIntegrityError,
    build_aad,
    decrypt,
    derive_keys,
    encrypt,
    generate_dek,
)
from app.vault.keys import KeyProvider


class RedisVault:
    """Redis-backed Vault storing DEK + entries in a single tenant/session hash."""

    _DEK_FIELD = "__dek__"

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

    def _session_key(self, tenant_id: str, session_id: str) -> str:
        return f"vault:tenant:{tenant_id}:session:{session_id}"

    @staticmethod
    def _encode_dek(wrapped_dek: bytes, kek_id: str) -> str:
        return json.dumps(
            {
                "wrapped_dek": base64.b64encode(wrapped_dek).decode(),
                "kek_id": kek_id,
            }
        )

    @staticmethod
    def _decode_dek(raw: bytes | str) -> tuple[bytes, str]:
        if isinstance(raw, bytes):
            raw = raw.decode()
        obj = json.loads(raw)
        return base64.b64decode(obj["wrapped_dek"]), str(obj["kek_id"])

    def _get_or_create_dek(self, session_id: str, tenant_id: str) -> tuple[bytes, str]:
        """Atomically get or create the session DEK inside the session hash via HSETNX."""
        session_key = self._session_key(tenant_id, session_id)
        existing_raw = cast(bytes | str | None, self._client.hget(session_key, self._DEK_FIELD))
        if existing_raw:
            wrapped, kek_id = self._decode_dek(existing_raw)
            return self._key_provider.unwrap_dek(wrapped, kek_id), kek_id

        dek = generate_dek()
        kek_id = self._default_kek_id
        wrapped = self._key_provider.wrap_dek(dek, kek_id)
        created = cast(
            int,
            self._client.hsetnx(session_key, self._DEK_FIELD, self._encode_dek(wrapped, kek_id)),
        )
        if created == 1:
            self._client.expire(session_key, self._default_ttl)
            return dek, kek_id

        # Another concurrent writer won HSETNX; re-read and unwrap their DEK.
        winner_raw = cast(bytes | str | None, self._client.hget(session_key, self._DEK_FIELD))
        if not winner_raw:
            raise VaultIntegrityError("Session DEK missing after HSETNX race")
        wrapped_win, kek_id_win = self._decode_dek(winner_raw)
        return self._key_provider.unwrap_dek(wrapped_win, kek_id_win), kek_id_win

    def get_token_hmac_key(self, session_id: str, *, tenant_id: str = "default") -> bytes:
        """Return the per-session token HMAC key derived from the session DEK."""
        dek, _ = self._get_or_create_dek(session_id, tenant_id)
        return derive_keys(dek).token_hmac_key

    def store(
        self,
        session_id: str,
        token: str,
        value: str,
        *,
        tenant_id: str = "default",
        ttl_seconds: int | None = None,
    ) -> None:
        """Store a token -> value mapping inside the session hash, preserving existing TTL."""
        dek, _ = self._get_or_create_dek(session_id, tenant_id)
        derived = derive_keys(dek)

        aad = build_aad(tenant_id, session_id, token)
        nonce, ciphertext = encrypt(derived.enc_key, value.encode(), aad)

        session_key = self._session_key(tenant_id, session_id)
        entry = VaultEntry(
            token=token,
            nonce=base64.b64encode(nonce).decode(),
            ciphertext=base64.b64encode(ciphertext).decode(),
            created_at=time.time(),
            ttl_seconds=ttl_seconds or self._default_ttl,
        )

        # HSET on an existing hash key preserves its remaining TTL (keepttl semantics).
        self._client.hset(session_key, token, entry.to_json())
        if ttl_seconds is not None:
            self._client.expire(session_key, ttl_seconds)

    def resolve(
        self,
        session_id: str,
        token: str,
        *,
        tenant_id: str = "default",
    ) -> str | None:
        """Resolve a token; raises VaultIntegrityError if GCM authentication fails."""
        session_key = self._session_key(tenant_id, session_id)
        data = cast(bytes | str | None, self._client.hget(session_key, token))
        if not data:
            return None

        if isinstance(data, bytes):
            data = data.decode()
        entry = VaultEntry.from_json(data)

        dek_raw = cast(bytes | str | None, self._client.hget(session_key, self._DEK_FIELD))
        if not dek_raw:
            raise VaultIntegrityError("Session DEK missing for stored entry")
        wrapped_dek, kek_id = self._decode_dek(dek_raw)

        dek = self._key_provider.unwrap_dek(wrapped_dek, kek_id)
        derived = derive_keys(dek)

        nonce = base64.b64decode(entry.nonce)
        ciphertext = base64.b64decode(entry.ciphertext)
        aad = build_aad(tenant_id, session_id, token)

        try:
            plaintext = decrypt(derived.enc_key, ciphertext, nonce, aad)
            return plaintext.decode()
        except InvalidTag as exc:
            raise VaultIntegrityError("Vault entry failed AES-GCM authentication") from exc

    def delete_session(self, session_id: str, *, tenant_id: str = "default") -> None:
        """Delete the entire session hash (DEK + all entries)."""
        self._client.delete(self._session_key(tenant_id, session_id))

    def rotate_kek(self, new_kek_id: str) -> int:
        """Atomically re-wrap each session's DEK without touching or re-encrypting entries."""
        pattern = "vault:tenant:*:session:*"
        count = 0
        for raw_key in self._client.scan_iter(match=pattern):
            session_key = raw_key.decode() if isinstance(raw_key, bytes) else str(raw_key)
            with self._client.pipeline() as pipe:
                while True:
                    try:
                        pipe.watch(session_key)  # type: ignore[no-untyped-call]
                        dek_raw = cast(
                            bytes | str | None,
                            pipe.hget(session_key, self._DEK_FIELD),
                        )
                        if not dek_raw:
                            pipe.unwatch()
                            break
                        wrapped, old_kek_id = self._decode_dek(dek_raw)
                        dek = self._key_provider.unwrap_dek(wrapped, old_kek_id)
                        new_wrapped = self._key_provider.wrap_dek(dek, new_kek_id)
                        pipe.multi()
                        pipe.hset(
                            session_key,
                            self._DEK_FIELD,
                            self._encode_dek(new_wrapped, new_kek_id),
                        )
                        pipe.execute()  # type: ignore[no-untyped-call]
                        count += 1
                        break
                    except redis.WatchError:
                        continue
        self._default_kek_id = new_kek_id
        return count
