"use client";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import type { DividendRecord } from "@/types/api";
import { formatXOF } from "@/lib/utils/currency";
import { formatDate } from "@/lib/utils/dates";

interface DividendChartProps {
  dividends: DividendRecord[];
  height?: number;
}

function CustomTooltip({ active, payload, label }: {
  active?: boolean;
  payload?: Array<{ value: number }>;
  label?: string;
}) {
  if (active && payload && payload.length) {
    return (
      <div className="rounded-lg border border-border bg-card p-3 shadow-lg">
        <p className="text-xs text-muted-foreground mb-1">{label}</p>
        <p className="text-sm font-semibold text-benin-yellow">
          {formatXOF(payload[0]?.value ?? 0)}
        </p>
      </div>
    );
  }
  return null;
}

export function DividendChart({ dividends, height = 200 }: DividendChartProps) {
  // Group dividends by month
  const grouped: Record<string, number> = {};
  dividends.forEach((d) => {
    const month = d.paymentDate.slice(0, 7); // "YYYY-MM"
    grouped[month] = (grouped[month] ?? 0) + d.amountXof;
  });

  const chartData = Object.entries(grouped)
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-12) // last 12 months
    .map(([month, amount]) => ({
      month: formatDate(`${month}-01`),
      amount,
    }));

  if (chartData.length === 0) {
    return (
      <div className="flex h-[200px] items-center justify-center text-sm text-muted-foreground">
        Aucun dividende reçu
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={chartData} margin={{ top: 5, right: 10, left: 10, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="hsl(217 33% 25%)" strokeOpacity={0.5} />
        <XAxis
          dataKey="month"
          tick={{ fill: "hsl(215 20% 65%)", fontSize: 11 }}
          tickLine={false}
          axisLine={false}
        />
        <YAxis
          tickFormatter={(val: number) => {
            if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M`;
            if (val >= 1_000) return `${(val / 1_000).toFixed(0)}K`;
            return String(val);
          }}
          tick={{ fill: "hsl(215 20% 65%)", fontSize: 11 }}
          tickLine={false}
          axisLine={false}
          width={55}
        />
        <Tooltip content={<CustomTooltip />} />
        <Bar dataKey="amount" fill="#FCD116" radius={[4, 4, 0, 0]} maxBarSize={40} />
      </BarChart>
    </ResponsiveContainer>
  );
}
