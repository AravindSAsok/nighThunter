import { useEffect, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Badge, Card } from "../components/ui";
import { useUi } from "../store";

interface Message {
  role: "user" | "bot";
  text: string;
  tools?: string[];
}

const SUGGESTIONS = [
  "Show me the top matches",
  "Why is #1 above #2?",
  "Prep me for tomorrow",
  "What is in my briefing?",
  "Tailor my résumé",
];

export default function Copilot() {
  const toast = useUi((state) => state.toast);
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "bot",
      text:
        "I can see your jobs, scores, briefings and pipeline. Ask for matches, a ranking " +
        "explanation, interview prep or a briefing summary. I never send anything for you.",
    },
  ]);
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  const ask = useMutation({
    mutationFn: (message: string) => api.copilot(message),
    onSuccess: (data) => {
      setMessages((current) => [
        ...current,
        { role: "bot", text: data.answer, tools: data.tool_calls },
      ]);
    },
    onError: (error: Error) => toast(`Copilot error: ${error.message}`),
  });

  const send = (text: string) => {
    const message = text.trim();
    if (!message || ask.isPending) return;
    setMessages((current) => [...current, { role: "user", text: message }]);
    setDraft("");
    ask.mutate(message);
  };

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, ask.isPending]);

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Copilot</h1>
          <p className="sub">Chat over your whole hunt — with every tool call visible.</p>
        </div>
        <Badge tone="new">tool-calling</Badge>
      </div>

      <Card>
        <div className="chat" style={{ minHeight: "40vh" }}>
          {messages.map((message, index) => (
            <div key={index} className={`msg ${message.role}`}>
              {message.text}
              {message.tools && message.tools.length > 0 && (
                <div className="tools">tools: {message.tools.join(" · ")}</div>
              )}
            </div>
          ))}
          {ask.isPending && (
            <div className="msg bot">
              <span className="spinner" /> thinking…
            </div>
          )}
          <div ref={endRef} />
        </div>

        <div className="row" style={{ marginTop: 14 }}>
          {SUGGESTIONS.map((suggestion) => (
            <button key={suggestion} className="chip" onClick={() => send(suggestion)}>
              {suggestion}
            </button>
          ))}
        </div>

        <div className="row" style={{ marginTop: 12 }}>
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="Ask anything about your hunt…"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") send(draft);
            }}
            aria-label="Message the copilot"
          />
          <button className="btn primary" onClick={() => send(draft)} disabled={ask.isPending}>
            Send
          </button>
        </div>
        <p className="dim" style={{ marginTop: 8 }}>
          Outward actions (sending, applying) always need your confirmation —{" "}
          <Link to="/jobs">open a job</Link> to apply yourself.
        </p>
      </Card>
    </div>
  );
}
