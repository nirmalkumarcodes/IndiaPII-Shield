"""IndiaPII Shield — Standalone Python SDK for DPDP-aligned LLM PII firewall."""

from indiapii_shield.sdk import SanitizeResult, ShieldClient, detokenize, sanitize

__version__ = "1.2.0"

__all__ = [
    "SanitizeResult",
    "ShieldClient",
    "__version__",
    "detokenize",
    "sanitize",
]
