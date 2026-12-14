"""Typed, bounded Adzuna Jobs API client."""

from __future__ import annotations

from datetime import UTC, datetime
from time import sleep
from typing import Any, Callable

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.schemas import JobPostingNormalized, SalaryPeriod


class AdzunaError(RuntimeError):
    """Base error for safe, machine-classifiable provider failures."""


class AdzunaAuthenticationError(AdzunaError):
    pass


class AdzunaRateLimitError(AdzunaError):
    pass


class AdzunaServiceError(AdzunaError):
    pass


class AdzunaSearchInput(BaseModel):
    """Inputs intentionally capped to prevent a model from runaway retrieval."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    country: str = Field(pattern=r"^[a-z]{2}$")
    query: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    page: int = Field(default=1, ge=1, le=3)
    results_per_page: int = Field(default=20, ge=1, le=50)
    date_range_days: int | None = Field(default=None, gt=0)


class AdzunaSearchResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw_postings: tuple[dict[str, Any], ...]
    postings: tuple[JobPostingNormalized, ...]
    total_results: int | None
    page: int
    source: str = "adzuna"


class AdzunaClient:
    base_url = "https://api.adzuna.com/v1/api"

    def __init__(
        self,
        *,
        app_id: str,
        app_key: str,
        client: httpx.Client | None = None,
        max_attempts: int = 3,
        timeout_seconds: float = 10.0,
        sleeper: Callable[[float], None] = sleep,
    ) -> None:
        self._app_id = app_id
        self._app_key = app_key
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._max_attempts = max_attempts
        self._sleeper = sleeper

    def search(self, request: AdzunaSearchInput) -> AdzunaSearchResult:
        params: dict[str, str | int] = {
            "app_id": self._app_id,
            "app_key": self._app_key,
            "what": request.query,
            "results_per_page": request.results_per_page,
            "content-type": "application/json",
        }
        if request.location:
            params["where"] = request.location
        if request.date_range_days is not None:
            params["max_days_old"] = request.date_range_days

        url = f"{self.base_url}/jobs/{request.country}/search/{request.page}"
        response = self._get_with_retry(url, params)
        try:
            payload = response.json()
        except ValueError as error:
            raise AdzunaServiceError("Adzuna returned a non-JSON response") from error
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise AdzunaServiceError("Adzuna response did not include a results list")
        raw_postings = tuple(job for job in payload["results"] if isinstance(job, dict))
        return AdzunaSearchResult(
            raw_postings=raw_postings,
            postings=tuple(self._map_job(job) for job in raw_postings),
            total_results=payload.get("count") if isinstance(payload.get("count"), int) else None,
            page=request.page,
        )

    def _get_with_retry(self, url: str, params: dict[str, str | int]) -> httpx.Response:
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = self._client.get(url, params=params, headers={"Accept": "application/json"})
            except httpx.RequestError as error:
                if attempt == self._max_attempts:
                    raise AdzunaServiceError("Adzuna network request failed") from error
                self._sleeper(0.25 * attempt)
                continue
            if response.status_code in {401, 403}:
                raise AdzunaAuthenticationError("Adzuna rejected the configured credentials")
            if response.status_code == 429:
                if attempt == self._max_attempts:
                    raise AdzunaRateLimitError("Adzuna rate limit exhausted after bounded retries")
                self._sleeper(0.5 * attempt)
                continue
            if response.status_code >= 500:
                if attempt == self._max_attempts:
                    raise AdzunaServiceError(f"Adzuna service error ({response.status_code})")
                self._sleeper(0.25 * attempt)
                continue
            if response.status_code >= 400:
                raise AdzunaServiceError(f"Adzuna request failed ({response.status_code})")
            return response
        raise AdzunaServiceError("Adzuna request failed without a response")

    @staticmethod
    def _map_job(job: dict[str, Any]) -> JobPostingNormalized:
        location = job.get("location") if isinstance(job.get("location"), dict) else {}
        company = job.get("company") if isinstance(job.get("company"), dict) else {}
        category = job.get("category") if isinstance(job.get("category"), dict) else {}
        created = job.get("created")
        posted_at = datetime.fromisoformat(created.replace("Z", "+00:00")) if isinstance(created, str) else None
        salary_is_predicted = job.get("salary_is_predicted")
        return JobPostingNormalized(
            source="adzuna",
            source_job_id=str(job["id"]) if job.get("id") is not None else None,
            title=str(job.get("title") or "Untitled posting"),
            employer=company.get("display_name"),
            location_text=str(location.get("display_name") or "Unspecified location"),
            description_text=job.get("description"),
            canonical_url=job.get("redirect_url"),
            posted_at=posted_at,
            salary_min=job.get("salary_min"),
            salary_max=job.get("salary_max"),
            salary_currency=None,
            salary_period=SalaryPeriod.UNKNOWN,
            salary_is_predicted=bool(salary_is_predicted) if salary_is_predicted is not None else None,
            employment_type=job.get("contract_time"),
            category=category.get("label"),
            raw_metadata={"contract_type": job.get("contract_type")},
            retrieved_at=datetime.now(UTC),
        )
