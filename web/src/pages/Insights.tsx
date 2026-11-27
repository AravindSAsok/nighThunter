import { useQuery } from "@tanstack/react-query";
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip,
  XAxis, YAxis,
} from "recharts";
import { api } from "../api";
import { Badge, Card, Empty, Loading, Stat } from "../components/ui";

const COLORS = ["#22d3ee", "#818cf8", "#a78bfa", "#34d399", "#fbbf24", "#fb7185"];

export default function Insights() {
  const insights = useQuery({ queryKey: ["insights"], queryFn: api.insights });
  const data = insights.data;

  if (insights.isLoading) return <Loading rows={6} />;
  if (!data) return <Empty title="No data yet" hint="Run a hunt, then come back." />;

  const skills = data.skills.slice(0, 12);
  const funnel = Object.entries(data.funnel).map(([stage, count]) => ({ stage, count }));
  const buckets = Object.entries(data.buckets).map(([name, value]) => ({ name, value }));
  const salaryRows = Object.entries(data.salary_bands);

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Insights</h1>
          <p className="sub">What the market is asking for, and where your gaps are.</p>
        </div>
        <Badge tone="new">{data.jobs} jobs analysed</Badge>
      </div>

      <div className="grid cols-4">
        <Card><Stat value={data.jobs} label="Jobs stored" /></Card>
        <Card><Stat value={data.sources.length} label="Sources with yield" /></Card>
        <Card><Stat value={Object.values(data.feedback).reduce((a, b) => a + b, 0)} label="Feedback signals" /></Card>
        <Card><Stat value={Object.keys(data.learning).length ? "on" : "off"} label="Learner" note="taste model" /></Card>
      </div>

      <div className="grid cols-2">
        <Card title="Most demanded skills">
          {skills.length === 0 ? <Empty title="No skills extracted yet" /> : (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={skills} layout="vertical" margin={{ left: 30, right: 12 }}>
                <CartesianGrid stroke="var(--line-soft)" horizontal={false} />
                <XAxis type="number" stroke="var(--dim)" fontSize={11} />
                <YAxis type="category" dataKey="skill" width={120} stroke="var(--muted)" fontSize={11} />
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 10 }} />
                <Bar dataKey="count" fill="#22d3ee" radius={[0, 5, 5, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </Card>

        <Card title="Score buckets">
          {buckets.length === 0 ? <Empty title="No scores yet" /> : (
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie data={buckets} dataKey="value" nameKey="name" outerRadius={100} innerRadius={55} label>
                  {buckets.map((entry, index) => (
                    <Cell key={entry.name} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 10 }} />
              </PieChart>
            </ResponsiveContainer>
          )}
        </Card>
      </div>

      <div className="grid cols-2">
        <Card title="Salary bands (per currency)">
          {salaryRows.length === 0 ? <Empty title="No salary data" hint="Many postings hide pay; confidence drops when they do." /> : (
            <table className="table">
              <thead><tr><th>Currency</th><th>Min</th><th>Median</th><th>Max</th><th>N</th></tr></thead>
              <tbody>
                {salaryRows.map(([currency, band]) => (
                  <tr key={currency}>
                    <td>{currency}</td>
                    <td>{Math.round(band.min).toLocaleString()}</td>
                    <td>{Math.round(band.median).toLocaleString()}</td>
                    <td>{Math.round(band.max).toLocaleString()}</td>
                    <td>{band.n}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card title="Application funnel">
          {funnel.length === 0 ? <Empty title="Nothing applied yet" /> : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={funnel}>
                <CartesianGrid stroke="var(--line-soft)" vertical={false} />
                <XAxis dataKey="stage" stroke="var(--dim)" fontSize={11} />
                <YAxis stroke="var(--dim)" fontSize={11} allowDecimals={false} />
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 10 }} />
                <Bar dataKey="count" fill="#a78bfa" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </Card>
      </div>

      <Card title="Source yield">
        {data.sources.length === 0 ? <Empty title="No sources yet" /> : (
          <table className="table">
            <thead><tr><th>Source</th><th>Jobs</th><th>Share</th></tr></thead>
            <tbody>
              {data.sources.map((source) => (
                <tr key={source.source}>
                  <td>{source.source}</td>
                  <td>{source.jobs}</td>
                  <td>{data.jobs ? Math.round((source.jobs / data.jobs) * 100) : 0}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card title="Recent hunts">
        {data.hunts.length === 0 ? <Empty title="No runs yet" /> : (
          <div className="stack">
            {data.hunts.map((hunt) => (
              <div key={hunt.id} className="row" style={{ justifyContent: "space-between" }}>
                <span className="dim">#{hunt.id} · {hunt.status} · {hunt.jobs_found} jobs</span>
                <span style={{ fontSize: 13 }}>{hunt.summary}</span>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
