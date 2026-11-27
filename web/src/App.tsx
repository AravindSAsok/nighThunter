import { useEffect, useMemo, useState } from "react";
import { NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { useUi } from "./store";
import Onboarding from "./pages/Onboarding";
import MissionControl from "./pages/MissionControl";
import JobBoard from "./pages/JobBoard";
import AgentConsole from "./pages/AgentConsole";
import Studio from "./pages/Studio";
import Pipeline from "./pages/Pipeline";
import Copilot from "./pages/Copilot";
import Insights from "./pages/Insights";
import Settings from "./pages/Settings";

const NAV = [
  { to: "/", label: "Mission Control", icon: "◎" },
  { to: "/jobs", label: "Job Board", icon: "▤" },
  { to: "/agents", label: "Agent Console", icon: "◈" },
  { to: "/studio", label: "Application Studio", icon: "✎" },
  { to: "/pipeline", label: "Pipeline", icon: "▦" },
  { to: "/copilot", label: "Copilot", icon: "✦" },
  { to: "/insights", label: "Insights", icon: "◔" },
  { to: "/settings", label: "Settings", icon: "⚙" },
  { to: "/onboarding", label: "Profile", icon: "☾" },
];

function CommandPalette() {
  const open = useUi((state) => state.paletteOpen);
  const setPalette = useUi((state) => state.setPalette);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const navigate = useNavigate();
  const items = useMemo(
    () => NAV.filter((item) => item.label.toLowerCase().includes(query.toLowerCase())),
    [query],
  );

  useEffect(() => {
    if (!open) {
      setQuery("");
      setIndex(0);
    }
  }, [open]);

  if (!open) return null;
  const go = (to: string) => {
    navigate(to);
    setPalette(false);
  };
  return (
    <div className="overlay" onClick={() => setPalette(false)} role="presentation">
      <div className="palette" onClick={(event) => event.stopPropagation()} role="dialog" aria-label="Command palette">
        <input
          autoFocus
          value={query}
          placeholder="Jump to…"
          aria-label="Command palette search"
          onChange={(event) => {
            setQuery(event.target.value);
            setIndex(0);
          }}
          onKeyDown={(event) => {
            if (event.key === "Escape") setPalette(false);
            if (event.key === "ArrowDown") {
              event.preventDefault();
              setIndex((value) => Math.min(items.length - 1, value + 1));
            }
            if (event.key === "ArrowUp") {
              event.preventDefault();
              setIndex((value) => Math.max(0, value - 1));
            }
            if (event.key === "Enter" && items[index]) go(items[index].to);
          }}
        />
        <ul>
          {items.map((item, position) => (
            <li
              key={item.to}
              className={position === index ? "hl" : ""}
              onMouseEnter={() => setIndex(position)}
              onClick={() => go(item.to)}
            >
              <span>{item.icon} {item.label}</span>
              <span className="hint">go</span>
            </li>
          ))}
          {items.length === 0 && <li className="hint">No matches</li>}
        </ul>
      </div>
    </div>
  );
}

function Toasts() {
  const toasts = useUi((state) => state.toasts);
  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((toast) => (
        <div className="toast" key={toast.id}>{toast.text}</div>
      ))}
    </div>
  );
}

export default function App() {
  const location = useLocation();
  const theme = useUi((state) => state.theme);
  const toggleTheme = useUi((state) => state.toggleTheme);
  const setPalette = useUi((state) => state.setPalette);
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 30_000 });

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setPalette]);

  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">NH</div>
          <div>
            <div className="brand-name">NightHunter</div>
            <div className="brand-tag">You sleep. It hunts.</div>
          </div>
        </div>
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
          >
            <span className="nav-icon" aria-hidden="true">{item.icon}</span>
            {item.label}
          </NavLink>
        ))}
        <div className="sidebar-footer">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <span className={`badge ${health.data ? "target" : "ghost"}`}>
              {health.data ? `${health.data.mode} mode` : "offline"}
            </span>
            <button className="btn sm ghost" onClick={toggleTheme} aria-label="Toggle theme">
              {theme === "dark" ? "☀" : "☾"}
            </button>
          </div>
          <button className="btn sm ghost" onClick={() => setPalette(true)}>
            ⌘K <span className="dim">commands</span>
          </button>
        </div>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<MissionControl />} />
          <Route path="/jobs" element={<JobBoard />} />
          <Route path="/agents" element={<AgentConsole />} />
          <Route path="/studio" element={<Studio />} />
          <Route path="/pipeline" element={<Pipeline />} />
          <Route path="/copilot" element={<Copilot />} />
          <Route path="/insights" element={<Insights />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/onboarding" element={<Onboarding />} />
          <Route path="*" element={<MissionControl />} />
        </Routes>
      </main>
      <CommandPalette />
      <Toasts />
    </div>
  );
}
