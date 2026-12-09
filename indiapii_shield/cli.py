"""CLI entry point for IndiaPII Shield (`indiapii`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.policy.loader import load_default_policy
from indiapii_shield.sdk import sanitize


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="indiapii", description="IndiaPII Shield CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_san = sub.add_parser("sanitize", help="Sanitize Indian PII from text or a file")
    p_san.add_argument("text", nargs="?", help="Input text to sanitize")
    p_san.add_argument("--file", type=Path, help="Path to UTF-8 text file to sanitize")
    p_san.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")
    p_san.add_argument("--no-ner", action="store_true", help="Disable spaCy NER")

    sub.add_parser("verify-policy", help="Validate default policy YAML")

    args = parser.parse_args(argv)

    if args.command == "verify-policy":
        cfg = load_default_policy()
        print(f"Policy v{cfg.version} valid ({len(cfg.entities)} entity rules).")
        return 0

    if args.command == "sanitize":
        if args.file is not None:
            raw = args.file.read_text(encoding="utf-8")
        elif args.text is not None:
            raw = args.text
        else:
            raw = sys.stdin.read()

        res = sanitize(raw, use_ner=not args.no_ner)
        if args.as_json:
            print(
                json.dumps(
                    {
                        "text": res.text,
                        "entity_counts": res.entity_counts,
                        "action_counts": res.action_counts,
                        "tokens_created": res.tokens_created,
                    },
                    indent=2,
                )
            )
        else:
            print(res.text)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
