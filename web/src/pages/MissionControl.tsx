import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { Badge, Card, Empty, Loading, Stat, timeAgo } from "../components/ui";
import { useUi } from "../store";

export default function MissionControl() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const toast = useUi((state) => state.toast);
  const hunts = useQuery({ queryKey: ["hunts"], queryFn: api.hunts });
  const briefing = useQuery({ queryKey: ["briefing"], queryFn: api.briefing });
  const jobs = useQuery({ queryKey: ["jobs", "top"], queryFn: () => api.jobs({ limit: 50 }) });
  const pipeline = useQuery({ queryKey: ["pipeline"], queryFn: api.pipeline });

  const startDemo = useMutation({
    mutationFn: api.startDemo,
    onSuccess: () => {
      toast("Demo hunt started — the agents are working.");
      window.setTimeout(() => {
        client.invalidateQueries();
        navigate("/agents");
      }, 1200);
    },
    onError: (error: Error) => toast(`Could not start the hunt: ${error.message}`),
  });

  const latest = hunts.data?.[0];
  const total = jobs.data?.total ?? 0;
  const strong = jobs.data?.jobs.filter((job) => job.score >= 65).length ?? 0;
  const applied = Object.values(pipeline.data?.columns ?? {})
    .flat()
    .filter((card) => card.stage !== "saved" && card.stage !== "preparing").length;
  const top = jobs.data?.jobs.slice(0, 5) ?? [];
  const applyPlan = (briefing.data?.apply_plan ?? []).slice(0, 5);

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Mission Control</h1>
          <p className="sub">
            {latest
              ? `Last hunt ${timeAgo(latest.started_at)} · ${latest.status} · ${latest.jobs_found} jobs`
              : "No hunts yet. Run the offline demo to see the whole machine work."}
          </p>
        </div>
        <div className="row">
          <button className="btn" onClick={() => navigate("/onboarding")}>Edit profile</button>
          <button
            className="btn primary"
            onClick={() => startDemo.mutate()}
            disabled={startDemo.isPending}
          >
            {startDemo.isPending ? <span className="spinner" /> : "▶"} Run demo hunt
          </button>
        </div>
      </div>

      <div className="grid cols-4">
        <Card><Stat value={total} label="Jobs on the board" note={`${strong} strong matches`} /></Card>
        <Card><Stat value={latest?.jobs_ranked ?? 0} label="Ranked last hunt" note={latest ? `mode ${latest.mode}` : "—"} /></Card>
        <Card><Stat value={applied} label="Active applications" note="beyond preparing" /></Card>
        <Card><Stat value={briefing.data?.date || "—"} label="Latest briefing" note={briefing.data?.headline ? "ready" : "not yet"} /></Card>
      </div>

      <div className="grid cols-2">
        <Card
          title="Morning Briefing"
          action={briefing.data?.headline ? <Badge tone="new">overnight</Badge> : undefined}
        >
          {briefing.isLoading ? <Loading rows={2} /> : briefing.data?.headline ? (
            <div className="stack">
              <h2>{briefing.data.headline}</h2>
              {(briefing.data.expiring.length > 0 || briefing.data.followups.length > 0) && (
                <div className="row">
                  {briefing.data.expiring.length > 0 && (
                    <Badge tone="ghost">{briefing.data.expiring.length} expiring</Badge>
                  )}
                  {briefing.data.followups.length > 0 && (
                    <Badge tone="new">{briefing.data.followups.length} follow-ups due</Badge>
                  )}
                </div>
              )}
              <p className="muted">
                Night Shift diffs every run against what you have already seen, so this is only
                what is new — plus anything about to disappear.
              </p>
              <Link className="btn sm" to="/jobs">Open the job board →</Link>
            </div>
          ) : (
            <Empty title="No briefing yet" hint="Run a hunt and Night Shift will write one." />
          )}
        </Card>

        <Card title="Daily Apply Plan" action={<span className="dim">score × freshness</span>}>
          {applyPlan.length === 0 ? (
            <Empty title="Nothing queued" hint="Five best jobs appear here after a hunt." />
          ) : (
            <ol className="reason" style={{ margin: 0, paddingLeft: 18 }}>
              {applyPlan.map((item, index) => (
                <li key={index} style={{ marginBottom: 6 }}>
                  <strong>{item.title}</strong> <span className="muted">at {item.company}</span>{" "}
                  {typeof item.score === "number" && <Badge tone="target">{Math.round(item.score)}</Badge>}
                  {item.reason && <div className="dim">{item.reason}</div>}
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>

      <div className="grid cols-2">
        <Card title="Best matches right now" action={<Link className="btn sm ghost" to="/jobs">View all</Link>}>
          {jobs.isLoading ? <Loading /> : top.length === 0 ? (
            <Empty title="The board is empty" hint="Run a hunt to fill it." />
          ) : (
            <div className="stack">
              {top.map((job) => (
                <div className="row" key={job.id} style={{ justifyContent: "space-between" }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: 13.5 }}>{job.title}</div>
                    <div className="dim">{job.company} · {job.location || "location unknown"}</div>
                  </div>
                  <div className="row">
                    <Badge tone={job.bucket}>{job.bucket}</Badge>
                    <Badge>{Math.round(job.score)}</Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card title="Recent hunts">
          {hunts.isLoading ? <Loading rows={2} /> : !hunts.data?.length ? (
            <Empty title="No runs yet" hint="Each run is checkpointed, resumable and cancelable." />
          ) : (
            <table className="table">
              <thead>
                <tr><th>#</th><th>Mode</th><th>Status</th><th>Jobs</th><th>When</th></tr>
              </thead>
              <tbody>
                {hunts.data.slice(0, 6).map((hunt) => (
                  <tr key={hunt.id}>
                    <td>{hunt.id}</td>
                    <td>{hunt.mode}{hunt.is_demo ? " · demo" : ""}</td>
                    <td><Badge tone={hunt.status === "done" ? "target" : hunt.status === "failed" ? "scam" : "new"}>{hunt.status}</Badge></td>
                    <td>{hunt.jobs_found}</td>
                    <td className="dim">{timeAgo(hunt.started_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </div>
  );
}
