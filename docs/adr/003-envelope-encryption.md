# ADR-003: Envelope Encryption for Vault

- **Status:** Accepted
- **Date:** 2026-12-05

## Context
The vault must store PII values reversibly for detokenization while ensuring:
1. No plaintext ever written to Redis (even in memory dumps or backups)
2. Key rotation without re-encrypting all values
3. Standard, auditable cryptography (no custom implementations)
4. Fail-closed behavior if Redis is unavailable

## Decision
Use envelope encryption with the following construction:

### Key Hierarchy
- **Master Key (MK)**: 32-byte base64 value from `VAULT_MASTER_KEY` env var
- **Key Encryption Keys (KEKs)**: Derived per `kek_id` via HKDF-SHA256(MK, info=kek_id)
- **Data Encryption Keys (DEKs)**: Random 32-byte per session, wrapped by KEK
- **Encryption Key / Token-HMAC Key**: Derived from DEK via HKDF-SHA256 with distinct info strings

### Encryption
- Algorithm: AES-256-GCM (via `cryptography.hazmat.primitives.ciphers.aead.AESGCM`)
- Nonce: 12 random bytes per entry
- AAD: `session_id:token` (binds entry to session and token)
- Ciphertext: nonce || ciphertext || tag (standard AES-GCM output)

### Storage
- Redis hash per session: `vault:session:{session_id}` → `{token: VaultEntry JSON}`
- Wrapped DEK per session: `vault:session:{session_id}:dek` → wrapped DEK bytes
- TTL on session key for automatic cleanup

### Key Rotation
- New KEK derived from same MK with new `kek_id`
- Scan all session DEKs, unwrap with old KEK, rewrap with new KEK
- Atomic per-DEK; no value re-encryption needed

### Fail-Closed
- All vault operations raise on Redis connection errors
- Service layer propagates exceptions (does not swallow)

## Alternatives Considered

### Direct MK Encryption
Encrypt values directly with master key. Rejected: no key rotation without re-encrypting all values; single key compromise exposes all data.

### Per-Value DEK
Generate new DEK per entry. Rejected: excessive key management overhead; rotation requires scanning all entries.

### Fernet / NaCl SecretBox
High-level libraries. Rejected: less control over AAD binding and key hierarchy; envelope encryption is more transparent for audit.

## Trade-offs
- **Complexity**: More components than single-key encryption, but each is simple and testable
- **Latency**: One extra decrypt (unwrap DEK) per operation; negligible with local Redis
- **Operational**: Requires secure `VAULT_MASTER_KEY` management; rotation procedure documented