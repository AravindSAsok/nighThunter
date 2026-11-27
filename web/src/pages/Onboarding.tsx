import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, emptyPrefs, type Preferences } from "../api";
import { Badge, Card } from "../components/ui";
import { useUi } from "../store";

const ROLE_SUGGESTIONS = ["Senior AI Engineer", "LLM Engineer", "Backend Engineer", "MLOps Engineer", "Data Engineer", "Engineering Manager"];
const LOCATION_SUGGESTIONS = ["Remote - India", "Bengaluru", "Hyderabad", "Pune", "Remote - APAC", "Remote - Worldwide"];
const SKILL_SUGGESTIONS = ["Python", "LLM", "RAG", "FastAPI", "Kubernetes", "TypeScript", "PyTorch", "AWS"];
const SENIORITY = ["junior", "mid", "senior", "staff", "lead", "principal"];

function toggle(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
}

export default function Onboarding() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const toast = useUi((state) => state.toast);
  const profile = useQuery({ queryKey: ["profile"], queryFn: api.profile });
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const [prefs, setPrefs] = useState<Preferences>(emptyPrefs);
  const [resumeName, setResumeName] = useState("");
  const [jsonResume, setJsonResume] = useState<Record<string, unknown> | null>(null);
  const [privacy, setPrivacy] = useState("balanced");

  const filled = prefs.roles.length + prefs.locations.length + prefs.must_have_skills.length > 0;

  const upload = useMutation({
    mutationFn: (file: File) => api.uploadResume(file),
    onSuccess: (data) => {
      toast(`Parsed ${data.format} résumé — profile enriched.`);
      client.invalidateQueries({ queryKey: ["profile"] });
    },
    onError: (error: Error) => toast(`Upload failed: ${error.message}`),
  });

  const save = useMutation({
    mutationFn: () =>
      api.saveProfile({ prefs, json_resume: jsonResume }),
    onSuccess: (data) => {
      toast(`Saved — running in mode ${data.mode}.`);
      client.invalidateQueries({ queryKey: ["profile"] });
      navigate("/");
    },
    onError: (error: Error) => toast(`Could not save: ${error.message}`),
  });

  const mode = jsonResume || profile.data?.json_resume ? (filled ? "A" : "B") : filled ? "C" : "D";
  const detected = profile.data?.profile as { skills?: Array<{ name?: string }>; seniority?: string } | undefined;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Your profile</h1>
          <p className="sub">
            Everything is optional. NightHunter works with a résumé, with preferences, with both —
            or with neither, in discovery mode.
          </p>
        </div>
        <Badge tone="new">mode {mode}</Badge>
      </div>

      <div className="grid cols-2">
        <Card title="Résumé (optional)">
          <div className="stack">
            <label
              className="empty"
              style={{ cursor: "pointer", display: "block" }}
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault();
                const file = event.dataTransfer.files[0];
                if (file) {
                  setResumeName(file.name);
                  upload.mutate(file);
                }
              }}
            >
              <input
                type="file"
                accept=".pdf,.docx,.txt,.md,.json"
                style={{ display: "none" }}
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) {
                    setResumeName(file.name);
                    upload.mutate(file);
                  }
                }}
              />
              <div style={{ fontWeight: 600, color: "var(--text)" }}>
                {upload.isPending ? "Parsing…" : resumeName || "Drop a résumé or click to choose"}
              </div>
              <div className="dim" style={{ marginTop: 4 }}>PDF, DOCX, TXT, MD or JSON Resume</div>
            </label>
            <div className="row">
              <button
                className="btn sm"
                onClick={() => {
                  setJsonResume(null);
                  setPrefs((value) => ({ ...value, roles: value.roles.length ? value.roles : ["Senior AI Engineer"] }));
                }}
              >
                Skip — I'll tell you instead
              </button>
              {profile.data?.resumes?.length ? (
                <span className="dim">
                  base: {profile.data.resumes.find((item) => item.is_base)?.label ?? "none"}
                </span>
              ) : null}
            </div>
            {detected?.skills?.length ? (
              <div className="row">
                {detected.skills.slice(0, 10).map((skill, index) => (
                  <Badge key={index}>{skill.name ?? String(skill)}</Badge>
                ))}
                {detected.seniority && <Badge tone="target">{detected.seniority}</Badge>}
              </div>
            ) : null}
          </div>
        </Card>

        <Card title="Preferences">
          <div className="stack">
            <div className="field">
              <span>Target roles</span>
              <div className="row">
                {ROLE_SUGGESTIONS.map((role) => (
                  <button
                    key={role}
                    className={`chip ${prefs.roles.includes(role) ? "on" : ""}`}
                    onClick={() => setPrefs((value) => ({ ...value, roles: toggle(value.roles, role) }))}
                  >
                    {role}
                  </button>
                ))}
              </div>
            </div>
            <div className="field">
              <span>Locations</span>
              <div className="row">
                {LOCATION_SUGGESTIONS.map((location) => (
                  <button
                    key={location}
                    className={`chip ${prefs.locations.includes(location) ? "on" : ""}`}
                    onClick={() => setPrefs((value) => ({ ...value, locations: toggle(value.locations, location) }))}
                  >
                    {location}
                  </button>
                ))}
              </div>
            </div>
            <div className="field">
              <span>Must-have skills</span>
              <div className="row">
                {SKILL_SUGGESTIONS.map((skill) => (
                  <button
                    key={skill}
                    className={`chip ${prefs.must_have_skills.includes(skill) ? "on" : ""}`}
                    onClick={() => setPrefs((value) => ({ ...value, must_have_skills: toggle(value.must_have_skills, skill) }))}
                  >
                    {skill}
                  </button>
                ))}
              </div>
            </div>
            <div className="field">
              <span>Seniority</span>
              <div className="row">
                {SENIORITY.map((level) => (
                  <button
                    key={level}
                    className={`chip ${prefs.seniority.includes(level) ? "on" : ""}`}
                    onClick={() => setPrefs((value) => ({ ...value, seniority: toggle(value.seniority, level) }))}
                  >
                    {level}
                  </button>
                ))}
              </div>
            </div>
            <div className="row">
              <label className="field" style={{ flex: 1 }}>
                <span>Salary floor</span>
                <input
                  className="input"
                  type="number"
                  value={prefs.salary_floor || ""}
                  onChange={(event) => setPrefs((value) => ({ ...value, salary_floor: Number(event.target.value) }))}
                />
              </label>
              <label className="field" style={{ width: 110 }}>
                <span>Currency</span>
                <select
                  className="select"
                  value={prefs.salary_currency}
                  onChange={(event) => setPrefs((value) => ({ ...value, salary_currency: event.target.value }))}
                >
                  {["INR", "USD", "EUR", "GBP", "AED", "SGD"].map((currency) => (
                    <option key={currency}>{currency}</option>
                  ))}
                </select>
              </label>
              <label className="field" style={{ width: 130 }}>
                <span>Posted within</span>
                <select
                  className="select"
                  value={prefs.posted_within_days}
                  onChange={(event) => setPrefs((value) => ({ ...value, posted_within_days: Number(event.target.value) }))}
                >
                  {[7, 14, 30, 90].map((days) => <option key={days} value={days}>{days} days</option>)}
                </select>
              </label>
            </div>
            <div className="row">
              {["remote", "hybrid", "onsite"].map((mode) => (
                <button
                  key={mode}
                  className={`chip ${prefs.work_modes.includes(mode) ? "on" : ""}`}
                  onClick={() => setPrefs((value) => ({ ...value, work_modes: toggle(value.work_modes, mode) }))}
                >
                  {mode}
                </button>
              ))}
            </div>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <label className="field" style={{ width: 180 }}>
                <span>Privacy mode</span>
                <select className="select" value={privacy} onChange={(event) => setPrivacy(event.target.value)}>
                  <option value="strict">strict</option>
                  <option value="balanced">balanced</option>
                  <option value="local-only">local-only</option>
                </select>
              </label>
              <button className="btn primary" onClick={() => save.mutate()} disabled={save.isPending}>
                {save.isPending ? <span className="spinner" /> : null} Save profile
              </button>
            </div>
          </div>
        </Card>
      </div>

      <Card title="Status">
        <div className="grid cols-3">
          <div className="stack">
            <span className="dim">Sources</span>
            <div className="row">
              {sources.data?.sources.slice(0, 8).map((source) => (
                <Badge key={source.id} tone={source.enabled ? "target" : undefined}>
                  {source.label}
                </Badge>
              ))}
            </div>
          </div>
          <div className="stack">
            <span className="dim">Providers</span>
            <p className="muted" style={{ fontSize: 13 }}>
              Demo mode uses a deterministic mock provider, so every agent works with zero keys.
              Add a free key in <code>.env</code> for real model output.
            </p>
          </div>
          <div className="stack">
            <span className="dim">Demo</span>
            <button
              className="btn"
              onClick={async () => {
                await api.startDemo();
                toast("Demo hunt started.");
                navigate("/agents");
              }}
            >
              Run the demo hunt
            </button>
          </div>
        </div>
      </Card>
    </div>
  );
}
