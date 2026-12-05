import io
import uuid
from locust import HttpUser, task, between, tag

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
    tenant_id = "tenant_alpha"

    @tag("short_sanitize")
    @task(4)
    def test_short_text_sanitize(self):
        self.client.post(
            "/v1/sanitize",
            json={"text": SHORT_TEXT, "tenant_id": self.tenant_id},
            headers={"X-Tenant-ID": self.tenant_id},
            name="01_short_text_sanitize",
        )

    @tag("page_sanitize")
    @task(3)
    def test_one_page_sanitize(self):
        self.client.post(
            "/v1/sanitize",
            json={"text": ONE_PAGE_TEXT, "tenant_id": self.tenant_id},
            headers={"X-Tenant-ID": self.tenant_id},
            name="02_one_page_sanitize",
        )

    @tag("proxy_mock")
    @task(2)
    def test_proxy_with_mock_provider(self):
        self.client.post(
            "/v1/query",
            json={
                "question": "What is the annual remote-work stipend for employees?",
                "tenant_id": self.tenant_id,
                "authorized_detokenize": False,
            },
            headers={"X-Tenant-ID": self.tenant_id},
            name="03_proxy_mock_provider",
        )

    @tag("ingestion")
    @task(1)
    def test_ingestion_throughput(self):
        # Unique content per request avoids HMAC idempotency deduplication during throughput test
        unique_id = uuid.uuid4().hex
        content = (
            f"Synthetic Policy Document {unique_id}\n"
            "Annual stipend is $1,450. Payroll Admin: Aarav Sharma (aarav.sharma@alpha-corp.example)."
        ).encode("utf-8")

        files = {
            "file": (f"load_test_{unique_id}.txt", io.BytesIO(content), "text/plain")
        }
        data = {"tenant_id": self.tenant_id}

        # Accept 200/202 (queued) or 429 (expected backpressure when ARQ queue is full)
        with self.client.post(
            "/v1/documents",
            files=files,
            data=data,
            headers={"X-Tenant-ID": self.tenant_id},
            name="04_ingestion_throughput",
            catch_response=True,
        ) as response:
            if response.status_code in (200, 201, 202, 429):
                response.success()
            else:
                response.failure(f"Unexpected status {response.status_code}: {response.text}")
                