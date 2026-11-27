import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, Card, Empty, Loading } from "../components/ui";
import { useUi } from "../store";

const STAGES = ["saved", "preparing", "applied", "screening", "interview", "offer", "closed"];

export default function Pipeline() {
  const client = useQueryClient();
  const toast = useUi((state) => state.toast);
  const pipeline = useQuery({ queryKey: ["pipeline"], queryFn: api.pipeline });
  const [dragging, setDragging] = useState<number | null>(null);
  const [over, setOver] = useState<string | null>(null);

  const move = useMutation({
    mutationFn: ({ id, stage }: { id: number; stage: string }) => api.moveApplication(id, stage),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["pipeline"] });
    },
    onError: (error: Error) => toast(`Could not move: ${error.message}`),
  });

  const downloadIcs = async () => {
    const data = await api.pipelineIcs();
    const blob = new Blob([data.ics], { type: "text/calendar" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "nighthunter-followups.ics";
    link.click();
    URL.revokeObjectURL(url);
    toast(`${data.count} follow-ups exported to your calendar.`);
  };

  const columns = pipeline.data?.columns ?? {};
  const total = Object.values(columns).flat().length;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Pipeline</h1>
          <p className="sub">{total} applications · drag a card to move it</p>
        </div>
        <div className="row">
          <button className="btn" onClick={downloadIcs}>⤓ Export .ics</button>
        </div>
      </div>

      {pipeline.isLoading ? <Loading rows={4} /> : total === 0 ? (
        <Empty
          title="Nothing in the pipeline"
          hint="After a hunt the Tracker stages your best matches here automatically."
        />
      ) : (
        <div className="kanban">
          {STAGES.map((stage) => {
            const cards = columns[stage] ?? [];
            return (
              <div
                key={stage}
                className={`column ${over === stage ? "over" : ""}`}
                onDragOver={(event) => {
                  event.preventDefault();
                  setOver(stage);
                }}
                onDragLeave={() => setOver((value) => (value === stage ? null : value))}
                onDrop={() => {
                  if (dragging) move.mutate({ id: dragging, stage });
                  setDragging(null);
                  setOver(null);
                }}
              >
                <h3>{stage} · {cards.length}</h3>
                {cards.map((card) => (
                  <div
                    key={card.id}
                    className="app-card"
                    draggable
                    onDragStart={() => setDragging(card.id)}
                    onDragEnd={() => setDragging(null)}
                  >
                    <div style={{ fontWeight: 600 }}>{card.title}</div>
                    <div className="co">{card.company}</div>
                    {card.next_action_at && (
                      <div style={{ marginTop: 6 }}>
                        <Badge tone="new">
                          follow up {new Date(card.next_action_at).toLocaleDateString()}
                        </Badge>
                      </div>
                    )}
                  </div>
                ))}
                {cards.length === 0 && <div className="dim">Drop here</div>}
              </div>
            );
          })}
        </div>
      )}

      <Card title="How the tracker helps">
        <div className="grid cols-3">
          <p className="muted" style={{ fontSize: 13.5 }}>
            Stale applications surface after ten days in <strong>applied</strong>, so nothing
            silently dies.
          </p>
          <p className="muted" style={{ fontSize: 13.5 }}>
            Follow-ups are scheduled two days after you add a job, and exported as calendar events.
          </p>
          <p className="muted" style={{ fontSize: 13.5 }}>
            Contacts and notes live on each application; NightHunter never messages a recruiter for you.
          </p>
        </div>
      </Card>
    </div>
  );
}
