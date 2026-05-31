from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class RoleTier:
    role: str
    tier: str  # "frontier" (planner) or "economical" (high-frequency execution)
    # Reference cloud price per 1k tokens for the PROJECTED cost story. The actual
    # run uses local Ollama models ($0); we apply these published-style prices to
    # the REAL measured token counts to project what plan-and-execute routing would
    # save vs. sending everything to a frontier model.
    cloud_ref_price_per_1k: float


class ModelRouter:
    """Plan-and-execute routing with cost accounting from real token usage.

    The supervisor (planner) maps to a frontier tier; high-frequency roles map to
    an economical tier. `record()` takes the real model + measured tokens from an
    LLM call so cost/savings are computed from actual usage, not invented numbers.
    """

    def __init__(self) -> None:
        self.tiers = {
            "supervisor": RoleTier("supervisor", "frontier", float(os.getenv("FRONTIER_PRICE_PER_1K", "0.015"))),
            "executor": RoleTier("executor", "economical", float(os.getenv("ECON_PRICE_PER_1K", "0.0006"))),
            "validator": RoleTier("validator", "economical", float(os.getenv("ECON_PRICE_PER_1K", "0.0006"))),
            "guardian": RoleTier("guardian", "economical", float(os.getenv("ECON_PRICE_PER_1K", "0.0006"))),
        }
        self.frontier_price = self.tiers["supervisor"].cloud_ref_price_per_1k

    def tier(self, role: str) -> str:
        return self.tiers.get(role, self.tiers["executor"]).tier

    def record(self, role: str, model: str, tokens: int) -> dict:
        """Record one real LLM call: actual model + measured tokens + projected cost."""
        tier = self.tiers.get(role, self.tiers["executor"])
        projected_cost = tokens / 1000 * tier.cloud_ref_price_per_1k
        return {
            "role": role,
            "model": model,
            "tier": tier.tier,
            "tokens": tokens,
            "projected_cloud_cost_usd": round(projected_cost, 8),
        }

    def routed_cost(self, calls: list[dict]) -> float:
        return sum(float(call.get("projected_cloud_cost_usd", 0.0)) for call in calls)

    def frontier_only_cost(self, calls: list[dict]) -> float:
        """What every call would have cost if routed to the frontier tier."""
        return sum(int(call.get("tokens", 0)) / 1000 * self.frontier_price for call in calls)

    def cost_reduction_pct(self, calls: list[dict]) -> float:
        baseline = self.frontier_only_cost(calls)
        if baseline == 0:
            return 0.0
        return round((baseline - self.routed_cost(calls)) / baseline * 100, 2)
