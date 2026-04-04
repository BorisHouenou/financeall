"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ShieldAlert,
  RefreshCw,
  CheckCircle2,
  Loader2,
  Zap,
  Send,
  AlertTriangle,
  Trash2,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { adminApi } from "@/lib/api/admin";
import { toast } from "sonner";
import { formatRelative } from "@/lib/utils/dates";

export default function CompliancePage() {
  const queryClient = useQueryClient();
  const [dryRun, setDryRun] = useState(true);
  const [lastScreenAt, setLastScreenAt] = useState<string | null>(null);
  const [screenResult, setScreenResult] = useState<{
    screened: number;
    hits: number;
    flagged: number;
    dry_run: boolean;
    hit_investor_ids: string[];
  } | null>(null);

  const { data: amlAlerts, isLoading: alertsLoading } = useQuery({
    queryKey: ["admin", "aml-alerts"],
    queryFn: () => adminApi.getAmlAlerts("open"),
    refetchInterval: 30_000,
  });

  const amlScreenMutation = useMutation({
    mutationFn: () =>
      adminApi.runAmlBatchScreen({ dryRun, maxInvestors: 500 }),
    onSuccess: (data) => {
      setScreenResult(data);
      setLastScreenAt(new Date().toISOString());
      if (data.hits > 0 && !data.dry_run) {
        toast.error(`${data.flagged} investisseur(s) suspendu(s) suite au screening AML`, {
          duration: 8000,
        });
        void queryClient.invalidateQueries({ queryKey: ["admin", "aml-alerts"] });
      } else if (data.hits > 0 && data.dry_run) {
        toast.warning(`${data.hits} correspondance(s) potentielle(s) — mode simulation`);
      } else {
        toast.success("Aucune correspondance trouvée dans les listes de sanctions");
      }
    },
    onError: () => {
      toast.error("Erreur lors du screening AML");
    },
  });

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-foreground">Conformité &amp; AML</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Screening automatisé des listes de sanctions UEMOA et internationales
        </p>
      </div>

      {/* AML Batch Screen */}
      <Card className="glass-card">
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-destructive/20 flex items-center justify-center">
              <ShieldAlert className="h-5 w-5 text-destructive" />
            </div>
            <div>
              <CardTitle className="text-base">Screening AML automatisé</CardTitle>
              <CardDescription className="text-xs mt-0.5">
                Compare tous les investisseurs actifs avec les listes WAEMU/FATF/ONU
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center gap-3 rounded-lg bg-muted/30 p-3">
            <Switch
              id="dry-run"
              checked={dryRun}
              onCheckedChange={setDryRun}
            />
            <div>
              <Label htmlFor="dry-run" className="text-sm font-medium">
                Mode simulation (dry run)
              </Label>
              <p className="text-xs text-muted-foreground mt-0.5">
                {dryRun
                  ? "Aucun compte ne sera suspendu — résultat préliminaire uniquement"
                  : "Les correspondances au-dessus du seuil (80%) seront automatiquement suspendues"}
              </p>
            </div>
          </div>

          {!dryRun && (
            <div className="flex gap-2 items-start rounded-lg border border-destructive/30 bg-destructive/5 p-3">
              <AlertTriangle className="h-4 w-4 text-destructive shrink-0 mt-0.5" />
              <p className="text-xs text-destructive">
                <strong>Attention :</strong> En mode réel, les comptes correspondant seront
                immédiatement suspendus. Utilisez le mode simulation d'abord pour valider les
                résultats.
              </p>
            </div>
          )}

          <Button
            variant={dryRun ? "outline" : "destructive"}
            className="w-full"
            onClick={() => amlScreenMutation.mutate()}
            disabled={amlScreenMutation.isPending}
          >
            {amlScreenMutation.isPending ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Screening en cours...
              </>
            ) : (
              <>
                <Zap className="mr-2 h-4 w-4" />
                {dryRun ? "Lancer le screening (simulation)" : "Lancer le screening (réel)"}
              </>
            )}
          </Button>

          {screenResult && (
            <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">Résultat du screening</span>
                <Badge variant={screenResult.dry_run ? "outline" : "warning"} className="text-xs">
                  {screenResult.dry_run ? "Simulation" : "Réel"}
                </Badge>
              </div>
              <Separator />
              <div className="grid grid-cols-3 gap-4 text-center">
                <div>
                  <p className="text-2xl font-bold text-foreground">{screenResult.screened}</p>
                  <p className="text-xs text-muted-foreground">Screenés</p>
                </div>
                <div>
                  <p className={`text-2xl font-bold ${screenResult.hits > 0 ? "text-destructive" : "text-benin-green"}`}>
                    {screenResult.hits}
                  </p>
                  <p className="text-xs text-muted-foreground">Correspondances</p>
                </div>
                <div>
                  <p className={`text-2xl font-bold ${screenResult.flagged > 0 ? "text-destructive" : "text-foreground"}`}>
                    {screenResult.flagged}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {screenResult.dry_run ? "À suspendre" : "Suspendus"}
                  </p>
                </div>
              </div>
              {lastScreenAt && (
                <p className="text-xs text-muted-foreground text-center">
                  Effectué {formatRelative(lastScreenAt)}
                </p>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Open AML Alerts */}
      <Card className="glass-card">
        <CardHeader className="flex flex-row items-center justify-between pb-2">
          <div>
            <CardTitle className="text-base">Alertes AML ouvertes</CardTitle>
            <CardDescription className="text-xs mt-0.5">
              Mise à jour automatique toutes les 30 secondes
            </CardDescription>
          </div>
          {(amlAlerts?.length ?? 0) > 0 && (
            <Badge variant="error" className="text-xs">
              {amlAlerts?.length} alerte{(amlAlerts?.length ?? 0) > 1 ? "s" : ""}
            </Badge>
          )}
        </CardHeader>
        <CardContent>
          {alertsLoading ? (
            <div className="space-y-3">
              {Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="h-16 rounded-lg bg-muted animate-pulse" />
              ))}
            </div>
          ) : !amlAlerts || amlAlerts.length === 0 ? (
            <div className="flex flex-col items-center gap-2 py-8 text-center">
              <CheckCircle2 className="h-8 w-8 text-benin-green" />
              <p className="text-sm text-muted-foreground">Aucune alerte AML ouverte</p>
            </div>
          ) : (
            <div className="space-y-2">
              {amlAlerts.map((alert) => (
                <div
                  key={alert.id}
                  className="flex items-start justify-between rounded-lg border border-destructive/20 bg-destructive/5 p-3"
                >
                  <div className="space-y-0.5">
                    <p className="text-sm font-medium text-foreground">
                      {alert.investorName ?? alert.investorId}
                    </p>
                    <p className="text-xs text-muted-foreground">{alert.reason}</p>
                    <p className="text-xs text-destructive">{formatRelative(alert.createdAt)}</p>
                  </div>
                  <Badge variant="error" className="text-xs shrink-0">
                    Ouvert
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* RTGS Settlement */}
      <Card className="glass-card">
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-blue-500/20 flex items-center justify-center">
              <Send className="h-5 w-5 text-blue-400" />
            </div>
            <div>
              <CardTitle className="text-base">STAR-UEMOA RTGS</CardTitle>
              <CardDescription className="text-xs mt-0.5">
                Soumission des lots de règlement au système BCEAO
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-2">
            <p className="text-sm text-muted-foreground">
              Les lots de règlement quotidiens sont soumis automatiquement à 18h00 UTC via la tâche
              Celery Beat <code className="text-xs bg-muted px-1 py-0.5 rounded">daily_rtgs_batch</code>.
            </p>
            <p className="text-sm text-muted-foreground">
              Pour une soumission manuelle, utilisez l'endpoint API{" "}
              <code className="text-xs bg-muted px-1 py-0.5 rounded">POST /v1/admin/rtgs/submit-batch</code>.
            </p>
            <div className="flex items-center gap-2 pt-1">
              <div className="h-2 w-2 rounded-full bg-yellow-400 animate-pulse" />
              <p className="text-xs text-muted-foreground">
                Phase 1 — Soumission SFTP vers gateway BCEAO STAR
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Right to Erasure */}
      <Card className="glass-card border-destructive/20">
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-muted flex items-center justify-center">
              <Trash2 className="h-5 w-5 text-muted-foreground" />
            </div>
            <div>
              <CardTitle className="text-base">Droit à l&apos;effacement</CardTitle>
              <CardDescription className="text-xs mt-0.5">
                RGPD / Loi ECOWAS sur la protection des données personnelles
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-2">
            <p className="text-sm text-muted-foreground">
              Pour traiter une demande d&apos;effacement, utilisez l&apos;endpoint
              <code className="text-xs bg-muted px-1 py-0.5 rounded mx-1">
                DELETE /v1/admin/users/&#123;id&#125;/erase
              </code>
              depuis la page de gestion des investisseurs.
            </p>
            <p className="text-sm text-muted-foreground">
              Les données financières sont conservées 10 ans conformément à la réglementation
              bancaire béninoise. Seules les données d&apos;identification (nom, email, RAVIP ID) sont
              pseudonymisées.
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
