"use client";

import { Building2, MapPin, TrendingUp, Coins } from "lucide-react";
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatXOF, formatPercent, formatTokens } from "@/lib/utils/currency";
import { cn } from "@/lib/utils/cn";
import type { Property } from "@/types/marketplace";

interface PropertyCardProps {
  property: Property;
  onBuy?: (property: Property) => void;
  onSell?: (property: Property) => void;
}

const PROPERTY_TYPE_LABELS: Record<Property["propertyType"], string> = {
  residential: "Résidentiel",
  commercial: "Commercial",
  industrial: "Industriel",
  agricultural: "Agricole",
};

export function PropertyCard({ property, onBuy, onSell }: PropertyCardProps) {
  const availabilityPct =
    property.totalTokens > 0
      ? (property.availableTokens / property.totalTokens) * 100
      : 0;

  const isSoldOut = property.status === "sold_out" || property.availableTokens === 0;
  const isComingSoon = property.status === "coming_soon";
  const isPaused = property.status === "paused";

  return (
    <Card className={cn("glass-card hover:border-border/80 transition-all flex flex-col", isPaused && "opacity-60")}>
      {/* Image placeholder */}
      <div className="relative h-40 bg-gradient-to-br from-benin-green/20 to-muted rounded-t-lg overflow-hidden">
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2">
          <Building2 className="h-12 w-12 text-benin-green/40" />
          <span className="text-xs text-muted-foreground">
            {property.city}, {property.country}
          </span>
        </div>

        {/* Status badge */}
        <div className="absolute top-3 right-3">
          {isSoldOut && <Badge variant="error">Épuisé</Badge>}
          {isComingSoon && <Badge variant="warning">Bientôt</Badge>}
          {!isSoldOut && !isComingSoon && !isPaused && (
            <Badge variant="success">Disponible</Badge>
          )}
        </div>

        {/* Type badge */}
        <div className="absolute top-3 left-3">
          <Badge variant="outline" className="bg-background/80 backdrop-blur-sm text-xs">
            {PROPERTY_TYPE_LABELS[property.propertyType]}
          </Badge>
        </div>
      </div>

      <CardContent className="flex-1 p-4">
        {/* Name & location */}
        <div className="mb-3">
          <h3 className="font-semibold text-foreground text-sm line-clamp-1">{property.name}</h3>
          <div className="flex items-center gap-1 mt-1">
            <MapPin className="h-3.5 w-3.5 text-muted-foreground" />
            <span className="text-xs text-muted-foreground">{property.location}</span>
          </div>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-2 gap-3 mb-3">
          <div>
            <p className="text-xs text-muted-foreground">Prix / token</p>
            <p className="text-sm font-semibold text-foreground">{formatXOF(property.pricePerTokenXof)}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground flex items-center gap-1">
              <TrendingUp className="h-3 w-3" /> Rendement
            </p>
            <p className="text-sm font-semibold text-benin-yellow">
              {formatPercent(property.annualYieldPercent)}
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
              {formatTokens(property.availableTokens)} / {formatTokens(property.totalTokens)}
            </span>
          </div>
          <div className="h-1.5 rounded-full bg-muted overflow-hidden">
            <div
              className="h-full rounded-full bg-benin-green transition-all"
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
          disabled={isSoldOut || isComingSoon || isPaused}
          onClick={() => onBuy?.(property)}
        >
          Acheter
        </Button>
        <Button
          variant="outline"
          size="sm"
          className="flex-1"
          onClick={() => onSell?.(property)}
        >
          Vendre
        </Button>
      </CardFooter>
    </Card>
  );
}
