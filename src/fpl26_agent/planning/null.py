from __future__ import annotations

from fpl26_agent.planning.base import PlannerDecision, PlanningRequest


class NullPlanner:
    def choose(self, request: PlanningRequest) -> PlannerDecision:
        return PlannerDecision.stop("planner_no_action")
