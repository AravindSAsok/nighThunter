import type { ReactNode } from "react";

export function money(salary: {
  min: number | null;
  max: number | null;
  currency: string | null;
  period: string | null;
}): string {
  const { min, max, currency, period } = salary;
  if (!min && !max) return "Not disclosed";
  const unit = currency === "INR" ? "₹" : currency === "USD" ? "$" : currency === "EUR" ? "€" : (currency ?? "");
  const fmt = (value: number) => {
    if (period === "year" && value >= 100000) return `${(value / 100000).toFixed(1)}L`;
    if (period === "year" && value >= 1000) return `${Math.round(value / 1000)}k`;
    return String(Math.round(value));
  };
  const range = min && max ? `${fmt(min)}–${fmt(max)}` : fmt((min ?? max) as number);
  const suffix = period === "year" ? "/yr" : period === "month" ? "/mo" : period === "hour" ? "/hr" : "";
  return `${unit}${range}${suffix}`;
}

export function timeAgo(iso: string): string {
  if (!iso) return "—";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "—";
  const minutes = Math.round((Date.now() - then) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days}d ago`;
}

export function ScoreRing({ score, bucket }: { score: number; bucket: string }) {
  const color = bucket === "reach" ? "var(--violet)" : bucket === "safety" ? "var(--cyan)" : "var(--green)";
  const value = Math.max(0, Math.min(100, score));
  return (
    <div
      className="ring"
      style={{
        background: `conic-gradient(${color} ${value * 3.6}deg, var(--line) 0deg)`,
        color: "var(--text)",
      }}
      title={`${value.toFixed(1)} / 100 — ${bucket}`}
    >
      <span
        style={{
          width: 34, height: 34, borderRadius: "50%", background: "var(--panel)",
          display: "grid", placeItems: "center", fontSize: 11.5,
        }}
      >
        {Math.round(value)}
      </span>
      <span className="sr-only">{value.toFixed(1)} out of 100, {bucket}</span>
    </div>
  );
}

export function Badge({ tone, children }: { tone?: string; children: ReactNode }) {
  return <span className={`badge ${tone ?? ""}`}>{children}</span>;
}

export function Stat({ value, label, note }: { value: ReactNode; label: string; note?: string }) {
  return (
    <div className="stat">
      <span className="stat-value">{value}</span>
      <span className="stat-label">{label}</span>
      {note && <span className="stat-note">{note}</span>}
    </div>
  );
}

export function Card({ title, children, action }: { title?: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="card">
      {(title || action) && (
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
          {title && <span className="card-title" style={{ marginBottom: 0 }}>{title}</span>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Empty({ title, hint, children }: { title: string; hint?: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <div style={{ fontWeight: 600, color: "var(--text)", marginBottom: 4 }}>{title}</div>
      {hint && <div style={{ fontSize: 12.5 }}>{hint}</div>}
      {children && <div style={{ marginTop: 12 }}>{children}</div>}
    </div>
  );
}

export function Loading({ rows = 3 }: { rows?: number }) {
  return (
    <div className="stack">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="skeleton" style={{ width: `${90 - index * 12}%` }} />
      ))}
    </div>
  );
}

export function Bullets({ items, empty = "none" }: { items: string[]; empty?: string }) {
  if (!items?.length) return <span className="dim">{empty}</span>;
  return (
    <ul className="reason" style={{ margin: 0, paddingLeft: 0 }}>
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  );
}
