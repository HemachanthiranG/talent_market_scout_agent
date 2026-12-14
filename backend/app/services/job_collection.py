"""Search sufficiency and controlled broadening policy."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas import SearchPlan


class BroadeningDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    plan: SearchPlan
    reason: str
    changed_parameters: dict[str, Any]


def has_sufficient_postings(*, relevant_count: int, target_postings: int) -> bool:
    return relevant_count >= target_postings


def broaden_search_plan(plan: SearchPlan, retry_count: int) -> BroadeningDecision:
    """Broaden only through recorded, plan-approved inputs; never invent a new geography."""

    if retry_count == 0:
        return BroadeningDecision(
            plan=plan,
            reason="Retrying with the search plan's additional approved title variants.",
            changed_parameters={"title_variants": list(plan.title_variants)},
        )
    if retry_count == 1:
        removable = {key: value for key, value in plan.filters.items() if key in {"work_mode", "employment_type"}}
        remaining_filters = {key: value for key, value in plan.filters.items() if key not in removable}
        return BroadeningDecision(
            plan=plan.model_copy(update={"filters": remaining_filters}),
            reason="Relaxing restrictive work-mode and employment-type filters; geography remains unchanged.",
            changed_parameters={"removed_filters": removable},
        )
    raise ValueError("Only two broadening retries are permitted")
