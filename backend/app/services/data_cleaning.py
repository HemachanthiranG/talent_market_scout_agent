"""Transparent deduplication and relevance decisions for retrieved postings."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Iterable

from pydantic import BaseModel, ConfigDict

from app.schemas import JobPostingNormalized, NormalizedHiringRequest

STOP_WORDS = {"a", "an", "and", "for", "in", "of", "the", "to"}
LOCATION_GENERIC_TOKENS = {"india", "uk", "united", "states", "usa"}
LOCATION_TOKEN_ALIASES = {"bengaluru": "bangalore", "gurgaon": "gurugram", "bombay": "mumbai", "tx": "texas"}


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", value.casefold()) if token not in STOP_WORDS}


def _location_tokens(value: str) -> set[str]:
    return {LOCATION_TOKEN_ALIASES.get(token, token) for token in _tokens(value)} - LOCATION_GENERIC_TOKENS


def _fallback_fingerprint(posting: JobPostingNormalized) -> str:
    url = str(posting.canonical_url or "")
    return "|".join(
        [
            "fallback",
            " ".join(sorted(_tokens(posting.title))),
            " ".join(sorted(_tokens(posting.employer or ""))),
            " ".join(sorted(_tokens(posting.location_text))),
            url.casefold(),
        ]
    )


def deduplication_key(posting: JobPostingNormalized) -> str:
    if posting.source_job_id:
        return f"provider:{posting.source.casefold()}:{posting.source_job_id}"
    return _fallback_fingerprint(posting)


class DeduplicationOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    unique_postings: tuple[JobPostingNormalized, ...]
    duplicate_count: int
    provenance: dict[str, tuple[str, ...]]


def deduplicate_postings(postings: Iterable[JobPostingNormalized]) -> DeduplicationOutcome:
    unique: dict[str, JobPostingNormalized] = {}
    provenance: dict[str, list[str]] = defaultdict(list)
    duplicate_count = 0
    for posting in postings:
        key = deduplication_key(posting)
        provenance[key].append(posting.source_job_id or key)
        if key in unique:
            duplicate_count += 1
            continue
        unique[key] = posting
    return DeduplicationOutcome(
        unique_postings=tuple(unique.values()),
        duplicate_count=duplicate_count,
        provenance={key: tuple(ids) for key, ids in provenance.items()},
    )


class RelevanceOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    relevant_postings: tuple[JobPostingNormalized, ...]
    excluded_postings: tuple[JobPostingNormalized, ...]


def filter_relevant_postings(
    postings: Iterable[JobPostingNormalized],
    request: NormalizedHiringRequest,
    *,
    now: datetime | None = None,
) -> RelevanceOutcome:
    """Apply deterministic title, location, and known-date constraints with reasons."""

    now = now or datetime.now(UTC)
    role_tokens = _tokens(request.role)
    location_tokens = _location_tokens(request.location)
    primary_location_tokens = _location_tokens(request.location.split(",")[0]) if "," in request.location else location_tokens
    cutoff = now - timedelta(days=request.date_range_days)
    relevant: list[JobPostingNormalized] = []
    excluded: list[JobPostingNormalized] = []
    for posting in postings:
        posting_text = _tokens(f"{posting.title} {posting.description_text or ''}")
        posting_location = _location_tokens(posting.location_text)
        location_matched = (
            not location_tokens
            or location_tokens.issubset(posting_location)
            or (bool(primary_location_tokens) and primary_location_tokens.issubset(posting_location))
        )
        reason: str | None = None
        if role_tokens and not role_tokens.issubset(posting_text):
            reason = "role_not_matched"
        elif not location_matched:
            reason = "location_not_matched"
        elif posting.posted_at and posting.posted_at.astimezone(UTC) < cutoff:
            reason = "outside_date_range"
        if reason:
            excluded.append(posting.model_copy(update={"exclusion_reason": reason}))
        else:
            relevant.append(posting.model_copy(update={"exclusion_reason": None}))
    return RelevanceOutcome(relevant_postings=tuple(relevant), excluded_postings=tuple(excluded))
