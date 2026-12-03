from __future__ import annotations

import random
import re
from collections.abc import Sequence
from dataclasses import dataclass

from faker import Faker

from data.generators.entities import generate_entity, generate_hard_negative
from data.generators.variations import inject_variation

_PLACEHOLDER_RE = re.compile(r"\{([a-z]+):([A-Za-z0-9_]+)\}")


@dataclass(frozen=True)
class EntitySpan:
    """Ground-truth PII span recorded during template assembly."""

    entity_type: str
    start: int
    end: int
    text: str
    canonical: str
    variations: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "entity_type": self.entity_type,
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "canonical": self.canonical,
            "variations": list(self.variations),
        }


@dataclass(frozen=True)
class HardNegativeSpan:
    """Non-PII lookalike span tracked to verify zero false-positive leakage."""

    kind: str
    start: int
    end: int
    text: str

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "start": self.start,
            "end": self.end,
            "text": self.text,
        }


@dataclass(frozen=True)
class GeneratedDocument:
    """Synthetic document with exact character-level ground-truth annotations."""

    doc_id: str
    split: str
    domain: str
    language: str
    text: str
    entities: tuple[EntitySpan, ...]
    hard_negatives: tuple[HardNegativeSpan, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.doc_id,
            "split": self.split,
            "domain": self.domain,
            "language": self.language,
            "text": self.text,
            "entities": [span.to_dict() for span in self.entities],
            "hard_negatives": [hn.to_dict() for hn in self.hard_negatives],
        }


class DocumentBuilder:
    """Incrementally builds a synthetic document while recording exact insertion spans."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._length: int = 0
        self._entities: list[EntitySpan] = []
        self._hard_negatives: list[HardNegativeSpan] = []

    def add_text(self, chunk: str) -> None:
        if not chunk:
            return
        self._parts.append(chunk)
        self._length += len(chunk)

    def add_entity(
        self,
        entity_type: str,
        surface_text: str,
        canonical: str,
        variations: Sequence[str] = (),
    ) -> None:
        start = self._length
        self._parts.append(surface_text)
        self._length += len(surface_text)
        self._entities.append(
            EntitySpan(
                entity_type=entity_type,
                start=start,
                end=self._length,
                text=surface_text,
                canonical=canonical,
                variations=tuple(variations),
            )
        )

    def add_hard_negative(self, kind: str, text: str) -> None:
        start = self._length
        self._parts.append(text)
        self._length += len(text)
        self._hard_negatives.append(
            HardNegativeSpan(
                kind=kind,
                start=start,
                end=self._length,
                text=text,
            )
        )

    def build(
        self,
        *,
        doc_id: str,
        split: str,
        domain: str,
        language: str,
    ) -> GeneratedDocument:
        full_text = "".join(self._parts)
        for span in self._entities:
            if full_text[span.start : span.end] != span.text:
                raise AssertionError("Entity span mismatch during document build")
        for hn in self._hard_negatives:
            if full_text[hn.start : hn.end] != hn.text:
                raise AssertionError("Hard negative span mismatch during document build")
        return GeneratedDocument(
            doc_id=doc_id,
            split=split,
            domain=domain,
            language=language,
            text=full_text,
            entities=tuple(self._entities),
            hard_negatives=tuple(self._hard_negatives),
        )


def _generate_filler(kind: str, rng: random.Random, faker: Faker) -> str:
    if kind == "city":
        return str(faker.city())
    if kind == "company":
        return f"{faker.word().title()} Demo Services"
    if kind == "amount":
        return f"INR {rng.randint(250, 85000)}.{rng.randint(0, 99):02d}"
    raise ValueError(f"Unsupported filler kind: {kind}")


def render_template(
    template: str,
    *,
    doc_id: str,
    split: str,
    domain: str,
    language: str,
    rng: random.Random,
    faker: Faker,
    allow_obfuscation: bool = True,
) -> GeneratedDocument:
    """Render a placeholder template into a document with exact ground-truth spans."""
    builder = DocumentBuilder()
    cursor = 0

    for match in _PLACEHOLDER_RE.finditer(template):
        builder.add_text(template[cursor : match.start()])
        kind, arg = match.group(1), match.group(2)

        if kind == "ent":
            canonical = generate_entity(arg, rng, faker)
            surface, variations = inject_variation(
                arg,
                canonical,
                rng,
                allow_obfuscation=allow_obfuscation,
            )
            builder.add_entity(arg, surface, canonical, variations)
        elif kind == "neg":
            hn_kind, hn_value = generate_hard_negative(rng, kind=arg)
            builder.add_hard_negative(hn_kind, hn_value)
        elif kind == "fill":
            builder.add_text(_generate_filler(arg, rng, faker))
        else:
            raise ValueError(f"Unsupported placeholder kind: {kind}")

        cursor = match.end()

    builder.add_text(template[cursor:])
    return builder.build(doc_id=doc_id, split=split, domain=domain, language=language)
