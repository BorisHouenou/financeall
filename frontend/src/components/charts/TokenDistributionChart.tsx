"use client";

import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { formatXOF, formatPercent } from "@/lib/utils/currency";

interface DistributionEntry {
  name: string;
  value: number;
  color?: string;
}

interface TokenDistributionChartProps {
  data: DistributionEntry[];
  height?: number;
  showLegend?: boolean;
}

const DEFAULT_COLORS = [
  "#008751", // benin green
  "#FCD116", // benin yellow
  "#3b82f6", // blue
  "#8b5cf6", // purple
  "#f97316", // orange
  "#06b6d4", // cyan
  "#ec4899", // pink
];

function CustomTooltip({ active, payload }: {
  active?: boolean;
  payload?: Array<{ name: string; value: number; payload: { percent?: number } }>;
}) {
  if (active && payload && payload.length) {
    const item = payload[0];
    if (!item) return null;
    return (
      <div className="rounded-lg border border-border bg-card p-3 shadow-lg">
        <p className="text-xs font-medium text-foreground mb-1">{item.name}</p>
        <p className="text-sm text-muted-foreground">{formatXOF(item.value)}</p>
        {item.payload.percent !== undefined && (
          <p className="text-xs text-primary mt-1">{formatPercent(item.payload.percent * 100)}</p>
        )}
      </div>
    );
  }
  return null;
}

export function TokenDistributionChart({
  data,
  height = 300,
  showLegend = true,
}: TokenDistributionChartProps) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <PieChart>
        <Pie
          data={data}
          cx="50%"
          cy="50%"
          innerRadius="55%"
          outerRadius="75%"
          paddingAngle={2}
          dataKey="value"
        >
          {data.map((entry, index) => (
            <Cell
              key={`cell-${index}`}
              fill={entry.color ?? DEFAULT_COLORS[index % DEFAULT_COLORS.length]}
              stroke="transparent"
            />
          ))}
        </Pie>
        <Tooltip content={<CustomTooltip />} />
        {showLegend && (
          <Legend
            formatter={(value: string) => (
              <span style={{ color: "hsl(215 20% 65%)", fontSize: 12 }}>{value}</span>
            )}
          />
        )}
      </PieChart>
    </ResponsiveContainer>
  );
}
