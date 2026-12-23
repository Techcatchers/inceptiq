"""The smoke eval's agent and metric (PRD 15 §7): they prove the harness wiring, nothing more."""

from core.agents.runtime.evaluation import fixed_reply_agent, metric

root_agent = fixed_reply_agent("smoke", "Smoke reply.")


def _replied(reply: str) -> float:
    return 1.0 if reply.strip() else 0.0


smoke_replied = metric(_replied)
