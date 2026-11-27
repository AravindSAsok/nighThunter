"""NightHunter CLI (Typer + Rich): everything runs from here."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .core.config import REPO_ROOT, get_settings, reset_settings_cache
from .core.db import col, init_db, session_scope
from .core.models import Application, Artifact, Job, JobScore, Resume
from .doctor import run_doctor
from .graph.hunt_graph import HuntOptions, run_hunt

app = typer.Typer(add_completion=False, help="NightHunter - you sleep, NightHunter hunts.")
console = Console()

DEFAULT_PREFS = {
    "roles": [], "seniority": [], "locations": [], "must_have_skills": [],
    "nice_to_have_skills": [], "avoid_skills": [], "salary_floor": 0,
    "salary_target": 0, "salary_currency": "INR", "salary_period": "year",
    "work_modes": ["remote", "hybrid"], "employment_types": ["full-time"],
    "posted_within_days": 14, "visa_sponsorship": None,
}


@app.command()
def version() -> None:
    """Print the installed version."""
    console.print(f"NightHunter [bold cyan]{__version__}[/bold cyan]")


@app.command()
def init(force: bool = typer.Option(False, help="Overwrite existing config files.")) -> None:
    """Interactive first-run wizard: preferences, privacy mode, provider hints."""
    settings = get_settings()
    settings.ensure_dirs()
    init_db(settings)
    console.print(Panel.fit("NightHunter setup - press Enter to accept each default",
                            style="cyan"))
    roles = typer.prompt("Target roles (comma separated)", default="Senior AI Engineer")
    locations = typer.prompt("Locations", default="Remote - India, Bengaluru")
    floor = typer.prompt("Salary floor (in your currency)", default="2000000")
    currency = typer.prompt("Currency", default="INR")
    privacy = typer.prompt("Privacy mode (strict/balanced/local-only)", default="balanced")
    prefs = {**DEFAULT_PREFS,
             "roles": [r.strip() for r in roles.split(",") if r.strip()],
             "locations": [loc.strip() for loc in locations.split(",") if loc.strip()],
             "salary_floor": float(floor), "salary_currency": currency.upper()}
    yaml_path = REPO_ROOT / "nighthunter.yaml"
    if force or not yaml_path.exists():
        import yaml as _yaml

        yaml_path.write_text(_yaml.safe_dump(
            {"privacy_mode": privacy, "hunt": {"queries_per_source": 2},
             "preferences": prefs}, sort_keys=False), encoding="utf-8")
    env_path = REPO_ROOT / ".env"
    if not env_path.exists():
        shutil.copyfile(REPO_ROOT / ".env.example", env_path)
    with session_scope(settings) as session:
        from .core.models import Setting

        session.add(Setting(key="preferences", value={"value": prefs}))
    console.print("[green]Wrote nighthunter.yaml and .env[/green] "
                  "(both gitignored). Add free API keys to .env when you want live LLMs.")
    console.print("Next: [bold]nighthunter doctor[/bold], then [bold]nighthunter demo[/bold]")


@app.command()
def doctor(live_sources: bool = typer.Option(False, "--live-sources",
                                             help="Actually ping each source.")) -> None:
    """Check Python, DB, folders, providers, sources and the API port."""
    report = asyncio.run(run_doctor(live_sources=live_sources))
    table = Table(title="NightHunter doctor", show_lines=False)
    table.add_column("", width=4)
    table.add_column("Area", style="bold")
    table.add_column("Detail")
    icons = {"ok": "[green]OK[/green]", "warn": "[yellow]WARN[/yellow]",
             "fail": "[red]FAIL[/red]", "skip": "[dim]SKIP[/dim]"}
    for check in report.checks:
        table.add_row(icons.get(check.status, "?"), check.area, check.detail)
        if check.fix and check.status != "ok":
            table.add_row("", "", f"[dim]-> {check.fix}[/dim]")
    console.print(table)
    console.print(f"{report.counts()} - {'[green]ready[/green]' if report.ok else '[red]fix failures[/red]'}")
    raise typer.Exit(code=0 if report.ok else 1)


async def _demo(mode: str) -> dict[str, Any]:
    settings = get_settings()
    init_db(settings)
    resume = json.loads((REPO_ROOT / "data" / "demo" / "resume.json").read_text(encoding="utf-8"))
    console.print("[cyan]Running the offline demo hunt (mock LLM, bundled jobs)...[/cyan]")
    return await run_hunt(HuntOptions(mode=mode, is_demo=True, trigger="demo",
                                      prefs={"roles": ["Senior AI Engineer"],
                                             "locations": ["Remote - India"],
                                             "must_have_skills": ["Python", "LLM"],
                                             "salary_floor": 2000000,
                                             "salary_currency": "INR"},
                                      json_resume=resume), settings)


@app.command()
def demo(mode: str = typer.Option("A", help="A, B, C or D"), top: int = 5) -> None:
    """Run the full offline demo hunt: 18 agents, demo jobs, no keys, no network."""
    state = asyncio.run(_demo(mode))
    table = Table(title="Top matches")
    for column in ("#", "Score", "Title", "Company", "Bucket", "Location"):
        table.add_column(column)
    scores = state.get("scores") or {}
    for position, job in enumerate((state.get("jobs") or [])[:top], start=1):
        score = scores.get(str(job.get("dedupe_hash")), {})
        table.add_row(str(position), f"{score.get('score', 0):.1f}", str(job.get("title")),
                      str(job.get("company")), str(score.get("bucket", "")),
                      str(job.get("location", "")))
    console.print(table)
    artifacts = state.get("artifacts") or []
    console.print(f"Jobs: {len(state.get('jobs') or [])} - scores: {len(scores)} - "
                  f"artifacts: {len(artifacts)}")
    briefing = state.get("briefing") or {}
    if briefing:
        console.print(Panel(str(briefing.get("headline", "")), title="Morning Briefing",
                            style="magenta"))
    console.print(f"[green]{state.get('summary', '')}[/green]")
    console.print("Run [bold]nighthunter serve[/bold] to explore it in the UI.")


@app.command()
def hunt(mode: str = typer.Option("D", help="A, B, C or D"),
         resume: Path | None = typer.Option(None, help="Résumé file (PDF/DOCX/TXT/MD/JSON)"),
         prefs_file: Path | None = typer.Option(None, help="JSON file of preferences"),
         demo_mode: bool = typer.Option(False, "--demo", help="Use bundled demo data")) -> None:
    """Run a hunt (live sources by default, demo data with --demo)."""
    if demo_mode:
        demo(mode=mode)
        return
    settings = get_settings()
    init_db(settings)
    json_resume = None
    if resume is not None:
        from .documents.resume_parse import parse_resume

        json_resume, _ = parse_resume(resume.read_bytes(), resume.name)
    prefs = json.loads(prefs_file.read_text(encoding="utf-8")) if prefs_file else {}
    with session_scope(settings) as session:
        base = session.query(Resume).filter(col(Resume.is_base).is_(True)).first()
        if base is not None and json_resume is None:
            json_resume = dict(base.json_resume)
    state = asyncio.run(run_hunt(HuntOptions(mode=mode, prefs=prefs,
                                             json_resume=json_resume), settings))
    console.print(f"[green]{state.get('summary', '')}[/green]")
    if state.get("errors"):
        console.print(f"[red]{state['errors']}[/red]")


@app.command()
def serve(host: str = typer.Option("", help="Bind address (default 127.0.0.1)"),
          port: int = typer.Option(0, help="Port (default 8765)"),
          reload: bool = typer.Option(False, help="Auto-reload for development")) -> None:
    """Start the API + UI on localhost."""
    import uvicorn

    settings = get_settings()
    bind_host = host or settings.host
    bind_port = port or settings.port
    console.print(f"NightHunter on [bold]http://{bind_host}:{bind_port}[/bold] "
                  f"({settings.privacy_mode} privacy, "
                  f"{'demo' if settings.mock_llm else 'live'} LLM mode)")
    uvicorn.run("nighthunter.api.app:app", host=bind_host, port=bind_port, reload=reload)


@app.command()
def daemon(once: bool = typer.Option(False, "--once", help="Run one night shift and exit")) -> None:
    """Run Night Shift in the foreground (or once) and deliver the briefing."""
    from .scheduler import run_night_shift, start_daemon

    if once:
        result = asyncio.run(run_night_shift())
        console.print(f"[green]{result['summary']}[/green]")
        console.print(result["briefing"])
        return
    start_daemon()


@app.command()
def jobs(limit: int = 15, min_score: float = 0, bucket: str = "") -> None:
    """List the current job board."""
    settings = get_settings()
    with session_scope(settings) as session:
        rows = session.query(Job).filter(col(Job.closed_at).is_(None)).all()
        scores = {row.job_id: row for row in session.query(JobScore).all()}
        table = Table(title="Job board")
        for column in ("ID", "Score", "Title", "Company", "Bucket", "Source"):
            table.add_column(column)
        ordered = sorted(rows, key=lambda job: -(scores[job.id].score
                                                 if job.id in scores else 0))
        shown = 0
        for job in ordered:
            score = scores.get(job.id)
            if min_score and (score.score if score else 0) < min_score:
                continue
            if bucket and (score.bucket if score else "") != bucket:
                continue
            table.add_row(str(job.id), f"{score.score if score else 0:.1f}", job.title,
                          job.company, score.bucket if score else "-", job.source)
            shown += 1
            if shown >= limit:
                break
    console.print(table)


@app.command("import-resume")
def import_resume(path: Path) -> None:
    """Import a résumé (PDF, DOCX, TXT, MD, JSON Resume) as the base profile."""
    from .documents.resume_parse import build_profile, parse_resume

    if not path.exists():
        console.print(f"[red]{path} not found[/red]")
        raise typer.Exit(code=1)
    json_resume, fmt = parse_resume(path.read_bytes(), path.name)
    profile = build_profile(json_resume)
    settings = get_settings()
    settings.ensure_dirs()
    target = settings.uploads_dir / path.name
    target.write_bytes(path.read_bytes())
    with session_scope(settings) as session:
        for existing in session.query(Resume).all():
            existing.is_base = False
        session.add(Resume(label=path.stem, format=fmt, filename=path.name,
                           json_resume=json_resume, is_base=True, file_path=str(target)))
    console.print(f"[green]Parsed {path.name}[/green] ({fmt}) - "
                  f"{len(json_resume.get('work') or [])} roles, "
                  f"{len(profile.get('skills') or [])} skills, "
                  f"seniority {profile.get('seniority')}")
    for spot in profile.get("weak_spots") or []:
        console.print(f"[yellow]weak spot:[/yellow] {spot}")


@app.command()
def tailor(job_id: int, fmt: str = typer.Option("pdf,docx,md", help="Export formats")) -> None:
    """Tailor the base résumé to one job, run the Truthfulness Guard and export."""
    from .agents.base import AgentContext
    from .agents.tailor import TailorAgent
    from .core.models import Job as JobModel
    from .documents.resume_render import export_resume
    from .documents.truthfulness import GroundingReport

    settings = get_settings()
    with session_scope(settings) as session:
        job = session.get(JobModel, job_id)
        base = session.query(Resume).filter(col(Resume.is_base).is_(True)).first()
        if job is None or base is None:
            console.print("[red]Need a stored job and a base résumé.[/red]")
            raise typer.Exit(code=1)
        payload = {"title": job.title, "company": job.company, "skills": job.skills or [],
                   "description": job.description}
        json_resume = dict(base.json_resume)
    result = asyncio.run(TailorAgent(AgentContext(settings=settings)).execute(
        {"json_resume": json_resume, "jobs": [payload]}))
    artifacts = result.get("artifacts") or []
    if not artifacts:
        console.print("[red]Tailoring produced no artifact.[/red]")
        raise typer.Exit(code=1)
    artifact = artifacts[0]
    formats = tuple(part.strip() for part in fmt.split(",") if part.strip())
    truth = artifact.get("truth_check") or {}
    report = GroundingReport(ok=bool(truth.get("ok", True)),
                             violations=list(truth.get("violations") or []))
    written = export_resume(artifact["json_resume"], settings.var_path / "exports",
                            stem=f"tailored-{job_id}", formats=formats, report=report)
    console.print(f"[green]{artifact['title']}[/green] - keyword coverage "
                  f"{artifact.get('keyword_coverage')}")
    for path in written.values():
        console.print(f"  wrote {path}")
    if not report.ok:
        console.print("[yellow]Truthfulness Guard flagged:[/yellow] " +
                      "; ".join(report.violations[:5]))


@app.command()
def export(artifact_id: int, fmt: str = typer.Option("pdf,docx,md")) -> None:
    """Re-export a stored artifact."""
    from .documents.resume_render import export_resume, write_docx, write_pdf

    settings = get_settings()
    with session_scope(settings) as session:
        row = session.get(Artifact, artifact_id)
        if row is None:
            console.print("[red]artifact not found[/red]")
            raise typer.Exit(code=1)
        title, body, provenance = row.title, row.body, row.provenance or {}
    out = settings.var_path / "exports"
    formats = tuple(part.strip() for part in fmt.split(",") if part.strip())
    json_resume = provenance.get("json_resume")
    if json_resume:
        written = export_resume(json_resume, out, stem=f"artifact-{artifact_id}",
                                formats=formats)
    else:
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        stem = out / f"artifact-{artifact_id}"
        if "md" in formats:
            stem.with_suffix(".md").write_text(body, encoding="utf-8")
            written["md"] = str(stem.with_suffix(".md"))
        if "pdf" in formats:
            written["pdf"] = str(write_pdf(body, stem.with_suffix(".pdf"), title=title))
        if "docx" in formats:
            written["docx"] = str(write_docx(body, stem.with_suffix(".docx")))
    console.print(f"[green]{title}[/green]")
    for written_format, path in written.items():
        console.print(f"  {written_format}: {path}")


@app.command("eval")
def run_eval(live: bool = typer.Option(False, help="Use live LLMs instead of the mock")) -> None:
    """Run the offline golden-set evals (ranking, scam/ghost, truthfulness, injection)."""
    if live:
        os.environ["NIGHTHUNTER_MOCK_LLM"] = "0"
        reset_settings_cache()
    from .evaluation import run_all

    report = asyncio.run(run_all())
    console.print_json(json.dumps(report, default=str))
    raise typer.Exit(code=0 if report.get("ok") else 1)


@app.command()
def mcp() -> None:
    """Run the MCP server over stdio (search_jobs, tailor_resume, get_briefing, ...)."""
    from .mcp_server import run

    run()


@app.command()
def web(build: bool = typer.Option(True, help="Build the React UI before serving")) -> None:
    """Build the web UI into web/dist (served by the API at /)."""
    web_dir = REPO_ROOT / "web"
    if not web_dir.exists():
        console.print("[yellow]web/ not found - API-only install.[/yellow]")
        return
    npm = shutil.which("npm")
    if npm is None:
        console.print("[red]npm not found. Install Node 20+ and retry.[/red]")
        raise typer.Exit(code=1)
    if build:
        for command in ([npm, "install", "--no-audit", "--no-fund"], [npm, "run", "build"]):
            console.print(f"[dim]$ {' '.join(command)}[/dim]")
            subprocess.run(command, cwd=web_dir, check=True)
    console.print("[green]Built web/dist. Run `nighthunter serve` to open the UI.[/green]")


@app.command()
def pipeline() -> None:
    """Show the application pipeline."""
    settings = get_settings()
    with session_scope(settings) as session:
        rows = session.query(Application).all()
        jobs = {job.id: job for job in session.query(Job).all()}
        table = Table(title="Pipeline")
        for column in ("ID", "Stage", "Title", "Company", "Next action"):
            table.add_column(column)
        for row in rows:
            job = jobs.get(row.job_id)
            table.add_row(str(row.id), row.stage, job.title if job else "-",
                          job.company if job else "-",
                          row.next_action_at.strftime("%Y-%m-%d") if row.next_action_at else "-")
    console.print(table)


def main() -> None:  # pragma: no cover - console entry point
    try:
        app()
    except KeyboardInterrupt:
        console.print("[dim]stopped[/dim]")
        sys.exit(130)


if __name__ == "__main__":  # pragma: no cover
    main()
