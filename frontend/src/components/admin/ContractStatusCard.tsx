"use client";

import { useState } from "react";
import { Pause, Play, ExternalLink, Loader2, CheckCircle2, AlertCircle } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatRelative } from "@/lib/utils/dates";
import { cn } from "@/lib/utils/cn";
import type { ContractInfo } from "@/types/api";
import { adminApi } from "@/lib/api/admin";
import { toast } from "sonner";

interface ContractStatusCardProps {
  contract: ContractInfo;
  onRefresh: () => void;
}

export function ContractStatusCard({ contract, onRefresh }: ContractStatusCardProps) {
  const [isToggling, setIsToggling] = useState(false);

  async function handleToggle() {
    setIsToggling(true);
    try {
      if (contract.status === "active") {
        await adminApi.pauseContract(contract.address, "Admin action");
        toast.success(`Contrat ${contract.name} mis en pause`);
      } else {
        await adminApi.unpauseContract(contract.address);
        toast.success(`Contrat ${contract.name} réactivé`);
      }
      onRefresh();
    } catch {
      toast.error("Erreur lors de la modification du contrat");
    } finally {
      setIsToggling(false);
    }
  }

  const isActive = contract.status === "active";
  const isPaused = contract.status === "paused";

  return (
    <Card
      className={cn(
        "glass-card transition-colors",
        isPaused ? "border-destructive/30" : isActive ? "border-benin-green/20" : "border-border"
      )}
    >
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div className="flex items-start gap-2">
            {isActive ? (
              <CheckCircle2 className="h-5 w-5 text-benin-green shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
            )}
            <div>
              <p className="text-sm font-semibold text-foreground">{contract.name}</p>
              <p className="text-xs font-mono text-muted-foreground truncate max-w-[160px]">
                {contract.address.slice(0, 10)}...{contract.address.slice(-8)}
              </p>
            </div>
          </div>
          <Badge
            variant={isActive ? "success" : isPaused ? "error" : "outline"}
            className="text-xs shrink-0"
          >
            {isActive ? "Actif" : isPaused ? "En pause" : "Déprécié"}
          </Badge>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-2 gap-2 text-xs mb-3">
          <div>
            <p className="text-muted-foreground">Supply totale</p>
            <p className="font-mono text-foreground">
              {contract.totalSupply.toLocaleString("fr-FR")}
            </p>
          </div>
          <div>
            <p className="text-muted-foreground">Détenteurs</p>
            <p className="font-mono text-foreground">
              {contract.holdersCount.toLocaleString("fr-FR")}
            </p>
          </div>
        </div>

        {contract.lastTransactionAt && (
          <p className="text-xs text-muted-foreground mb-3">
            Dernière tx : {formatRelative(contract.lastTransactionAt)}
          </p>
        )}

        {/* Actions */}
        <div className="flex gap-2">
          {contract.status !== "deprecated" && (
            <Button
              variant="outline"
              size="sm"
              className={cn(
                "flex-1 text-xs",
                isPaused
                  ? "border-benin-green/50 text-benin-green hover:bg-benin-green/10"
                  : "border-destructive/50 text-destructive hover:bg-destructive/10"
              )}
              onClick={handleToggle}
              disabled={isToggling}
            >
              {isToggling ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : isPaused ? (
                <>
                  <Play className="h-3 w-3 mr-1" />
                  Reprendre
                </>
              ) : (
                <>
                  <Pause className="h-3 w-3 mr-1" />
                  Pause
                </>
              )}
            </Button>
          )}
          <Button variant="ghost" size="sm" className="text-xs text-muted-foreground" asChild>
            <a
              href={`https://amoy.polygonscan.com/address/${contract.address}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              <ExternalLink className="h-3 w-3 mr-1" />
              Explorer
            </a>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
