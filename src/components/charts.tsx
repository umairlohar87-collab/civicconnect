"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const PALETTE = ["#1d4ed8", "#0d9488", "#d97706", "#7c3aed", "#db2777", "#059669", "#64748b", "#dc2626", "#0891b2"];

const STATUS_HEX: Record<string, string> = {
  SUBMITTED: "#94a3b8",
  UNDER_REVIEW: "#3b82f6",
  NEEDS_INFO: "#f59e0b",
  REJECTED: "#ef4444",
  ASSIGNED: "#6366f1",
  IN_PROGRESS: "#8b5cf6",
  RESOLVED: "#14b8a6",
  CLOSED: "#10b981",
  REOPENED: "#f97316",
};

type Datum = { name: string; value: number };

export function HBarChart({ data, color = "#1d4ed8", height }: { data: Datum[]; color?: string; height?: number }) {
  if (data.length === 0) return <NoData />;
  const h = height ?? Math.max(160, data.length * 34 + 30);
  return (
    <ResponsiveContainer width="100%" height={h}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24, top: 4, bottom: 4 }}>
        <CartesianGrid horizontal={false} stroke="#e2e8f0" />
        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
        <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 11, fill: "#334155" }} />
        <Tooltip cursor={{ fill: "#f1f5f9" }} />
        <Bar dataKey="value" name="Complaints" fill={color} radius={[0, 4, 4, 0]} barSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function StatusDonut({ data }: { data: { name: string; status: string; value: number }[] }) {
  const nonZero = data.filter((d) => d.value > 0);
  if (nonZero.length === 0) return <NoData />;
  return (
    <ResponsiveContainer width="100%" height={260}>
      <PieChart>
        <Pie data={nonZero} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={2}>
          {nonZero.map((d) => (
            <Cell key={d.status} fill={STATUS_HEX[d.status] ?? "#64748b"} />
          ))}
        </Pie>
        <Tooltip />
        <Legend wrapperStyle={{ fontSize: 11 }} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function SimplePie({ data }: { data: Datum[] }) {
  if (data.length === 0) return <NoData />;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" outerRadius={85}>
          {data.map((d, i) => (
            <Cell key={d.name} fill={PALETTE[i % PALETTE.length]} />
          ))}
        </Pie>
        <Tooltip />
        <Legend wrapperStyle={{ fontSize: 11 }} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function TrendChart({ data }: { data: { label: string; received: number; closed: number }[] }) {
  if (data.length === 0) return <NoData />;
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ left: -10, right: 16, top: 8, bottom: 4 }}>
        <CartesianGrid stroke="#e2e8f0" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
        <Tooltip />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Line type="monotone" dataKey="received" name="Received" stroke="#1d4ed8" strokeWidth={2} dot={{ r: 3 }} />
        <Line type="monotone" dataKey="closed" name="Closed" stroke="#10b981" strokeWidth={2} dot={{ r: 3 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function WorkloadChart({ data }: { data: { name: string; active: number; completed: number }[] }) {
  if (data.length === 0) return <NoData />;
  return (
    <ResponsiveContainer width="100%" height={Math.max(180, data.length * 34 + 40)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }}>
        <CartesianGrid horizontal={false} stroke="#e2e8f0" />
        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
        <YAxis type="category" dataKey="name" width={140} tick={{ fontSize: 11, fill: "#334155" }} />
        <Tooltip cursor={{ fill: "#f1f5f9" }} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Bar dataKey="active" name="Active tasks" stackId="a" fill="#6366f1" barSize={18} />
        <Bar dataKey="completed" name="Closed in period" stackId="a" fill="#10b981" radius={[0, 4, 4, 0]} barSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}

function NoData() {
  return <p className="py-10 text-center text-sm text-slate-500">No data for the selected filters.</p>;
}
