import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, type Job } from "../api";
import { Badge, Bullets, Card, Empty, Loading, ScoreRing, money, timeAgo } from "../components/ui";
import { useUi } from "../store";

const BUCKETS = ["", "target", "reach", "safety"];

export default function JobBoard() {
  const navigate = useNavigate();
  const toast = useUi((state) => state.toast);
  const [query, setQuery] = useState("");
  const [bucket, setBucket] = useState("");
  const [remote, setRemote] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const [help, setHelp] = useState(false);

  const list = useQuery({
    queryKey: ["jobs", query, bucket, remote],
    queryFn: () => api.jobs({ q: query, bucket, remote, limit: 200 }),
  });
  const jobs = list.data?.jobs ?? [];
  const active = useMemo(
    () => jobs.find((job) => job.id === selected) ?? jobs[0] ?? null,
    [jobs, selected],
  );
  const detail = useQuery({
    queryKey: ["job", active?.id],
    queryFn: () => api.job(active!.id),
    enabled: Boolean(active?.id),
  });

  const feedback = useMutation({
    mutationFn: ({ id, action }: { id: number; action: string }) => api.feedback(id, action),
    onSuccess: (_, variables) => {
      toast(variables.action === "hide" ? "Hidden from the board." : "Feedback saved — the Learner will use it.");
      list.refetch();
    },
  });

  const tailor = useMutation({
    mutationFn: (id: number) => api.tailor(id),
    onSuccess: (data) => {
      toast(`Tailored: ${data.title} — opening the studio.`);
      navigate("/studio");
    },
    onError: (error: Error) => toast(`Tailoring needs a base résumé: ${error.message}`),
  });

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const tag = (event.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      const index = jobs.findIndex((job) => job.id === active?.id);
      if (event.key === "j") setSelected(jobs[Math.min(index + 1, jobs.length - 1)]?.id ?? null);
      if (event.key === "k") setSelected(jobs[Math.max(index - 1, 0)]?.id ?? null);
      if (event.key === "s" && active) feedback.mutate({ id: active.id, action: "save" });
      if (event.key === "h" && active) feedback.mutate({ id: active.id, action: "hide" });
      if (event.key === "t" && active) tailor.mutate(active.id);
      if (event.key === "?") setHelp((value) => !value);
      if (event.key === "Escape") setHelp(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [jobs, active, feedback, tailor]);

  const job: Job | undefined = detail.data ?? active ?? undefined;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Job board</h1>
          <p className="sub">{list.data?.total ?? 0} jobs · every score explained</p>
        </div>
        <div className="row">
          <input
            className="input"
            style={{ width: 220 }}
            placeholder="Search title, company, skill…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            aria-label="Search jobs"
          />
          <select className="select" style={{ width: 130 }} value={bucket} onChange={(event) => setBucket(event.target.value)}>
            {BUCKETS.map((option) => (
              <option key={option} value={option}>{option || "all buckets"}</option>
            ))}
          </select>
          <label className="switch">
            <input type="checkbox" checked={remote} onChange={(event) => setRemote(event.target.checked)} />
            remote only
          </label>
          <button className="btn sm ghost" onClick={() => setHelp((value) => !value)}>?</button>
        </div>
      </div>

      {help && (
        <Card>
          <div className="hintbar">
            <span><kbd>j</kbd>/<kbd>k</kbd> move</span>
            <span><kbd>s</kbd> save</span>
            <span><kbd>h</kbd> hide</span>
            <span><kbd>t</kbd> tailor résumé</span>
            <span><kbd>Esc</kbd> close help</span>
          </div>
        </Card>
      )}

      {list.isLoading ? <Loading rows={6} /> : jobs.length === 0 ? (
        <Empty title="No jobs match" hint="Clear the filters, or run a hunt from Mission Control." />
      ) : (
        <div className="board">
          <div className="joblist">
            {jobs.map((job) => (
              <button
                key={job.id}
                className={`job-row ${job.id === active?.id ? "sel" : ""}`}
                onClick={() => setSelected(job.id)}
              >
                <ScoreRing score={job.score} bucket={job.bucket} />
                <span>
                  <span className="title">{job.title}</span>
                  <div className="meta">{job.company} · {job.location || "location unknown"}</div>
                  <div className="row" style={{ marginTop: 4 }}>
                    <Badge tone={job.bucket}>{job.bucket}</Badge>
                    {job.trust_score < 50 && <Badge tone="scam">scam risk</Badge>}
                    {job.ghost_score >= 40 && <Badge tone="ghost">ghost</Badge>}
                    {job.is_repost && <Badge tone="ghost">repost</Badge>}
                  </div>
                </span>
                <span className="dim">{money(job.salary)}</span>
              </button>
            ))}
          </div>

          <div className="detail stack">
            {!job ? <Empty title="Pick a job" /> : (
              <>
                <Card>
                  <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                    <div>
                      <h2>{job.title}</h2>
                      <p className="muted">{job.company} · {job.location || "location unknown"} · {job.work_mode}</p>
                      <div className="row" style={{ marginTop: 8 }}>
                        <Badge tone={job.bucket}>{job.bucket}</Badge>
                        <Badge>{Math.round(job.score)}/100</Badge>
                        <Badge>confidence {Math.round(job.confidence * 100)}%</Badge>
                        {job.seniority && <Badge>{job.seniority}</Badge>}
                        <Badge>{job.source}</Badge>
                      </div>
                    </div>
                    <ScoreRing score={job.score} bucket={job.bucket} />
                  </div>
                  <div className="row" style={{ marginTop: 14 }}>
                    <a className="btn primary" href={job.apply_url || job.url} target="_blank" rel="noreferrer">
                      Open apply page ↗
                    </a>
                    <button className="btn" onClick={() => tailor.mutate(job.id)} disabled={tailor.isPending}>
                      {tailor.isPending ? <span className="spinner" /> : "✎"} Tailor résumé
                    </button>
                    <button className="btn" onClick={() => feedback.mutate({ id: job.id, action: "save" })}>Save</button>
                    <button className="btn ghost" onClick={() => feedback.mutate({ id: job.id, action: "hide" })}>Hide</button>
                  </div>
                  <p className="dim" style={{ marginTop: 10 }}>
                    NightHunter never submits applications. It prepares the kit; you press send.
                  </p>
                </Card>

                <div className="grid cols-2">
                  <Card title="Why this score">
                    <Bullets items={job.why} empty="No reasons recorded." />
                    <div className="stack" style={{ marginTop: 12 }}>
                      {Object.entries(job.breakdown).map(([key, value]) => (
                        <div key={key}>
                          <div className="row" style={{ justifyContent: "space-between" }}>
                            <span className="dim">{key}</span>
                            <span className="dim">{value.toFixed(1)}</span>
                          </div>
                          <div className="meter"><i style={{ width: `${Math.min(100, value * 4)}%` }} /></div>
                        </div>
                      ))}
                    </div>
                  </Card>
                  <Card title="Gaps and how to close them">
                    <Bullets items={job.gaps} empty="No gaps found." />
                    <div className="divider" />
                    <Bullets items={job.how_to_close} empty="Nothing to fix." />
                    {(job.red_flags.length > 0 || job.trust_flags.length > 0) && (
                      <>
                        <div className="card-title" style={{ marginTop: 14 }}>Red flags</div>
                        <Bullets items={[...job.red_flags, ...job.trust_flags]} />
                      </>
                    )}
                  </Card>
                </div>

                <Card title="Job details">
                  <dl className="kv">
                    <dt>Salary</dt><dd>{money(job.salary)}{job.salary.is_estimated ? " (estimated)" : ""}</dd>
                    <dt>Posted</dt><dd>{timeAgo(job.posted_at)}</dd>
                    <dt>Employment</dt><dd>{job.employment_type || "—"}</dd>
                    <dt>Trust / ghost</dt><dd>{job.trust_score.toFixed(0)} / {job.ghost_score.toFixed(0)}</dd>
                    <dt>Skills</dt><dd>{job.skills.length ? job.skills.join(", ") : "—"}</dd>
                    <dt>Times seen</dt><dd>{job.times_seen}{job.is_repost ? " · repost detected" : ""}</dd>
                  </dl>
                  {job.artifacts && job.artifacts.length > 0 && (
                    <>
                      <div className="card-title" style={{ marginTop: 14 }}>Application kit</div>
                      <div className="row">
                        {job.artifacts.map((artifact) => (
                          <Badge key={artifact.id} tone={artifact.truth_check?.ok === false ? "ghost" : "target"}>
                            {artifact.kind}
                          </Badge>
                        ))}
                      </div>
                    </>
                  )}
                  {job.description && (
                    <>
                      <div className="card-title" style={{ marginTop: 14 }}>Description</div>
                      <p style={{ whiteSpace: "pre-wrap", fontSize: 13.5 }}>{job.description.slice(0, 4000)}</p>
                    </>
                  )}
                </Card>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
