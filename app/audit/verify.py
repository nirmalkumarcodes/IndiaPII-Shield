from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import create_engine

from app.audit.chain import read_checkpoint, verify_chain
from app.audit.store import AuditStore, PostgresAuditStore


def verify_store(
    store: AuditStore,
    hmac_key: bytes,
    *,
    checkpoint_path: Path | None = None,
) -> int:
    """Verify an AuditStore's hash chain (and optional checkpoint); return exit code."""
    checkpoint = read_checkpoint(checkpoint_path) if checkpoint_path is not None else None
    events = store.fetch_all()
    result = verify_chain(events, hmac_key, checkpoint=checkpoint)
    if result.valid:
        print(f"AUDIT CHAIN OK: {result.total_events} events verified")
        return 0
    print(
        f"AUDIT CHAIN INVALID: total={result.total_events} "
        f"first_invalid_seq={result.first_invalid_seq} error={result.error}"
    )
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the IndiaPII Shield audit hash chain.")
    parser.add_argument(
        "--database-url",
        default=os.environ.get("DATABASE_URL", ""),
        help="PostgreSQL connection URL (defaults to DATABASE_URL env var).",
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=None,
        help="Optional checkpoint file path to guard against tail truncation.",
    )
    args = parser.parse_args(argv)

    hmac_key = os.environ.get("AUDIT_HMAC_KEY", "")
    if not args.database_url:
        print("AUDIT VERIFY ERROR: DATABASE_URL is not set")
        return 1
    if not hmac_key:
        print("AUDIT VERIFY ERROR: AUDIT_HMAC_KEY is not set")
        return 1

    engine = create_engine(args.database_url)
    encoded_key = hmac_key.encode("utf-8")
    store = PostgresAuditStore(engine, encoded_key)
    return verify_store(store, encoded_key, checkpoint_path=args.checkpoint)


if __name__ == "__main__":
    raise SystemExit(main())
