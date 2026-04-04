"use client";

import { FileText, Calendar, TrendingUp, Coins } from "lucide-react";
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatXOF, formatPercent, formatTokens } from "@/lib/utils/currency";
import { formatDate, isExpired } from "@/lib/utils/dates";
import { cn } from "@/lib/utils/cn";
import type { Bond } from "@/types/marketplace";

interface BondCardProps {
  bond: Bond;
  onBuy?: (bond: Bond) => void;
  onSell?: (bond: Bond) => void;
}

const COUPON_FREQ_LABELS: Record<Bond["couponFrequency"], string> = {
  monthly: "Mensuel",
  quarterly: "Trimestriel",
  semi_annual: "Semestriel",
  annual: "Annuel",
};

const BOND_TYPE_COLORS: Record<Bond["bondType"], { bg: string; text: string }> = {
  government: { bg: "bg-benin-green/20", text: "text-benin-green" },
  municipal: { bg: "bg-blue-500/20", text: "text-blue-400" },
  corporate: { bg: "bg-purple-500/20", text: "text-purple-400" },
};

export function BondCard({ bond, onBuy, onSell }: BondCardProps) {
  const availabilityPct =
    bond.totalTokens > 0 ? (bond.availableTokens / bond.totalTokens) * 100 : 0;

  const isSoldOut = bond.status === "sold_out" || bond.availableTokens === 0;
  const isMatured = bond.status === "matured" || isExpired(bond.maturityDate);
  const isPaused = bond.status === "paused";
  const typeColors = BOND_TYPE_COLORS[bond.bondType];

  return (
    <Card className={cn("glass-card hover:border-border/80 transition-all flex flex-col", (isMatured || isPaused) && "opacity-60")}>
      {/* Header */}
      <div className={cn("relative h-40 rounded-t-lg flex flex-col items-center justify-center gap-3", typeColors.bg)}>
        <FileText className={cn("h-10 w-10", typeColors.text)} />
        <div className="text-center px-4">
          <p className={cn("text-xs font-medium", typeColors.text)}>{bond.issuer}</p>
        </div>

        {/* Status badge */}
        <div className="absolute top-3 right-3">
          {isSoldOut && <Badge variant="error">Épuisé</Badge>}
          {isMatured && <Badge variant="warning">Échu</Badge>}
          {isPaused && <Badge variant="warning">En pause</Badge>}
          {!isSoldOut && !isMatured && !isPaused && (
            <Badge variant="success">Disponible</Badge>
          )}
        </div>
      </div>

      <CardContent className="flex-1 p-4 relative">
        {/* Name */}
        <div className="mb-3">
          <h3 className="font-semibold text-foreground text-sm line-clamp-1">{bond.name}</h3>
          <div className="flex items-center gap-2 mt-1">
            <Badge
              className={cn("text-xs border-0", typeColors.bg, typeColors.text)}
            >
              {bond.bondType === "government"
                ? "Gouvernement"
                : bond.bondType === "municipal"
                ? "Municipal"
                : "Entreprise"}
            </Badge>
            {bond.isinCode && (
              <span className="text-xs font-mono text-muted-foreground">{bond.isinCode}</span>
            )}
          </div>
        </div>

        {/* Stats grid */}
        <div className="grid grid-cols-2 gap-3 mb-3">
          <div>
            <p className="text-xs text-muted-foreground flex items-center gap-1">
              <TrendingUp className="h-3 w-3" /> Coupon
            </p>
            <p className="text-sm font-semibold text-benin-yellow">
              {formatPercent(bond.couponRatePercent)} / an
            </p>
            <p className="text-xs text-muted-foreground">{COUPON_FREQ_LABELS[bond.couponFrequency]}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground flex items-center gap-1">
              <Calendar className="h-3 w-3" /> Échéance
            </p>
            <p className="text-sm font-semibold text-foreground">
              {formatDate(bond.maturityDate)}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 mb-3">
          <div>
            <p className="text-xs text-muted-foreground">Prix / token</p>
            <p className="text-sm font-semibold text-foreground">
              {formatXOF(bond.pricePerTokenXof)}
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Valeur nominale</p>
            <p className="text-sm font-semibold text-foreground">
              {formatXOF(bond.faceValueXof)}
            </p>
          </div>
        </div>

        {/* Availability */}
        <div>
          <div className="flex items-center justify-between mb-1">
            <span className="text-xs text-muted-foreground flex items-center gap-1">
              <Coins className="h-3 w-3" /> Disponible
            </span>
            <span className="text-xs font-mono text-foreground">
              {formatTokens(bond.availableTokens)} / {formatTokens(bond.totalTokens)}
            </span>
          </div>
          <div className="h-1.5 rounded-full bg-muted overflow-hidden">
            <div
              className="h-full rounded-full bg-blue-500 transition-all"
              style={{ width: `${availabilityPct}%` }}
            />
          </div>
        </div>
      </CardContent>

      <CardFooter className="p-4 pt-0 gap-2">
        <Button
          variant="benin"
          size="sm"
          className="flex-1"
          disabled={isSoldOut || isMatured || isPaused}
          onClick={() => onBuy?.(bond)}
        >
          Acheter
        </Button>
        <Button
          variant="outline"
          size="sm"
          className="flex-1"
          onClick={() => onSell?.(bond)}
        >
          Vendre
        </Button>
      </CardFooter>
    </Card>
  );
}
