from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

from app.detection.config import DEFAULT_DETECTION_CONFIG, DetectionConfig
from app.detection.models import Candidate
from app.detection.recognizers._base import has_context_keyword

BackendType = Literal["spacy", "transformers"]

_PERSON_LABEL_STOPWORDS: frozenset[str] = frozenset(
    {
        "AADHAAR",
        "AADHAR",
        "ACCOUNT",
        "ACCT",
        "ADDRESS",
        "CALLBACK",
        "CARD",
        "DOB",
        "E-MAIL",
        "EMAIL",
        "GSTIN",
        "ID",
        "IFSC",
        "MOBILE",
        "NAME",
        "ORDER",
        "PAN",
        "PASSPORT",
        "PHONE",
        "PIN",
        "PINCODE",
        "REF",
        "REFERENCE",
        "UPI",
        "VEHICLE",
        "VID",
        "VOTER",
    }
)

_LABEL_MAP: dict[str, str] = {
    "PER": "PERSON",
    "PERSON": "PERSON",
    "LOC": "LOCATION",
    "GPE": "LOCATION",
    "LOCATION": "LOCATION",
    "ORG": "ORG",
}


@dataclass(frozen=True)
class RawNerSpan:
    """Normalized intermediate span returned by a NER backend."""

    label: str
    start: int
    end: int
    score: float


@lru_cache(maxsize=8)
def _load_spacy_model(model_name: str) -> Any:
    try:
        import spacy
    except ImportError as exc:
        raise ImportError(
            "spaCy is not installed. Install optional NER dependencies with: "
            "pip install -e '.[ner]'"
        ) from exc
    return spacy.load(model_name)


@lru_cache(maxsize=8)
def _load_hf_pipeline(model_name: str) -> Any:
    try:
        from transformers import pipeline
    except ImportError as exc:
        raise ImportError(
            "transformers is not installed. Install optional NER dependencies with: "
            "pip install -e '.[ner]'"
        ) from exc
    return pipeline("ner", model=model_name, aggregation_strategy="simple")  # type: ignore[call-overload]


def _predict_spacy(model_name: str, text: str) -> list[RawNerSpan]:
    nlp = _load_spacy_model(model_name)
    doc = nlp(text)
    return [
        RawNerSpan(
            label=str(ent.label_),
            start=int(ent.start_char),
            end=int(ent.end_char),
            score=0.78,
        )
        for ent in doc.ents
    ]


def _predict_transformers(model_name: str, text: str) -> list[RawNerSpan]:
    ner_pipe = _load_hf_pipeline(model_name)
    outputs: Sequence[dict[str, Any]] = ner_pipe(text)
    spans: list[RawNerSpan] = []
    for item in outputs:
        label = str(item.get("entity_group") or item.get("entity") or "")
        start = int(item["start"])
        end = int(item["end"])
        score = float(item.get("score", 0.78))
        spans.append(RawNerSpan(label=label, start=start, end=end, score=score))
    return spans


_INDIAN_FIRST_NAMES = (
    "Aarav|Aditya|Ananya|Arjun|Divya|Karthik|Kavya|Meera|Neha|Pooja|"
    "Priya|Rahul|Ramesh|Rohan|Siddharth|Sneha|Suresh|Vikram"
)
_INDIAN_NAME_RE = re.compile(rf"\b(?:{_INDIAN_FIRST_NAMES})\s+[A-Z][a-z]{{1,24}}\b")


_NER_CUE_RE = re.compile(
    r"(?:[A-Z][a-z]+\s+[A-Z][a-z]+|\b(?:Mr\.|Mrs\.|Ms\.|Dr\.|Shri|Smt\.|S/o|D/o|W/o)\b|"
    r"name:|city|address|location|company|org\b|नाम:)",
    re.IGNORECASE,
)


def has_ner_cues(text: str) -> bool:
    """Return True if text contains titlecase/prefix/keyword cues worth running NER on."""
    return _NER_CUE_RE.search(text) is not None


class NerRecognizer:
    """NER-based recognizer mapping backend labels to PERSON, LOCATION, and low-priority ORG."""

    entity_type = "NER"

    def __init__(
        self,
        backend: BackendType = "spacy",
        model_name: str = "en_core_web_sm",
        *,
        include_org: bool = True,
        org_confidence: float = 0.55,
        config: DetectionConfig = DEFAULT_DETECTION_CONFIG,
        predictor: Callable[[str], Sequence[RawNerSpan]] | None = None,
    ) -> None:
        self.backend = backend
        self.model_name = model_name
        self.include_org = include_org
        self.org_confidence = org_confidence
        self._config = config
        self._predictor = predictor

    def _run_backend(self, text: str) -> Sequence[RawNerSpan]:
        if self._predictor is not None:
            return self._predictor(text)
        if self.backend == "spacy":
            return _predict_spacy(self.model_name, text)
        return _predict_transformers(self.model_name, text)

    def find(self, text: str) -> list[Candidate]:
        """Return NER candidates in original-text coordinates with source='ner'."""
        if not text:
            return []
        if self._predictor is None and not has_ner_cues(text):
            return []
        return self._postprocess_spans(text, self._run_backend(text))

    def find_batch(self, texts: Sequence[str]) -> list[list[Candidate]]:
        """Run batched NER (using spaCy nlp.pipe when available) with cue gating."""
        if not texts:
            return []
        if self._predictor is None and self.backend == "spacy":
            results: list[list[Candidate]] = [[] for _ in texts]
            cue_indices = [i for i, t in enumerate(texts) if t and has_ner_cues(t)]
            if not cue_indices:
                return results
            nlp = _load_spacy_model(self.model_name)
            docs = nlp.pipe([texts[i] for i in cue_indices])
            for idx, doc in zip(cue_indices, docs, strict=True):
                raw = [
                    RawNerSpan(
                        label=str(ent.label_),
                        start=int(ent.start_char),
                        end=int(ent.end_char),
                        score=0.78,
                    )
                    for ent in doc.ents
                ]
                results[idx] = self._postprocess_spans(texts[idx], raw)
            return results
        return [self.find(t) for t in texts]

    def _postprocess_spans(self, text: str, raw_spans: Sequence[RawNerSpan]) -> list[Candidate]:
        candidates: list[Candidate] = []
        for span in raw_spans:
            mapped = _LABEL_MAP.get(span.label.upper())
            if mapped is None:
                continue
            if mapped == "ORG" and not self.include_org:
                continue
            if span.start < 0 or span.end <= span.start or span.end > len(text):
                continue
            surface = text[span.start : span.end].strip().upper()
            if mapped == "PERSON":
                if surface in _PERSON_LABEL_STOPWORDS:
                    continue
                if any(ch.isdigit() for ch in surface) or not any(ch.isalpha() for ch in surface):
                    continue

            if mapped == "ORG":
                confidence = min(span.score, self.org_confidence)
            else:
                confidence = max(0.0, min(self._config.max_confidence, span.score))
                if mapped == "PERSON" and "PERSON" in self._config.rules:
                    person_rule = self._config.rule_for("PERSON")
                    if has_context_keyword(
                        text,
                        span.start,
                        span.end,
                        person_rule.context_keywords,
                        window=self._config.context_window_chars,
                    ):
                        confidence = min(
                            self._config.max_confidence,
                            confidence + person_rule.context_boost,
                        )
            candidates.append(
                Candidate(
                    entity_type=mapped,
                    start=span.start,
                    end=span.end,
                    confidence=round(confidence, 4),
                    source="ner",
                )
            )

        existing_spans = {(c.start, c.end) for c in candidates if c.entity_type == "PERSON"}
        for match in _INDIAN_NAME_RE.finditer(text):
            s, e = match.span()
            if (s, e) not in existing_spans:
                candidates.append(
                    Candidate(
                        entity_type="PERSON",
                        start=s,
                        end=e,
                        confidence=0.78,
                        source="ner",
                    )
                )
        return candidates
