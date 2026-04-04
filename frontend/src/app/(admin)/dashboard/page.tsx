"use client";

import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Users,
  TrendingUp,
  AlertTriangle,
  CheckCircle2,
  Activity,
  RefreshCw,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { VolumeChart } from "@/components/charts/VolumeChart";
import { ContractStatusCard } from "@/components/admin/ContractStatusCard";
import { AmlAlertList } from "@/components/admin/AmlAlertList";
import { adminApi } from "@/lib/api/admin";
import { formatXOF } from "@/lib/utils/currency";
import { formatRelative } from "@/lib/utils/dates";

const REFRESH_INTERVAL = 30_000; // 30 seconds

export default function AdminDashboardPage() {
  const queryClient = useQueryClient();

  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ["admin", "stats"],
    queryFn: () => adminApi.getStats(),
    refetchInterval: REFRESH_INTERVAL,
  });

  const { data: contracts, isLoading: contractsLoading } = useQuery({
    queryKey: ["admin", "contracts"],
    queryFn: () => adminApi.getContracts(),
    refetchInterval: REFRESH_INTERVAL,
  });

  const { data: amlAlerts, isLoading: amlLoading } = useQuery({
    queryKey: ["admin", "aml-alerts"],
    queryFn: () => adminApi.getAmlAlerts("open"),
    refetchInterval: REFRESH_INTERVAL,
  });

  const { data: volumeHistory, isLoading: volumeLoading } = useQuery({
    queryKey: ["admin", "volume-history"],
    queryFn: () => adminApi.getVolumeHistory(30),
    staleTime: 5 * 60_000,
  });

  function refreshAll() {
    void queryClient.invalidateQueries({ queryKey: ["admin"] });
  }

  // Live update indicator
  const lastUpdated = new Date();

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Vue d&apos;ensemble</h1>
          <p className="text-sm text-muted-foreground mt-1">
            Mise à jour automatique toutes les 30 secondes · {formatRelative(lastUpdated.toISOString())}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={refreshAll}>
          <RefreshCw className="h-4 w-4 mr-2" />
          Actualiser
        </Button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="glass-card">
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">Investisseurs actifs</p>
                {statsLoading ? (
                  <Skeleton className="h-7 w-20 mt-1" />
                ) : (
                  <p className="text-2xl font-bold text-foreground mt-1">
                    {stats?.activeInvestors.toLocaleString("fr-FR")}
                  </p>
                )}
                {!statsLoading && (
                  <p className="text-xs text-muted-foreground mt-1">
                    / {stats?.totalInvestors.toLocaleString("fr-FR")} total
                  </p>
                )}
              </div>
              <div className="h-9 w-9 rounded-lg bg-benin-green/20 flex items-center justify-center">
                <Users className="h-5 w-5 text-benin-green" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="glass-card">
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">Volume total</p>
                {statsLoading ? (
                  <Skeleton className="h-7 w-28 mt-1" />
                ) : (
                  <p className="text-xl font-bold text-foreground mt-1">
                    {formatXOF(stats?.totalVolumeXof ?? 0, true)}
                  </p>
                )}
              </div>
              <div className="h-9 w-9 rounded-lg bg-blue-500/20 flex items-center justify-center">
                <TrendingUp className="h-5 w-5 text-blue-400" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className={`glass-card ${(stats?.activeAmlAlerts ?? 0) > 0 ? "border-destructive/30" : ""}`}>
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">Alertes AML</p>
                {statsLoading ? (
                  <Skeleton className="h-7 w-12 mt-1" />
                ) : (
                  <p
                    className={`text-2xl font-bold mt-1 ${(stats?.activeAmlAlerts ?? 0) > 0 ? "text-destructive" : "text-foreground"}`}
                  >
                    {stats?.activeAmlAlerts}
                  </p>
                )}
                <p className="text-xs text-muted-foreground mt-1">Ouvertes</p>
              </div>
              <div
                className={`h-9 w-9 rounded-lg flex items-center justify-center ${(stats?.activeAmlAlerts ?? 0) > 0 ? "bg-destructive/20" : "bg-muted"}`}
              >
                <AlertTriangle
                  className={`h-5 w-5 ${(stats?.activeAmlAlerts ?? 0) > 0 ? "text-destructive" : "text-muted-foreground"}`}
                />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="glass-card">
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">KYC en attente</p>
                {statsLoading ? (
                  <Skeleton className="h-7 w-12 mt-1" />
                ) : (
                  <p className="text-2xl font-bold text-foreground mt-1">
                    {stats?.pendingKycCount}
                  </p>
                )}
              </div>
              <div className="h-9 w-9 rounded-lg bg-yellow-500/20 flex items-center justify-center">
                <Activity className="h-5 w-5 text-yellow-400" />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Volume chart */}
      <Card className="glass-card">
        <CardHeader className="flex flex-row items-center justify-between pb-2">
          <CardTitle className="text-base">Volume d&apos;échange (30 jours)</CardTitle>
          <Badge variant="outline" className="text-xs">
            XOF
          </Badge>
        </CardHeader>
        <CardContent>
          {volumeLoading ? (
            <Skeleton className="h-[300px] w-full" />
          ) : (
            <VolumeChart data={volumeHistory ?? []} height={300} />
          )}
        </CardContent>
      </Card>

      {/* Bottom section */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Contract health */}
        <Card className="glass-card">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-base">Santé des contrats</CardTitle>
            {!contractsLoading && (
              <Badge
                variant={
                  contracts?.every((c) => c.status === "active") ? "success" : "warning"
                }
                className="text-xs"
              >
                {contracts?.filter((c) => c.status === "active").length} / {contracts?.length} actifs
              </Badge>
            )}
          </CardHeader>
          <CardContent>
            {contractsLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={i} className="h-28 rounded-lg" />
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {contracts?.map((contract) => (
                  <ContractStatusCard
                    key={contract.address}
                    contract={contract}
                    onRefresh={() => void queryClient.invalidateQueries({ queryKey: ["admin", "contracts"] })}
                  />
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* AML Alerts */}
        <Card className="glass-card">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-base">Alertes AML ouvertes</CardTitle>
            {(amlAlerts?.length ?? 0) > 0 && (
              <Badge variant="error" className="text-xs">
                {amlAlerts?.length} alerte{(amlAlerts?.length ?? 0) > 1 ? "s" : ""}
              </Badge>
            )}
          </CardHeader>
          <CardContent>
            {amlLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={i} className="h-24 rounded-lg" />
                ))}
              </div>
            ) : (
              <AmlAlertList
                alerts={amlAlerts ?? []}
                onRefresh={() => void queryClient.invalidateQueries({ queryKey: ["admin", "aml-alerts"] })}
              />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
