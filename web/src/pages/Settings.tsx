import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, Card, Empty, Loading } from "../components/ui";
import { useUi } from "../store";

const WEIGHT_KEYS = ["skills", "role", "location", "domain", "compensation", "company", "freshness"] as const;
const CHANNELS = ["telegram", "discord", "ntfy", "email", "desktop"];

export default function Settings() {
  const client = useQueryClient();
  const toast = useUi((state) => state.toast);
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const providers = useQuery({ queryKey: ["providers"], queryFn: api.providers });
  const doctor = useQuery({ queryKey: ["doctor"], queryFn: api.doctor });
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [privacy, setPrivacy] = useState("balanced");

  useEffect(() => {
    const stored = settings.data?.weights as Record<string, number> | undefined;
    if (stored) setWeights(stored);
    const mode = settings.data?.privacy_mode as string | undefined;
    if (mode) setPrivacy(mode);
  }, [settings.data]);

  const save = useMutation({
    mutationFn: () => api.patchSettings({ weights, privacy_mode: privacy }),
    onSuccess: () => toast("Settings saved."),
    onError: (error: Error) => toast(`Could not save: ${error.message}`),
  });

  const toggle = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => api.toggleSource(id, enabled),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["sources"] });
      toast("Source updated.");
    },
  });

  const testChannel = useMutation({
    mutationFn: (channel: string) => api.testNotification(channel),
    onSuccess: (_, channel) => toast(`${channel}: test sent (or explain why it could not).`),
    onError: (error: Error) => toast(`${error.message}`),
  });

  const wipe = useMutation({
    mutationFn: api.deleteAll,
    onSuccess: () => {
      toast("All local data deleted.");
      client.invalidateQueries();
    },
  });

  const downloadExport = async () => {
    const data = await api.exportAll();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "nighthunter-export.json";
    link.click();
    URL.revokeObjectURL(url);
    toast("Export downloaded — your data, in one file.");
  };

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Settings</h1>
          <p className="sub">Weights, privacy, sources, providers and your data.</p>
        </div>
        <button className="btn primary" onClick={() => save.mutate()} disabled={save.isPending}>
          Save changes
        </button>
      </div>

      <div className="grid cols-2">
        <Card title="Scoring weights">
          <div className="stack">
            {WEIGHT_KEYS.map((key) => (
              <label key={key} className="row" style={{ gap: 12 }}>
                <span className="dim" style={{ width: 110 }}>{key}</span>
                <input
                  type="range"
                  min={0}
                  max={50}
                  value={weights[key] ?? 0}
                  onChange={(event) =>
                    setWeights((value) => ({ ...value, [key]: Number(event.target.value) }))
                  }
                  style={{ flex: 1 }}
                />
                <span className="mono" style={{ width: 34, textAlign: "right" }}>{weights[key] ?? 0}</span>
              </label>
            ))}
            <p className="dim">Weights are normalised to 100 before scoring.</p>
          </div>
        </Card>

        <Card title="Privacy">
          <div className="stack">
            <select className="select" value={privacy} onChange={(event) => setPrivacy(event.target.value)}>
              <option value="strict">strict — strip identifiers before any remote call</option>
              <option value="balanced">balanced — send what the task needs</option>
              <option value="local-only">local-only — Ollama + local embeddings only</option>
            </select>
            <dl className="kv">
              <dt>LLM mode</dt><dd>{String(settings.data?.providers ?? "—")}</dd>
              <dt>Data folder</dt><dd className="mono">{String(settings.data?.var_dir ?? "")}</dd>
              <dt>API token</dt><dd>{settings.data?.api_token_required ? "required" : "not required (loopback)"}</dd>
            </dl>
            <p className="dim">
              No telemetry. Everything lives in <code>var/</code>; jobs and résumés never leave
              your machine except as prompt context for the provider you chose.
            </p>
          </div>
        </Card>
      </div>

      <Card title="Sources" action={<span className="dim">{sources.data?.sources.length ?? 0} connectors</span>}>
        {sources.isLoading ? <Loading rows={4} /> : (
          <>
            <table className="table">
              <thead><tr><th>Source</th><th>Tier</th><th>Jobs</th><th>Needs key</th><th>Enabled</th></tr></thead>
              <tbody>
                {(sources.data?.sources ?? []).map((source) => (
                  <tr key={source.id}>
                    <td>{source.label}</td>
                    <td>{source.tier}</td>
                    <td>{source.jobs}</td>
                    <td>{source.requires_key ? (source.has_credentials ? "key set" : "free key") : "no"}</td>
                    <td>
                      <label className="switch">
                        <input
                          type="checkbox"
                          checked={source.enabled}
                          onChange={(event) => toggle.mutate({ id: source.id, enabled: event.target.checked })}
                        />
                        {source.enabled ? "on" : "off"}
                      </label>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="dim" style={{ marginTop: 10 }}>{sources.data?.jobspy_notice}</p>
          </>
        )}
      </Card>

      <div className="grid cols-2">
        <Card title="Providers">
          {providers.isLoading ? <Loading rows={4} /> : (
            <div className="stack">
              <div className="row">
                <Badge tone="new">{providers.data?.mode} mode</Badge>
                <Badge>{providers.data?.privacy_mode}</Badge>
              </div>
              {Object.keys(providers.data?.configured_providers ?? {}).length === 0 ? (
                <Empty
                  title="No provider keys yet"
                  hint="Everything runs on the deterministic mock provider. Add a free key to .env for live models."
                />
              ) : (
                <table className="table">
                  <thead><tr><th>Provider</th><th>Key</th></tr></thead>
                  <tbody>
                    {Object.entries(providers.data?.configured_providers ?? {}).map(([provider, masked]) => (
                      <tr key={provider}><td>{provider}</td><td className="mono">{masked}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
              <div className="card-title" style={{ marginBottom: 0 }}>Task routing</div>
              <div className="stack">
                {Object.entries(providers.data?.tasks ?? {}).map(([task, chain]) => (
                  <div key={task} className="row" style={{ justifyContent: "space-between" }}>
                    <span className="dim">{task}</span>
                    <span className="mono">{chain.join(" → ")}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>

        <Card title="Notifications">
          <div className="stack">
            {CHANNELS.map((channel) => (
              <div key={channel} className="row" style={{ justifyContent: "space-between" }}>
                <span style={{ textTransform: "capitalize" }}>{channel}</span>
                <button className="btn sm" onClick={() => testChannel.mutate(channel)}>
                  Send test
                </button>
              </div>
            ))}
            <p className="dim">
              All optional. Configure the token in <code>.env</code>; the briefing is delivered to
              whichever channels you enable.
            </p>
          </div>
        </Card>
      </div>

      <Card
        title="Environment doctor"
        action={<Badge tone={doctor.data?.ok ? "target" : "ghost"}>{doctor.data?.ok ? "ready" : "check fixes"}</Badge>}
      >
        {doctor.isLoading ? <Loading rows={5} /> : (
          <table className="table">
            <thead><tr><th>Area</th><th>Status</th><th>Detail</th></tr></thead>
            <tbody>
              {(doctor.data?.checks ?? []).map((check) => (
                <tr key={check.area}>
                  <td>{check.area}</td>
                  <td><Badge tone={check.status === "ok" ? "target" : check.status === "fail" ? "scam" : check.status === "warn" ? "ghost" : undefined}>{check.status}</Badge></td>
                  <td className="dim">
                    {check.detail}
                    {check.fix && check.status !== "ok" && <div>→ {check.fix}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="Your data">
        <div className="row">
          <button className="btn" onClick={downloadExport}>⤓ Export everything (JSON)</button>
          <button
            className="btn danger"
            onClick={() => {
              if (window.confirm("Delete all jobs, hunts, artifacts and settings from this machine?")) {
                wipe.mutate();
              }
            }}
          >
            Delete everything
          </button>
        </div>
        <p className="dim" style={{ marginTop: 8 }}>
          Local-first: one click to take your data with you, one click to remove it.
        </p>
      </Card>
    </div>
  );
}
