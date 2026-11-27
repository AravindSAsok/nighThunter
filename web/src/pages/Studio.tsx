import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, Card, Empty, Loading, timeAgo } from "../components/ui";
import { useUi } from "../store";

const KINDS = [
  { id: "", label: "All" },
  { id: "resume", label: "Tailored résumés" },
  { id: "cover_letter", label: "Cover letters" },
  { id: "outreach", label: "Outreach" },
];

export default function Studio() {
  const toast = useUi((state) => state.toast);
  const [kind, setKind] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [jobId, setJobId] = useState<string>("");

  const artifacts = useQuery({ queryKey: ["artifacts", kind], queryFn: () => api.artifacts() });
  const jobs = useQuery({ queryKey: ["jobs", "studio"], queryFn: () => api.jobs({ limit: 100 }) });
  const filtered = useMemo(
    () => (artifacts.data ?? []).filter((artifact) => !kind || artifact.kind === kind),
    [artifacts.data, kind],
  );
  const active = filtered.find((artifact) => artifact.id === selected) ?? filtered[0];

  const tailor = useMutation({
    mutationFn: (id: number) => api.tailor(id),
    onSuccess: (data) => {
      toast(`Tailored résumé ready (${data.keyword_coverage ?? 0}% keyword coverage).`);
      artifacts.refetch();
      setSelected(data.artifact_id);
    },
    onError: (error: Error) => toast(`Tailoring failed: ${error.message}`),
  });

  const exportOne = useMutation({
    mutationFn: (id: number) => api.exportArtifact(id, "pdf,docx,md"),
    onSuccess: (data) => toast(`Exported ${Object.keys(data.files).join(", ")} to var/exports.`),
    onError: (error: Error) => toast(`Export failed: ${error.message}`),
  });

  const truth = active?.truth_check;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Application studio</h1>
          <p className="sub">Tailored résumés, letters and outreach — grounded in your real experience.</p>
        </div>
        <div className="row">
          <select className="select" style={{ width: 260 }} value={jobId} onChange={(event) => setJobId(event.target.value)}>
            <option value="">Tailor for a job…</option>
            {(jobs.data?.jobs ?? []).map((job) => (
              <option key={job.id} value={job.id}>{job.title} — {job.company}</option>
            ))}
          </select>
          <button
            className="btn primary"
            disabled={!jobId || tailor.isPending}
            onClick={() => tailor.mutate(Number(jobId))}
          >
            {tailor.isPending ? <span className="spinner" /> : "✎"} Tailor
          </button>
        </div>
      </div>

      <div className="row">
        {KINDS.map((option) => (
          <button
            key={option.id}
            className={`chip ${kind === option.id ? "on" : ""}`}
            onClick={() => {
              setKind(option.id);
              setSelected(null);
            }}
          >
            {option.label}
          </button>
        ))}
      </div>

      {artifacts.isLoading ? <Loading rows={5} /> : !active ? (
        <Empty
          title="No artifacts yet"
          hint="Pick a job above and tailor your base résumé. The Truthfulness Guard runs automatically."
        />
      ) : (
        <div className="board" style={{ gridTemplateColumns: "minmax(280px, 340px) 1fr" }}>
          <div className="joblist">
            {filtered.map((artifact) => (
              <button
                key={artifact.id}
                className={`job-row ${artifact.id === active.id ? "sel" : ""}`}
                style={{ gridTemplateColumns: "1fr auto" }}
                onClick={() => setSelected(artifact.id)}
              >
                <span>
                  <span className="title">{artifact.title}</span>
                  <div className="meta">{artifact.kind.replace("_", " ")} · {artifact.created_at ? timeAgo(artifact.created_at) : ""}</div>
                </span>
                <Badge tone={artifact.truth_check?.ok === false ? "ghost" : "target"}>
                  {artifact.truth_check?.ok === false ? "flagged" : "grounded"}
                </Badge>
              </button>
            ))}
          </div>

          <div className="detail stack">
            <Card
              title={active.title}
              action={
                <div className="row">
                  <Badge tone={truth?.ok === false ? "ghost" : "target"}>
                    truthfulness {truth?.ok === false ? "failed" : "passed"}
                  </Badge>
                  {typeof active.keyword_coverage === "number" && (
                    <Badge tone="new">{Math.round(active.keyword_coverage)}% keywords</Badge>
                  )}
                </div>
              }
            >
              <div className="row" style={{ marginBottom: 12 }}>
                <button className="btn primary" onClick={() => exportOne.mutate(active.id)} disabled={exportOne.isPending}>
                  ⤓ Export PDF · DOCX · MD
                </button>
                <button
                  className="btn"
                  onClick={() => {
                    navigator.clipboard.writeText(active.body);
                    toast("Copied to clipboard.");
                  }}
                >
                  Copy text
                </button>
              </div>
              {truth?.violations?.length ? (
                <div className="stack" style={{ marginBottom: 12 }}>
                  <span className="card-title" style={{ marginBottom: 0 }}>Truthfulness Guard</span>
                  <ul className="reason">
                    {truth.violations.map((violation, index) => (
                      <li key={index} style={{ color: "var(--amber)" }}>{violation}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              <pre className="pre">{active.body}</pre>
            </Card>

            <Card title="Why this is safe to send">
              <p className="muted" style={{ fontSize: 13.5 }}>
                Every employer, title, date, degree, certificate and metric in the artifact is
                checked against your source résumé. Anything ungrounded is stripped or flagged
                before export. NightHunter never invents experience, and never submits the
                application for you.
              </p>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
