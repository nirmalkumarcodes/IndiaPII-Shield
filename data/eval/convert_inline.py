from __future__ import annotations

import argparse
import json
import re
from collections.abc import Sequence
from pathlib import Path

_INLINE_TAG_RE = re.compile(r"\[([^\[\]]+)\]\(([A-Z][A-Z0-9_]*)\)")


def parse_inline_line(
    line: str,
    *,
    doc_id: str,
    lang: str = "en",
    doc_type: str = "support_chat",
) -> dict[str, object]:
    """Strip ``[text](LABEL)`` markup while recording exact character offsets."""
    parts: list[str] = []
    spans: list[dict[str, object]] = []
    cursor = 0
    out_len = 0

    for match in _INLINE_TAG_RE.finditer(line):
        before = line[cursor : match.start()]
        if before:
            parts.append(before)
            out_len += len(before)

        entity_text = match.group(1)
        entity_type = match.group(2)
        start = out_len
        parts.append(entity_text)
        out_len += len(entity_text)

        spans.append(
            {
                "start": start,
                "end": out_len,
                "type": entity_type,
            }
        )
        cursor = match.end()

    trailing = line[cursor:]
    if trailing:
        parts.append(trailing)

    return {
        "id": doc_id,
        "text": "".join(parts),
        "lang": lang,
        "doc_type": doc_type,
        "spans": spans,
    }


def convert_file(
    input_path: Path,
    output_path: Path,
    *,
    lang: str = "en",
    doc_type: str = "support_chat",
    id_prefix: str = "hand",
) -> int:
    """Convert an inline-annotated text file into JSONL records."""
    records: list[dict[str, object]] = []
    with input_path.open("r", encoding="utf-8") as infile:
        idx = 0
        for raw_line in infile:
            line = raw_line.rstrip("\r\n")
            if not line.strip():
                continue
            idx += 1
            records.append(
                parse_inline_line(
                    line,
                    doc_id=f"{id_prefix}_{idx:03d}",
                    lang=lang,
                    doc_type=doc_type,
                )
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as outfile:
        for rec in records:
            outfile.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return len(records)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert inline [text](LABEL) annotations to JSONL."
    )
    parser.add_argument("--input", type=Path, required=True, help="Input annotated text file.")
    parser.add_argument("--output", type=Path, required=True, help="Output JSONL file.")
    parser.add_argument("--lang", default="en", help="Language tag (default: en).")
    parser.add_argument(
        "--doc-type",
        default="support_chat",
        help="Document type tag (default: support_chat).",
    )
    parser.add_argument("--id-prefix", default="hand", help="Record ID prefix (default: hand).")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    count = convert_file(
        args.input,
        args.output,
        lang=args.lang,
        doc_type=args.doc_type,
        id_prefix=args.id_prefix,
    )
    print(f"Converted {count} records -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
