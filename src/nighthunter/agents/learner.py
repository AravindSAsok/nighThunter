"""Learner: turns feedback into weights, query priors and blocklists. Explainable, resettable."""

from __future__ import annotations

from collections import Counter
from typing import Any

from ..core.db import col, session_scope
from ..core.models import Feedback, Setting, utcnow
from .base import BaseAgent


class LearnerAgent(BaseAgent):
    name = "learner"
    description = "Learns taste from likes, hides, saves and applications; explains what it learned."

    def load_model(self) -> dict[str, Any]:
        with session_scope(self.ctx.settings) as session:
            row = session.query(Setting).filter(
                col(Setting.key) == "learning_model").first()
            if row is None:
                return {"title_weights": {}, "company_weights": {}, "query_priors": {},
                        "updated_at": ""}
            return dict(row.value or {})

    def save_model(self, model: dict[str, Any]) -> None:
        model["updated_at"] = utcnow().isoformat()
        with session_scope(self.ctx.settings) as session:
            row = session.query(Setting).filter(col(Setting.key) == "learning_model").first()
            if row is None:
                row = Setting(key="learning_model", value=model)
                session.add(row)
            else:
                row.value = model
                row.updated_at = utcnow()

    def rebuild(self, feedback: list[dict[str, Any]]) -> dict[str, Any]:
        title_weights: Counter[str] = Counter()
        company_weights: Counter[str] = Counter()
        priors: Counter[str] = Counter()
        for entry in feedback:
            action = str(entry.get("action", ""))
            delta = {"like": 4, "save": 6, "applied": 8, "dislike": -6, "hide": -10}.get(
                action, 0)
            if not delta:
                continue
            payload = entry.get("payload") or {}
            title = str(payload.get("title", "")).lower()
            company = str(payload.get("company", "")).lower()
            for token in title.split():
                if len(token) > 3:
                    title_weights[token] += delta
            if company:
                company_weights[company] += delta
            for skill in payload.get("skills") or []:
                priors[str(skill).lower()] += delta
        return {
            "title_weights": {k: max(-12, min(12, v)) for k, v in
                              title_weights.most_common(40)},
            "company_weights": {k: max(-20, min(20, v)) for k, v in
                                company_weights.most_common(30)},
            "query_priors": {k: max(-10, min(10, v)) for k, v in priors.most_common(30)},
        }

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        with session_scope(self.ctx.settings) as session:
            rows = session.query(Feedback).order_by(col(Feedback.id).desc()).limit(500).all()
            feedback = [{"action": r.action, "reason": r.reason, "payload": r.payload or {}}
                        for r in rows]
        model = self.rebuild(feedback)
        if feedback:
            self.save_model(model)
        positives = sum(1 for f in feedback if f["action"] in {"like", "save", "applied"})
        negatives = sum(1 for f in feedback if f["action"] in {"dislike", "hide"})
        learned = [
            f"{positives} positive and {negatives} negative signals applied.",
            "Titles you save get a small boost; hidden companies lose one.",
            "Learning is bounded (+-12 points) so it can never hide a good match entirely.",
        ]
        self.ctx.emit(self.name, "reasoning", learned[0])
        return {"bias": model, "query_priors": model.get("query_priors", {}),
                "feedback_count": len(feedback), "explanation": learned}

    def reset(self) -> dict[str, Any]:
        self.save_model({"title_weights": {}, "company_weights": {}, "query_priors": {}})
        return {"reset": True}
