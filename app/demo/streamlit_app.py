"""IndiaPII Shield v1.1.1 — 3-Tab Interactive Demo Dashboard."""

from __future__ import annotations

import os
from typing import Any

import httpx
import streamlit as st

from app.detection.normalize import normalize
from app.detection.validators import gstin_check_char, verhoeff_check_digit

API_BASE = os.environ.get("INDIAPII_API_URL", "http://127.0.0.1:8000")
ALPHA_KEY = os.environ.get("ALPHA_API_KEY", "alpha-key")
BETA_KEY = os.environ.get("BETA_API_KEY", "beta-key")

_SYNTH_AADHAAR_BODY = "23456789012"
_SYNTH_AADHAAR = f"{_SYNTH_AADHAAR_BODY[:4]} {_SYNTH_AADHAAR_BODY[4:8]} {_SYNTH_AADHAAR_BODY[8:]}{verhoeff_check_digit(_SYNTH_AADHAAR_BODY)}"
_SYNTH_PAN = "ABCPK1234F"
_SYNTH_GSTIN_PREFIX = f"27{_SYNTH_PAN}1Z"
_SYNTH_GSTIN = f"{_SYNTH_GSTIN_PREFIX}{gstin_check_char(_SYNTH_GSTIN_PREFIX)}"


def leaked_canaries(outbound_text: str, canaries: list[str]) -> list[str]:
    """Return any planted canary strings that survived into outbound_text."""
    norm_out = normalize(outbound_text).text
    return [c for c in canaries if normalize(c).text in norm_out]


PRESETS: dict[str, dict[str, Any]] = {
    "Indian KYC (Title-less Name + PAN + Phone + Aadhaar)": {
        "text": (
            f"Customer Ramesh Kumar submitted KYC. "
            f"PAN: {_SYNTH_PAN}, Phone: +91 98765-43210, Aadhaar: {_SYNTH_AADHAAR}."
        ),
        "canaries": ["Ramesh Kumar", _SYNTH_PAN, "+91 98765-43210", _SYNTH_AADHAAR],
    },
    "Support Ticket (Honorific + UPI + GSTIN)": {
        "text": (
            f"Mr. Arun Sharma reported an issue with UPI arun.sharma@okicici "
            f"for GSTIN {_SYNTH_GSTIN}."
        ),
        "canaries": ["Arun Sharma", "arun.sharma@okicici", _SYNTH_GSTIN],
    },
}


def main() -> None:
    st.set_page_config(page_title="IndiaPII Shield v1.1.1", layout="wide")
    st.title("IndiaPII Shield v1.1.1 — DPDP-Aligned PII Firewall")

    if "last_tokenized_text" not in st.session_state:
        st.session_state["last_tokenized_text"] = "Customer <PERSON_demo> PAN <PAN_demo>"

    tab1, tab2, tab3 = st.tabs([
        "1. Live PII Firewall & Canary Guard",
        "2. Sanitized RAG & RBAC Detokenization",
        "3. Tamper-Evident Audit & Benchmarks",
    ])

    with tab1:
        st.subheader("Live PII Firewall & Honest Canary Leak Guard")
        firewall_on = st.toggle("PII Firewall Enabled", value=True)
        preset_name = st.selectbox("Preset Sample", list(PRESETS.keys()))
        preset = PRESETS[preset_name]

        user_text = st.text_area("Input Prompt", value=preset["text"], height=120)
        canaries_raw = st.text_input(
            "Planted Canaries (comma-separated)",
            value=", ".join(preset["canaries"]),
        )
        canaries = [c.strip() for c in canaries_raw.split(",") if c.strip()]

        if st.button("Send to Firewall / LLM Proxy"):
            if firewall_on:
                resp = httpx.post(
                    f"{API_BASE}/v1/sanitize",
                    headers={"Authorization": f"Bearer {ALPHA_KEY}"},
                    json={"text": user_text, "session_id": "demo-session"},
                    timeout=10.0,
                )
                resp.raise_for_status()
                data = resp.json()
                outbound = data["text"]
                st.session_state["last_tokenized_text"] = outbound
                st.json({"entity_counts": data.get("entity_counts", {}), "tokens_created": data.get("tokens_created", 0)})
            else:
                outbound = user_text

            st.text_area("Outbound Text Reaching LLM", value=outbound, height=120)
            leaked = leaked_canaries(outbound, canaries)
            st.metric("Planted canaries that reached the LLM", f"{len(leaked)} of {len(canaries)}")
            if leaked:
                st.error(f"Leaked canaries: {', '.join(leaked)}")
            else:
                st.success("Zero planted canaries reached the LLM.")

    with tab2:
        st.subheader("Sanitized RAG & RBAC Detokenization")
        st.info("Step 1: Click Ingest Document -> Step 2: Click Run RAG Query")
        rag_doc = st.text_area(
            "Document to Ingest",
            value=f"Customer Kavita Nair (PAN: {_SYNTH_PAN}, Phone: +91 98765-43210) opened an account.",
            height=100,
        )
        if st.button("Ingest Document (POST /v1/documents)"):
            r = httpx.post(
                f"{API_BASE}/v1/documents",
                headers={"Authorization": f"Bearer {ALPHA_KEY}"},
                json={"doc_id": "demo-doc-1", "text": rag_doc},
                timeout=10.0,
            )
            st.write(f"Status: {r.status_code}", r.json())

        query_text = st.text_input("RAG Query", value="What is Kavita Nair's PAN and phone number?")
        if st.button("Run RAG Query (POST /v1/query)"):
            r = httpx.post(
                f"{API_BASE}/v1/query",
                headers={"Authorization": f"Bearer {ALPHA_KEY}"},
                json={"query": query_text, "top_k": 3},
                timeout=10.0,
            )
            st.write(f"Status: {r.status_code}", r.json())

        st.divider()
        st.subheader("RBAC Detokenization Check")
        token_text = st.text_input(
            "Tokenized Text (auto-filled from Tab 1)",
            value=st.session_state["last_tokenized_text"],
        )
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("Detokenize as Admin (alpha-key)"):
                r = httpx.post(
                    f"{API_BASE}/v1/detokenize",
                    headers={"Authorization": f"Bearer {ALPHA_KEY}"},
                    json={"text": token_text, "session_id": "demo-session"},
                    timeout=10.0,
                )
                st.write(f"Admin Status: {r.status_code}", r.json())
        with col_b:
            if st.button("Detokenize as Viewer (beta-key)"):
                r = httpx.post(
                    f"{API_BASE}/v1/detokenize",
                    headers={"Authorization": f"Bearer {BETA_KEY}"},
                    json={"text": token_text, "session_id": "demo-session"},
                    timeout=10.0,
                )
                st.write(f"Viewer Status: {r.status_code}", r.json())

    with tab3:
        st.subheader("Tamper-Evident Audit Chain & v1.1.0 Held-Out Benchmarks")
        if st.button("Verify Audit Chain (GET /v1/audit/verify)"):
            r = httpx.get(
                f"{API_BASE}/v1/audit/verify",
                headers={"Authorization": f"Bearer {ALPHA_KEY}"},
                timeout=10.0,
            )
            st.write(f"Status: {r.status_code}", r.json())

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Overall Held-Out Recall", "97.81%", "313 / 320")
        c2.metric("PERSON Recall (v1.1)", "82.5%", "33 / 40")
        c3.metric("Structured IDs Recall", "100.0%", "280 / 280")
        c4.metric("Latency (p50 / p95)", "8.51 ms", "p95: 15.11 ms")


if __name__ == "__main__":
    main()
