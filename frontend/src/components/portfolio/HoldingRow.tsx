"use client";

import { TrendingUp, TrendingDown } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { formatXOF, formatPercent, formatTokens } from "@/lib/utils/currency";
import { cn } from "@/lib/utils/cn";
import type { Holding } from "@/types/api";

interface HoldingRowProps {
  holding: Holding;
  onSelect?: (holding: Holding) => void;
}

export function HoldingRow({ holding, onSelect }: HoldingRowProps) {
  const isPositive = holding.unrealizedPnlXof >= 0;

  return (
    <tr
      className={cn(
        "border-b border-border/50 transition-colors",
        onSelect ? "cursor-pointer hover:bg-muted/30" : ""
      )}
      onClick={() => onSelect?.(holding)}
    >
      {/* Asset */}
      <td className="py-3 pr-4">
        <div className="flex items-center gap-3">
          <div
            className={cn(
              "h-9 w-9 rounded-lg flex items-center justify-center text-xs font-bold",
              holding.assetType === "property"
                ? "bg-benin-green/20 text-benin-green"
                : "bg-blue-500/20 text-blue-400"
            )}
          >
            {holding.tokenSymbol.slice(0, 3)}
          </div>
          <div>
            <p className="text-sm font-medium text-foreground line-clamp-1">{holding.assetName}</p>
            <p className="text-xs text-muted-foreground">{holding.tokenSymbol}</p>
          </div>
        </div>
      </td>

      {/* Type */}
      <td className="py-3 pr-4 hidden sm:table-cell">
        <Badge variant={holding.assetType === "property" ? "success" : "info"} className="text-xs">
          {holding.assetType === "property" ? "Immobilier" : "Obligation"}
        </Badge>
      </td>

      {/* Quantity */}
      <td className="py-3 pr-4 text-right">
        <span className="text-sm font-mono text-foreground">{formatTokens(holding.quantity)}</span>
      </td>

      {/* Avg cost */}
      <td className="py-3 pr-4 text-right hidden md:table-cell">
        <span className="text-sm text-muted-foreground">{formatXOF(holding.averageCostXof)}</span>
      </td>

      {/* Current price */}
      <td className="py-3 pr-4 text-right hidden md:table-cell">
        <span className="text-sm text-foreground">{formatXOF(holding.currentPriceXof)}</span>
      </td>

      {/* Current value */}
      <td className="py-3 pr-4 text-right">
        <span className="text-sm font-semibold text-foreground">
          {formatXOF(holding.currentValueXof)}
        </span>
      </td>

      {/* P&L */}
      <td className="py-3 text-right">
        <div className="flex items-center justify-end gap-1">
          {isPositive ? (
            <TrendingUp className="h-3 w-3 text-benin-green" />
          ) : (
            <TrendingDown className="h-3 w-3 text-destructive" />
          )}
          <div>
            <p
              className={cn(
                "text-xs font-medium",
                isPositive ? "text-benin-green" : "text-destructive"
              )}
            >
              {isPositive ? "+" : ""}
              {formatXOF(holding.unrealizedPnlXof)}
            </p>
            <p
              className={cn(
                "text-xs",
                isPositive ? "text-benin-green/70" : "text-destructive/70"
              )}
            >
              {isPositive ? "+" : ""}
              {formatPercent(holding.unrealizedPnlPercent)}
            </p>
          </div>
        </div>
      </td>
    </tr>
  );
}
