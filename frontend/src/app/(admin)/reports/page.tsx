"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { ReportExporter } from "@/components/admin/ReportExporter";
import { VolumeChart } from "@/components/charts/VolumeChart";
import { adminApi } from "@/lib/api/admin";
import { formatXOF } from "@/lib/utils/currency";
import { formatDate } from "@/lib/utils/dates";

export default function ReportsPage() {
  const today = new Date().toISOString().slice(0, 10);

  const { data: dailyReport, isLoading: reportLoading } = useQuery({
    queryKey: ["admin", "daily-report", today],
    queryFn: () => adminApi.getDailyReport(today),
    staleTime: 5 * 60_000,
  });

  const { data: volumeHistory } = useQuery({
    queryKey: ["admin", "volume-history", 30],
    queryFn: () => adminApi.getVolumeHistory(30),
    staleTime: 5 * 60_000,
  });

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-foreground">Rapports BCEAO</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Rapports réglementaires quotidiens et mensuels conformes aux exigences de la BCEAO
          et de la Commission Bancaire de l&apos;UEMOA.
        </p>
      </div>

      {/* Today's report summary */}
      <Card className="glass-card">
        <CardHeader>
          <CardTitle className="text-base">
            Rapport du {formatDate(today)} (aujourd&apos;hui)
          </CardTitle>
          <CardDescription>Synthèse quotidienne des activités</CardDescription>
        </CardHeader>
        <CardContent>
          {reportLoading ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-16 rounded-lg" />
              ))}
            </div>
          ) : dailyReport ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {[
                { label: "Transactions", value: dailyReport.totalTransactions.toString() },
                { label: "Volume", value: formatXOF(dailyReport.totalVolumeXof, true) },
                { label: "Nouveaux investisseurs", value: dailyReport.newInvestors.toString() },
                { label: "Dividendes versés", value: formatXOF(dailyReport.dividendsPaidXof, true) },
                { label: "Alertes AML", value: dailyReport.amlAlertsRaised.toString() },
              ].map(({ label, value }) => (
                <div key={label} className="bg-muted/20 rounded-lg p-3">
                  <p className="text-xs text-muted-foreground">{label}</p>
                  <p className="text-lg font-bold text-foreground mt-1">{value}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">Aucun rapport disponible pour aujourd&apos;hui</p>
          )}
        </CardContent>
      </Card>

      {/* Volume chart */}
      <Card className="glass-card">
        <CardHeader>
          <CardTitle className="text-base">Volume sur 30 jours</CardTitle>
        </CardHeader>
        <CardContent>
          <VolumeChart data={volumeHistory ?? []} height={280} />
        </CardContent>
      </Card>

      {/* Export */}
      <Card className="glass-card">
        <CardHeader>
          <CardTitle className="text-base">Exporter un rapport</CardTitle>
          <CardDescription>
            Générez des rapports au format CSV, JSON ou ISO 20022 (XML) pour soumission à la BCEAO.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ReportExporter />
        </CardContent>
      </Card>
    </div>
  );
}
