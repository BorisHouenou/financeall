"use client";

import { useOrderBook } from "@/lib/hooks/useMarketplace";
import { formatXOF, formatTokens } from "@/lib/utils/currency";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils/cn";

interface OrderBookProps {
  assetId: string;
}

export function OrderBook({ assetId }: OrderBookProps) {
  const { data: orderBook, isLoading } = useOrderBook(assetId);

  if (isLoading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-6 w-full" />
        ))}
      </div>
    );
  }

  if (!orderBook) return null;

  const maxQty = Math.max(
    ...orderBook.asks.map((a) => a.quantity),
    ...orderBook.bids.map((b) => b.quantity),
    1
  );

  return (
    <div className="space-y-3">
      {/* Header */}
      <div className="grid grid-cols-3 text-xs text-muted-foreground px-2">
        <span>Prix (XOF)</span>
        <span className="text-center">Quantité</span>
        <span className="text-right">Ordres</span>
      </div>

      {/* Asks (sell orders — red) */}
      <div className="space-y-0.5">
        {orderBook.asks.slice(0, 5).reverse().map((ask, i) => {
          const pct = (ask.quantity / maxQty) * 100;
          return (
            <div key={i} className="relative grid grid-cols-3 items-center text-xs py-1 px-2 rounded">
              <div
                className="absolute inset-0 rounded bg-destructive/10"
                style={{ width: `${pct}%`, right: 0, left: "auto" }}
              />
              <span className="text-destructive font-mono relative z-10">
                {ask.price.toLocaleString("fr-FR")}
              </span>
              <span className="text-center relative z-10">{formatTokens(ask.quantity)}</span>
              <span className="text-right text-muted-foreground relative z-10">{ask.totalOrders}</span>
            </div>
          );
        })}
      </div>

      {/* Spread / last price */}
      {orderBook.lastPrice !== null && (
        <div className="text-center py-1 border-y border-border">
          <span className="text-sm font-semibold text-foreground">
            {formatXOF(orderBook.lastPrice)}
          </span>
          <span className="text-xs text-muted-foreground ml-2">dernier cours</span>
        </div>
      )}

      {/* Bids (buy orders — green) */}
      <div className="space-y-0.5">
        {orderBook.bids.slice(0, 5).map((bid, i) => {
          const pct = (bid.quantity / maxQty) * 100;
          return (
            <div key={i} className="relative grid grid-cols-3 items-center text-xs py-1 px-2 rounded">
              <div
                className="absolute inset-0 rounded bg-benin-green/10"
                style={{ width: `${pct}%` }}
              />
              <span className="text-benin-green font-mono relative z-10">
                {bid.price.toLocaleString("fr-FR")}
              </span>
              <span className="text-center relative z-10">{formatTokens(bid.quantity)}</span>
              <span className="text-right text-muted-foreground relative z-10">{bid.totalOrders}</span>
            </div>
          );
        })}
      </div>

      {/* Volume 24h */}
      <p className="text-xs text-muted-foreground text-center">
        Volume 24h : {formatXOF(orderBook.volume24h)}
      </p>
    </div>
  );
}
