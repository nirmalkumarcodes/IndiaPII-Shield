import base64
import os
import uuid

from locust import HttpUser, between, tag, task

ALPHA_API_KEY = os.environ.get("ALPHA_API_KEY", "alpha-test-key")
AUTH_HEADERS = {"Authorization": f"Bearer {ALPHA_API_KEY}"}

SHORT_TEXT = (
    "Please send the invoice to Aarav Sharma at aarav.sharma@alpha-corp.example "
    "or call +91-98765-43210. PAN: ABCDE1234F."
)

# ~3,000 characters (1 standard page of dense text with embedded PII)
ONE_PAGE_TEXT = (
    "CONFIDENTIAL INTERNAL REPORT - TENANT ALPHA\n"
    "On August 14, 2026, on-call engineer Priya Nair (priya.nair@alpha-corp.example, "
    "Employee ID 999-01-4821, IP 10.244.88.19) investigated an expired TLS certificate "
    "on auth-gateway-04. Vendor CloudScale Ltd (IBAN DE89370400440532013000, contact "
    "vikram.rao@cloudscale.example, +91-91234-56789) assisted with certificate rotation. "
) * 8


class PrivacyProxyLoadUser(HttpUser):
    wait_time = between(0.1, 0.5)

    @tag("short_sanitize")
    @task(4)
    def test_short_text_sanitize(self) -> None:
        self.client.post(
            "/v1/sanitize",
            json={"text": SHORT_TEXT},
            headers=AUTH_HEADERS,
            name="01_short_text_sanitize",
        )

    @tag("page_sanitize")
    @task(3)
    def test_one_page_sanitize(self) -> None:
        self.client.post(
            "/v1/sanitize",
            json={"text": ONE_PAGE_TEXT},
            headers=AUTH_HEADERS,
            name="02_one_page_sanitize",
        )

    @tag("proxy_mock")
    @task(2)
    def test_proxy_with_mock_provider(self) -> None:
        self.client.post(
            "/v1/chat/completions",
            json={
                "model": "mock-gpt",
                "messages": [{"role": "user", "content": SHORT_TEXT}],
            },
            headers=AUTH_HEADERS,
            name="03_proxy_mock_provider",
        )

    @tag("ingestion")
    @task(1)
    def test_ingestion_throughput(self) -> None:
        # Unique content per request avoids HMAC idempotency deduplication during throughput test
        unique_id = uuid.uuid4().hex
        content = (
            f"Synthetic Policy Document {unique_id}\n"
            "Annual stipend is $1,450. Payroll Admin: Aarav Sharma "
            "(aarav.sharma@alpha-corp.example)."
        ).encode()

        payload = {
            "idempotency_key": unique_id,
            "filename": f"load_test_{unique_id}.txt",
            "content_b64": base64.b64encode(content).decode("ascii"),
        }

        # Accept 200/202 (queued) or 429 (expected backpressure when ARQ queue is full)
        with self.client.post(
            "/v1/documents",
            json=payload,
            headers=AUTH_HEADERS,
            name="04_ingestion_throughput",
            catch_response=True,
        ) as response:
            if response.status_code in (200, 201, 202, 429):
                response.success()
            else:
                response.failure(f"Unexpected status {response.status_code}: {response.text}")
