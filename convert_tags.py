import json
import os
import re

INPUT_FILE = "tagged_drafts.txt"
OUTPUT_FILE = "data/eval/handlabeled_v1.jsonl"

PATTERN = re.compile(r"\[([^\[\]]+)\]\((PERSON|LOCATION)\)")


def parse_tagged_line(line: str, index: int) -> dict:
    clean_chars = []
    entities = []
    cursor = 0

    for match in PATTERN.finditer(line):
        before = line[cursor : match.start()]
        clean_chars.append(before)

        entity_text = match.group(1)
        label = match.group(2)

        start = len("".join(clean_chars))
        clean_chars.append(entity_text)
        end = len("".join(clean_chars))

        entities.append(
            {
                "entity_type": label,
                "start": start,
                "end": end,
                "text": entity_text,
            }
        )
        cursor = match.end()

    clean_chars.append(line[cursor:])
    clean_text = "".join(clean_chars)

    return {
        "id": f"doc_{index:03d}",
        "text": clean_text,
        "entities": entities,
    }


def main() -> None:
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    records = []
    with open(INPUT_FILE, "r", encoding="utf-8") as infile:
        for idx, raw_line in enumerate(infile, start=1):
            line = raw_line.rstrip("\r\n")
            if not line.strip():
                continue
            records.append(parse_tagged_line(line, idx))

    with open(OUTPUT_FILE, "w", encoding="utf-8") as outfile:
        for rec in records:
            outfile.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Wrote {len(records)} records to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()