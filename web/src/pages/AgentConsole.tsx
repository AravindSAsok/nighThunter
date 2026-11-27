import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, subscribeEvents, type AgentEvent } from "../api";
import { Badge, Card, Empty, Loading } from "../components/ui";
import { useUi } from "../store";

const STAGES = [
  "commander", "profile", "learner", "strategist", "scouts", "company_discovery",
  "normalizer", "triage", "ranker", "researcher", "tailor", "writer", "critic",
  "tracker", "analyst", "copilot", "night_shift", "summary",
];

const KIND_TONE: Record<string, string> = {
  error: "scam", budget: "ghost", reasoning: "new", tool_call: "reach",
};

export default function AgentConsole() {
  const client = useQueryClient();
  const toast = useUi((state) => state.toast);
  const hunts = useQuery({ queryKey: ["hunts"], queryFn: api.hunts, refetchInterval: 4000 });
  const agents = useQuery({ queryKey: ["agents"], queryFn: api.agents });
  const [huntId, setHuntId] = useState<number | null>(null);
  const [live, setLive] = useState<AgentEvent[]>([]);
  const [filter, setFilter] = useState("");

  const hunt = hunts.data?.find((item) => item.id === huntId) ?? hunts.data?.[0];
  const history = useQuery({
    queryKey: ["hunt-events", hunt?.id],
    queryFn: () => api.huntEvents(hunt!.id),
    enabled: Boolean(hunt?.id),
    refetchInterval: hunt?.status === "running" ? 2000 : false,
  });

  useEffect(() => {
    const unsubscribe = subscribeEvents((event) => {
      setLive((current) => [...current.slice(-400), event]);
    });
    return unsubscribe;
  }, []);

  const events = useMemo(() => {
    const stored = history.data ?? [];
    const merged = [...stored];
    for (const event of live) {
      if (hunt && event.hunt_id && event.hunt_id !== hunt.id) continue;
      if (event.id && stored.some((row) => row.id === event.id)) continue;
      merged.push(event);
    }
    return merged
      .filter((event) => !filter || event.agent === filter)
      .slice(-400);
  }, [history.data, live, filter, hunt]);

  const stagesDone = useMemo(() => {
    const done = new Set<string>();
    for (const event of events) {
      if (event.kind === "result") done.add(event.agent);
      if (event.agent === "commander" && event.message.includes("started")) done.add("commander");
    }
    return done;
  }, [events]);

  const control = useMutation({
    mutationFn: async (action: "pause" | "cancel") => {
      if (!hunt) return null;
      return action === "pause" ? api.pauseHunt(hunt.id) : api.cancelHunt(hunt.id);
    },
    onSuccess: (_, action) => {
      toast(action === "pause" ? "Hunt paused at the next checkpoint." : "Cancelling the hunt…");
      client.invalidateQueries();
    },
  });

  const currentAgent = events.filter((event) => event.kind === "started").slice(-1)[0]?.agent;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Agent console</h1>
          <p className="sub">Live timeline from the event bus — every agent, every step.</p>
        </div>
        <div className="row">
          <select
            className="select"
            style={{ width: 190 }}
            value={hunt?.id ?? ""}
            onChange={(event) => setHuntId(Number(event.target.value))}
          >
            {(hunts.data ?? []).map((item) => (
              <option key={item.id} value={item.id}>#{item.id} · {item.status} · {item.trigger}</option>
            ))}
          </select>
          <button className="btn" onClick={() => control.mutate("pause")} disabled={!hunt}>Pause</button>
          <button className="btn danger" onClick={() => control.mutate("cancel")} disabled={!hunt}>Cancel</button>
        </div>
      </div>

      <Card
        title="HuntGraph"
        action={hunt ? <Badge tone={hunt.status === "done" ? "target" : hunt.status === "failed" ? "scam" : "new"}>{hunt.status}</Badge> : undefined}
      >
        <div className="stage-track">
          {STAGES.map((stage) => (
            <span
              key={stage}
              className={`stage-pill ${stagesDone.has(stage) ? "done" : ""} ${currentAgent === stage ? "active" : ""}`}
            >
              {stage.replace("_", " ")}
            </span>
          ))}
        </div>
        {hunt?.summary && <p className="muted" style={{ marginTop: 12 }}>{hunt.summary}</p>}
      </Card>

      <div className="grid cols-2">
        <Card
          title={`Timeline (${events.length})`}
          action={
            <input
              className="input"
              style={{ width: 150 }}
              placeholder="filter agent"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
          }
        >
          {history.isLoading ? <Loading rows={6} /> : events.length === 0 ? (
            <Empty title="No events yet" hint="Start a hunt — the console fills up in real time." />
          ) : (
            <div className="timeline">
              {events.map((event, index) => (
                <div className="event" key={`${event.id ?? event.seq ?? index}-${index}`}>
                  <time>{event.at ? new Date(event.at).toLocaleTimeString() : "live"}</time>
                  <span className="agent">{event.agent}</span>
                  <span>
                    <Badge tone={KIND_TONE[event.kind]}>{event.kind}</Badge>{" "}
                    {event.message}
                  </span>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card title={`Agents (${agents.data?.length ?? 0})`}>
          {agents.isLoading ? <Loading rows={5} /> : (
            <div className="stack" style={{ maxHeight: "60vh", overflow: "auto" }}>
              {(agents.data ?? []).map((agent) => (
                <div key={agent.id} style={{ borderBottom: "1px solid var(--line-soft)", paddingBottom: 8 }}>
                  <div className="row" style={{ justifyContent: "space-between" }}>
                    <strong style={{ fontSize: 13.5 }}>{agent.label}</strong>
                    <Badge tone={stagesDone.has(agent.id) ? "target" : undefined}>
                      {stagesDone.has(agent.id) ? "ran" : "idle"}
                    </Badge>
                  </div>
                  <div className="dim">{agent.description}</div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
