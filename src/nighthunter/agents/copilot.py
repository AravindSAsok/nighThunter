"""Copilot: chat with tool-calling over the whole system; confirms outward actions."""

from __future__ import annotations

import re
from typing import Any

from ..core.db import col, session_scope
from ..core.models import Job, JobScore
from ..core.security import sanitize_untrusted
from .base import BaseAgent

OUTWARD_RE = re.compile(r"\b(send|email|apply|submit|post|message|dm)\b", re.IGNORECASE)


class CopilotAgent(BaseAgent):
    name = "copilot"
    description = "Chats with tools over jobs, scores, tailoring and prep; confirms outward actions."
    requires_llm = True

    def tools(self) -> list[str]:
        return ["search_jobs", "get_top_matches", "explain_match", "tailor_resume",
                "research_company", "add_to_pipeline", "get_briefing"]

    def _search(self, message: str, limit: int = 8) -> list[dict[str, Any]]:
        stop = {"find", "show", "jobs", "job", "role", "roles", "with", "that", "above",
                "remote", "my", "for", "and", "the"}
        terms = [t for t in re.findall(r"[a-z]{3,}", message.lower()) if t not in stop]
        rows: list[dict[str, Any]] = []
        with session_scope(self.ctx.settings) as session:
            jobs = (session.query(Job).filter(col(Job.closed_at).is_(None))
                    .order_by(col(Job.id).desc()).limit(300).all())
            scores = {row.job_id: (row.score, row.bucket)
                      for row in session.query(JobScore).all()}
            for job in jobs:
                score, bucket = scores.get(job.id, (0, ""))
                rows.append({"id": job.id, "title": job.title, "company": job.company,
                             "location": job.location, "skills": list(job.skills or []),
                             "apply_url": job.apply_url, "score": score, "bucket": bucket})
        out = []
        for job in rows:
            haystack = (f"{job['title']} {job['company']} {job['location']} "
                        f"{' '.join(job['skills'])}").lower()
            if terms and not any(term in haystack for term in terms):
                continue
            out.append({k: job[k] for k in ("id", "title", "company", "location", "score",
                                            "bucket", "apply_url")})
        if not out:  # no keyword hit: answer with the best overall matches instead
            out = [{k: job[k] for k in ("id", "title", "company", "location", "score",
                                        "bucket", "apply_url")} for job in rows]
        out.sort(key=lambda item: -float(item["score"]))
        return out[:limit]

    def _explain(self, scores: dict[str, Any]) -> str:
        ordered = sorted(scores.values(), key=lambda s: -float(s.get("score", 0)))
        if len(ordered) < 2:
            return "I need at least two scored jobs to compare rankings."
        first, second = ordered[0], ordered[1]
        breakdown = first.get("breakdown") or {}
        strongest = max(breakdown, key=lambda k: breakdown[k]) if breakdown else "overall fit"
        return (
            f"#1 scores {first.get('score')}: {' '.join(first.get('why') or [])} "
            f"It edges out the next job ({second.get('score')}) mainly on {strongest}. "
            f"Watch the gaps on the leader: {'; '.join((first.get('gaps') or ['none'])[:2])}."
        )

    @staticmethod
    def _offline_answer(matches: list[dict[str, Any]]) -> str:
        if not matches:
            return ("I have no scored jobs yet. Run a hunt from Mission Control and ask me "
                    "again: I answer from your stored jobs, scores and briefing.")
        lines = [f"From your {len(matches)} closest stored matches:"]
        lines += [f"- {m['title']} at {m['company']} - {m['score']}/100 ({m['bucket']}) "
                  f"[{m['location'] or 'location unknown'}]" for m in matches]
        lines.append("Ask 'why is #1 above #2' for the score breakdown, or open a job to tailor.")
        return "\n".join(lines)

    async def respond(self, message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        context = context or {}
        lowered = message.lower()
        tool_calls: list[str] = []
        needs_confirmation = bool(OUTWARD_RE.search(message))
        answer = ""

        if re.search(r"why.*(#\d+|top|above|rank|order)", lowered) and context.get("scores"):
            tool_calls.append("explain_match")
            answer = self._explain(context["scores"])
        elif "tailor" in lowered:
            tool_calls.append("tailor_resume")
            answer = ("I can tailor your résumé to a specific job in Application Studio: it "
                      "reorders real experience, shows a diff, and runs the Truthfulness Guard "
                      "before export.")
        elif re.search(r"prep|interview", lowered):
            tool_calls += ["get_top_matches", "explain_match"]
            answer = ("Your prep pack lives in the job detail: likely technical, behavioural "
                      "and system-design questions, STAR stories from your real achievements, "
                      "and a free-resource study plan for the gaps.")
        elif re.search(r"brief|morning|today", lowered):
            tool_calls.append("get_briefing")
            briefing = context.get("briefing") or {}
            answer = str(briefing.get("headline")
                         or "No briefing yet. Run a hunt and Night Shift will build one.")
        elif re.search(r"find|search|show|look", lowered):
            tool_calls.append("search_jobs")
            matches = self._search(message)
            answer = ("Best current matches:\n" + "\n".join(
                f"- {m['title']} at {m['company']} ({m['score']}/100, {m['bucket']})"
                for m in matches[:5])) if matches else (
                "No stored jobs match that yet. Run a hunt, then ask me again.")
        else:
            tool_calls.append("search_jobs")
            matches = self._search(message, limit=3)
            prompt = (
                "Answer the user's question about their job hunt using only these facts. "
                "Be concise and concrete.\n"
                f"QUESTION: {message}\nJOBS: {sanitize_untrusted(str(matches), 1200)}"
            )
            if self.ctx.settings.mock_llm:
                answer = self._offline_answer(matches)
            else:
                llm = await self.ctx.router.text("smart", prompt, agent=self.name,
                                                 hunt_id=self.ctx.hunt_id,
                                                 budget=self.ctx.budget)
                answer = llm.text

        if needs_confirmation:
            answer += ("\n\nThat needs an outward action. NightHunter never sends or applies "
                       "for you: confirm in the UI and it opens the link for you to submit.")
        return {"answer": answer, "tool_calls": tool_calls,
                "needs_confirmation": needs_confirmation}

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        message = str(state.get("message")
                      or "Summarise the hunt in one sentence for the briefing.")
        result = await self.respond(message, state)
        self.ctx.emit(self.name, "tool_call",
                      f"copilot tools: {', '.join(result['tool_calls']) or 'none'}")
        return result
