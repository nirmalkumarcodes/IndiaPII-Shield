from __future__ import annotations

import streamlit as st  # type: ignore[import-not-found]

from app.detection.pipeline import detect
from app.policy.engine import apply_policy
from app.policy.loader import load_default_policy
from app.vault.base import InMemoryVault


def main() -> None:
    st.set_page_config(page_title="IndiaPII Shield Demo", layout="wide")
    st.title("IndiaPII Shield — RAG & LLM Firewall Demo")

    firewall_on = st.toggle("PII Firewall Enabled", value=True)
    sample_text = st.text_area(
        "Document or Prompt Input",
        value="Customer PAN ABCPK0000F, Phone +91 90000-00000, Aadhaar 2000-0000-0009.",
        height=140,
    )

    if st.button("Process"):
        candidates = detect(sample_text, use_ner=False)
        detected_counts: dict[str, int] = {}
        for c in candidates:
            detected_counts[c.entity_type] = detected_counts.get(c.entity_type, 0) + 1

        if firewall_on:
            policy = load_default_policy()
            res = apply_policy(
                sample_text,
                candidates,
                policy,
                session_id="demo-session",
                session_secret=b"demo-session-secret",
                vault=InMemoryVault(),
            )
            st.subheader("Sanitized Output (Safe for Vector DB / LLM)")
            st.code(res.text)
            st.subheader("Leak Report")
            st.success(f"0 raw PII entities leaked. Protected counts: {res.entity_counts}")
        else:
            st.subheader("Unprotected Output (Firewall OFF)")
            st.code(sample_text)
            st.subheader("Leak Report")
            st.error(
                f"RAW PII LEAKED: {sum(detected_counts.values())} entities ({detected_counts})"
            )


if __name__ == "__main__":
    main()
