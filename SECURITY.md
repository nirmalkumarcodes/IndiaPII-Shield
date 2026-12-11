# Security Policy

## Reporting a Vulnerability

**Please do not open public GitHub issues for active security vulnerabilities.**

If you discover a security issue in IndiaPII Shield, please report it privately using one of the following channels:

1. **GitHub Private Vulnerability Reporting / Security Advisories:** Use the **Security → Advisories → Report a vulnerability** flow on the [IndiaPII-Shield repository](https://github.com/nirmalkumarcodes/IndiaPII-Shield/security/advisories).
2. **Maintainer Contact:** Reach out directly to the repository maintainer via their GitHub profile (`@nirmalkumarcodes`) if private advisory reporting is unavailable.

Please include:
- A clear description of the vulnerability and potential impact.
- Minimal reproduction steps using **synthetic data only** (never include real personal identifiers).
- Any suggested remediation, if known.

---

## Security Architecture Scope

IndiaPII Shield is designed as a defense-in-depth PII firewall for LLM applications and RAG pipelines:

- **Local `AES-256-GCM` Vaulting:** In SDK mode (`LocalAESVault`), reversible tokens are encrypted in-memory with `AES-256-GCM` using per-entry nonces and authenticated associated data (`tenant_id`, `session_id`, `token`). In server mode, the Redis vault uses envelope encryption with per-session DEKs, HKDF-derived keys, and TTL-bound lifecycle management.
- **Irreversible Masking & Fail-Closed Defaults:** Policies support irreversible `mask` (e.g., partial suffix retention) and `redact`/`block` actions, and the firewall fails closed by default (`fail_closed: true`) when detection errors occur. Note that in [`app/policy/default_policy.yaml`](app/policy/default_policy.yaml), `AADHAAR` defaults to `tokenize (keep_last: 4)`; switch it to `mask` or `redact` if your deployment requires irreversible Aadhaar masking.
- **Zero Telemetry:** IndiaPII Shield performs no outbound telemetry, analytics, or phone-home calls. No raw PII is logged in audit events, exceptions, or metrics.
- **Known Limits of Probabilistic NER:** Structured identifiers (Aadhaar, PAN, GSTIN, IFSC, UPI, Phone, Email) are matched deterministically using normalization, regex, and checksums (Verhoeff, Luhn, GSTIN mod-36). Unstructured `PERSON` name detection relies on probabilistic `spaCy` NER (`en_core_web_sm`), which can miss unseen title-less Indian names or occasionally over-mask capitalized phrases.
- **No Legal Certification:** IndiaPII Shield provides engineering safeguards aligned with India's DPDP Act, 2023; it does not certify legal or regulatory compliance.
