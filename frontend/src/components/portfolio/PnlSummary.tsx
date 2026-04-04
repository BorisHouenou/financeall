"use client";

import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { formatXOF, formatPercent } from "@/lib/utils/currency";
import { cn } from "@/lib/utils/cn";
import type { PortfolioSummary } from "@/types/api";

interface PnlSummaryProps {
  portfolio: PortfolioSummary;
}

export function PnlSummary({ portfolio }: PnlSummaryProps) {
  const isPositive = portfolio.unrealizedPnlXof > 0;
  const isNegative = portfolio.unrealizedPnlXof < 0;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
      {/* Total value */}
      <Card className="glass-card">
        <CardContent className="p-5">
          <p className="text-xs text-muted-foreground mb-1">Valeur totale</p>
          <p className="text-2xl font-bold text-foreground">
            {formatXOF(portfolio.totalValueXof)}
          </p>
          <p className="text-xs text-muted-foreground mt-1">
            Coût: {formatXOF(portfolio.totalCostXof)}
          </p>
        </CardContent>
      </Card>

      {/* Unrealized P&L */}
      <Card
        className={cn(
          "glass-card border",
          isPositive ? "border-benin-green/30" : isNegative ? "border-destructive/30" : "border-border"
        )}
      >
        <CardContent className="p-5">
          <p className="text-xs text-muted-foreground mb-1">Gains/Pertes latents</p>
          <div className="flex items-center gap-2">
            {isPositive ? (
              <TrendingUp className="h-5 w-5 text-benin-green" />
            ) : isNegative ? (
              <TrendingDown className="h-5 w-5 text-destructive" />
            ) : (
              <Minus className="h-5 w-5 text-muted-foreground" />
            )}
            <p
              className={cn(
                "text-2xl font-bold",
                isPositive ? "text-benin-green" : isNegative ? "text-destructive" : "text-foreground"
              )}
            >
              {isPositive ? "+" : ""}
              {formatXOF(portfolio.unrealizedPnlXof)}
            </p>
          </div>
          <p
            className={cn(
              "text-xs mt-1",
              isPositive ? "text-benin-green" : isNegative ? "text-destructive" : "text-muted-foreground"
            )}
          >
            {isPositive ? "+" : ""}
            {formatPercent(portfolio.unrealizedPnlPercent)}
          </p>
        </CardContent>
      </Card>

      {/* Dividends received */}
      <Card className="glass-card">
        <CardContent className="p-5">
          <p className="text-xs text-muted-foreground mb-1">Dividendes reçus</p>
          <p className="text-2xl font-bold text-benin-yellow">
            {formatXOF(portfolio.totalDividendsXof)}
          </p>
          <p className="text-xs text-muted-foreground mt-1">Depuis le début</p>
        </CardContent>
      </Card>
    </div>
  );
}
