"use client";

import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PnlSummary } from "@/components/portfolio/PnlSummary";
import { HoldingRow } from "@/components/portfolio/HoldingRow";
import { DividendChart } from "@/components/portfolio/DividendChart";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatXOF } from "@/lib/utils/currency";
import { formatDate } from "@/lib/utils/dates";
import { usePortfolioSummary, useDividendHistory } from "@/lib/hooks/usePortfolio";
import { Briefcase } from "lucide-react";

export default function PortfolioPage() {
  const { data: portfolio, isLoading } = usePortfolioSummary();
  const { data: dividends, isLoading: dividendsLoading } = useDividendHistory(1);

  return (
    <div className="space-y-6 animate-fade-in">
      <h1 className="text-2xl font-bold text-foreground">Mon portefeuille</h1>

      {/* P&L Summary */}
      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-lg" />)}
        </div>
      ) : portfolio ? (
        <PnlSummary portfolio={portfolio} />
      ) : null}

      <Tabs defaultValue="holdings">
        <TabsList>
          <TabsTrigger value="holdings">Positions actives</TabsTrigger>
          <TabsTrigger value="dividends">Dividendes</TabsTrigger>
        </TabsList>

        {/* Holdings */}
        <TabsContent value="holdings">
          <Card className="glass-card">
            <CardContent className="p-0">
              {isLoading ? (
                <div className="p-6 space-y-4">
                  {Array.from({ length: 4 }).map((_, i) => (
                    <Skeleton key={i} className="h-14 w-full" />
                  ))}
                </div>
              ) : (portfolio?.holdings?.length ?? 0) === 0 ? (
                <div className="flex flex-col items-center justify-center py-16 text-center">
                  <Briefcase className="h-12 w-12 text-muted-foreground mb-4" />
                  <p className="text-foreground font-medium mb-1">Aucune position</p>
                  <p className="text-sm text-muted-foreground mb-4">
                    Achetez vos premiers tokens sur le marché
                  </p>
                  <Button variant="benin" asChild>
                    <Link href="/marketplace">Explorer le marché</Link>
                  </Button>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px]">
                    <thead>
                      <tr className="border-b border-border">
                        <th className="text-left text-xs text-muted-foreground font-medium py-3 px-4">Actif</th>
                        <th className="text-left text-xs text-muted-foreground font-medium py-3 pr-4 hidden sm:table-cell">Type</th>
                        <th className="text-right text-xs text-muted-foreground font-medium py-3 pr-4">Quantité</th>
                        <th className="text-right text-xs text-muted-foreground font-medium py-3 pr-4 hidden md:table-cell">Coût moyen</th>
                        <th className="text-right text-xs text-muted-foreground font-medium py-3 pr-4 hidden md:table-cell">Prix actuel</th>
                        <th className="text-right text-xs text-muted-foreground font-medium py-3 pr-4">Valeur</th>
                        <th className="text-right text-xs text-muted-foreground font-medium py-3">G/P</th>
                      </tr>
                    </thead>
                    <tbody className="px-4">
                      {portfolio?.holdings.map((holding) => (
                        <HoldingRow key={holding.assetId} holding={holding} />
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Dividends */}
        <TabsContent value="dividends">
          <div className="space-y-6">
            {/* Chart */}
            <Card className="glass-card">
              <CardHeader>
                <CardTitle className="text-base">Historique des dividendes</CardTitle>
              </CardHeader>
              <CardContent>
                <DividendChart dividends={dividends?.data ?? []} height={250} />
              </CardContent>
            </Card>

            {/* Table */}
            <Card className="glass-card">
              <CardContent className="p-0">
                {dividendsLoading ? (
                  <div className="p-6 space-y-3">
                    {Array.from({ length: 5 }).map((_, i) => (
                      <Skeleton key={i} className="h-10 w-full" />
                    ))}
                  </div>
                ) : (dividends?.data.length ?? 0) === 0 ? (
                  <div className="flex flex-col items-center justify-center py-12 text-center">
                    <p className="text-sm text-muted-foreground">Aucun dividende reçu</p>
                  </div>
                ) : (
                  <div className="divide-y divide-border/50">
                    {dividends?.data.map((div) => (
                      <div key={div.id} className="flex items-center justify-between px-4 py-3">
                        <div>
                          <p className="text-sm font-medium text-foreground">{div.assetName}</p>
                          <p className="text-xs text-muted-foreground">{formatDate(div.paymentDate)}</p>
                        </div>
                        <div className="text-right">
                          <p className="text-sm font-semibold text-benin-yellow">
                            +{formatXOF(div.amountXof)}
                          </p>
                          <Badge
                            variant={
                              div.status === "paid"
                                ? "success"
                                : div.status === "pending"
                                ? "warning"
                                : "error"
                            }
                            className="text-xs mt-1"
                          >
                            {div.status === "paid"
                              ? "Payé"
                              : div.status === "pending"
                              ? "En attente"
                              : "Échoué"}
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
