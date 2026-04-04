"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ContractStatusCard } from "@/components/admin/ContractStatusCard";
import { adminApi } from "@/lib/api/admin";

export default function ContractsPage() {
  const queryClient = useQueryClient();

  const { data: contracts, isLoading } = useQuery({
    queryKey: ["admin", "contracts"],
    queryFn: () => adminApi.getContracts(),
    refetchInterval: 30_000,
  });

  const activeCount = contracts?.filter((c) => c.status === "active").length ?? 0;
  const pausedCount = contracts?.filter((c) => c.status === "paused").length ?? 0;

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-foreground">Santé des contrats</h1>
        <div className="flex gap-2">
          {!isLoading && (
            <>
              <Badge variant="success">{activeCount} actifs</Badge>
              {pausedCount > 0 && <Badge variant="error">{pausedCount} en pause</Badge>}
            </>
          )}
        </div>
      </div>

      {/* Overview stats */}
      <div className="grid grid-cols-3 gap-4">
        {["Actifs", "En pause", "Total"].map((label, i) => (
          <Card key={label} className="glass-card">
            <CardContent className="p-4 text-center">
              <p className="text-xs text-muted-foreground">{label}</p>
              {isLoading ? (
                <Skeleton className="h-7 w-8 mx-auto mt-1" />
              ) : (
                <p className="text-2xl font-bold text-foreground mt-1">
                  {i === 0 ? activeCount : i === 1 ? pausedCount : contracts?.length ?? 0}
                </p>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Contracts grid */}
      <Card className="glass-card">
        <CardHeader>
          <CardTitle className="text-base">Tous les contrats</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-40 rounded-lg" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {contracts?.map((contract) => (
                <ContractStatusCard
                  key={contract.address}
                  contract={contract}
                  onRefresh={() =>
                    void queryClient.invalidateQueries({ queryKey: ["admin", "contracts"] })
                  }
                />
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
