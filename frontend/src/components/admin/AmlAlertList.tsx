"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, ArrowUpCircle, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { formatXOF } from "@/lib/utils/currency";
import { formatRelative } from "@/lib/utils/dates";
import { cn } from "@/lib/utils/cn";
import type { AmlAlert } from "@/types/api";
import { adminApi } from "@/lib/api/admin";
import { toast } from "sonner";

interface AmlAlertListProps {
  alerts: AmlAlert[];
  onRefresh: () => void;
}

const SEVERITY_CONFIG: Record<
  AmlAlert["severity"],
  { label: string; badgeVariant: "error" | "warning" | "info" | "outline"; color: string }
> = {
  critical: { label: "Critique", badgeVariant: "error", color: "border-red-500/30 bg-red-500/5" },
  high: { label: "Élevé", badgeVariant: "error", color: "border-orange-500/30 bg-orange-500/5" },
  medium: { label: "Moyen", badgeVariant: "warning", color: "border-yellow-500/30 bg-yellow-500/5" },
  low: { label: "Faible", badgeVariant: "info", color: "border-blue-500/30 bg-blue-500/5" },
};

const ALERT_TYPE_LABELS: Record<AmlAlert["alertType"], string> = {
  large_transaction: "Transaction importante",
  rapid_trading: "Trading rapide",
  unusual_pattern: "Schéma inhabituel",
  watchlist_match: "Correspondance liste noire",
};

export function AmlAlertList({ alerts, onRefresh }: AmlAlertListProps) {
  const [processingId, setProcessingId] = useState<string | null>(null);

  async function handleAction(
    alertId: string,
    action: "resolve" | "escalate" | "dismiss"
  ) {
    setProcessingId(alertId);
    try {
      await adminApi.reviewAmlAlert(alertId, action);
      toast.success(
        action === "resolve"
          ? "Alerte résolue"
          : action === "escalate"
          ? "Alerte escaladée"
          : "Alerte ignorée"
      );
      onRefresh();
    } catch {
      toast.error("Erreur lors du traitement de l'alerte");
    } finally {
      setProcessingId(null);
    }
  }

  if (alerts.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-center">
        <CheckCircle2 className="h-10 w-10 text-benin-green mb-3" />
        <p className="text-sm font-medium text-foreground">Aucune alerte AML active</p>
        <p className="text-xs text-muted-foreground mt-1">
          Toutes les alertes ont été traitées
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {alerts.map((alert) => {
        const config = SEVERITY_CONFIG[alert.severity];
        const isProcessing = processingId === alert.id;

        return (
          <Card key={alert.id} className={cn("border", config.color)}>
            <CardContent className="p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3 flex-1 min-w-0">
                  <AlertTriangle
                    className={cn(
                      "h-5 w-5 shrink-0 mt-0.5",
                      alert.severity === "critical" || alert.severity === "high"
                        ? "text-red-400"
                        : alert.severity === "medium"
                        ? "text-yellow-400"
                        : "text-blue-400"
                    )}
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <Badge variant={config.badgeVariant} className="text-xs">
                        {config.label}
                      </Badge>
                      <Badge variant="outline" className="text-xs">
                        {ALERT_TYPE_LABELS[alert.alertType]}
                      </Badge>
                    </div>
                    <p className="text-sm font-medium text-foreground">
                      {alert.investorName}
                    </p>
                    <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">
                      {alert.description}
                    </p>
                    {alert.amountXof !== null && (
                      <p className="text-xs text-muted-foreground mt-1">
                        Montant : {formatXOF(alert.amountXof)}
                      </p>
                    )}
                    <p className="text-xs text-muted-foreground mt-1">
                      {formatRelative(alert.createdAt)}
                    </p>
                  </div>
                </div>

                {/* Actions */}
                <div className="flex flex-col gap-1.5 shrink-0">
                  <Button
                    size="sm"
                    variant="outline"
                    className="text-xs border-benin-green/50 text-benin-green hover:bg-benin-green/10"
                    disabled={isProcessing}
                    onClick={() => handleAction(alert.id, "resolve")}
                  >
                    {isProcessing ? <Loader2 className="h-3 w-3 animate-spin" /> : <CheckCircle2 className="h-3 w-3 mr-1" />}
                    Résoudre
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="text-xs border-destructive/50 text-destructive hover:bg-destructive/10"
                    disabled={isProcessing}
                    onClick={() => handleAction(alert.id, "escalate")}
                  >
                    <ArrowUpCircle className="h-3 w-3 mr-1" />
                    Escalader
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
