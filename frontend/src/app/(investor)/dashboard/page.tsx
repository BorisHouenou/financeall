"use client";

import Link from "next/link";
import { AlertCircle, ArrowRight, TrendingUp, Briefcase, Wallet, Coins } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { TokenDistributionChart } from "@/components/charts/TokenDistributionChart";
import { DividendChart } from "@/components/portfolio/DividendChart";
import { TransactionTable } from "@/components/wallet/TransactionTable";
import { usePortfolioSummary, useDividendHistory } from "@/lib/hooks/usePortfolio";
import { useWalletBalance, useTransactions } from "@/lib/hooks/useWallet";
import { useInvestorStore } from "@/lib/store/investorStore";
import { KycStatus } from "@/types/investor";
import { formatXOF, formatPercent } from "@/lib/utils/currency";

export default function DashboardPage() {
  const { kycStatus } = useInvestorStore();
  const { data: portfolio, isLoading: portfolioLoading } = usePortfolioSummary();
  const { data: dividends } = useDividendHistory(1);
  const { data: balance } = useWalletBalance();
  const { data: transactions, isLoading: txLoading } = useTransactions(1);

  // Build pie chart data from holdings
  const distributionData = portfolio?.holdings.map((h) => ({
    name: h.assetName.slice(0, 20),
    value: h.currentValueXof,
  })) ?? [];

  const isKycPending = kycStatus !== KycStatus.ACTIVE && kycStatus !== KycStatus.SUSPENDED;

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-foreground">Tableau de bord</h1>
      </div>

      {/* KYC Banner */}
      {isKycPending && (
        <div className="flex items-center gap-4 rounded-lg border border-yellow-500/30 bg-yellow-500/5 p-4">
          <AlertCircle className="h-5 w-5 text-yellow-400 shrink-0" />
          <div className="flex-1">
            <p className="text-sm font-medium text-yellow-300">
              {kycStatus === KycStatus.REJECTED
                ? "Votre vérification KYC a été rejetée."
                : "Vérification KYC requise pour investir."}
            </p>
            <p className="text-xs text-yellow-400/70 mt-0.5">
              {kycStatus === KycStatus.REJECTED
                ? "Contactez le support pour résoudre ce problème."
                : "Complétez votre profil pour accéder au marché."}
            </p>
          </div>
          {kycStatus !== KycStatus.REJECTED && (
            <Button variant="secondary" size="sm" asChild>
              <Link href="/kyc">Compléter le KYC</Link>
            </Button>
          )}
        </div>
      )}

      {/* Stats cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Portfolio value */}
        <Card className="glass-card">
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">Valeur du portefeuille</p>
                {portfolioLoading ? (
                  <Skeleton className="h-7 w-32 mt-1" />
                ) : (
                  <p className="text-xl font-bold text-foreground mt-1">
                    {formatXOF(portfolio?.totalValueXof ?? 0)}
                  </p>
                )}
              </div>
              <div className="h-9 w-9 rounded-lg bg-benin-green/20 flex items-center justify-center">
                <Briefcase className="h-5 w-5 text-benin-green" />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Total return */}
        <Card className="glass-card">
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">Rendement total</p>
                {portfolioLoading ? (
                  <Skeleton className="h-7 w-32 mt-1" />
                ) : (
                  <>
                    <p className={`text-xl font-bold mt-1 ${(portfolio?.unrealizedPnlXof ?? 0) >= 0 ? "text-benin-green" : "text-destructive"}`}>
                      {(portfolio?.unrealizedPnlXof ?? 0) >= 0 ? "+" : ""}
                      {formatXOF(portfolio?.unrealizedPnlXof ?? 0)}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {formatPercent(portfolio?.unrealizedPnlPercent ?? 0)}
                    </p>
                  </>
                )}
              </div>
              <div className="h-9 w-9 rounded-lg bg-blue-500/20 flex items-center justify-center">
                <TrendingUp className="h-5 w-5 text-blue-400" />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Dividends */}
        <Card className="glass-card">
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">Dividendes reçus</p>
                {portfolioLoading ? (
                  <Skeleton className="h-7 w-32 mt-1" />
                ) : (
                  <p className="text-xl font-bold text-benin-yellow mt-1">
                    {formatXOF(portfolio?.totalDividendsXof ?? 0)}
                  </p>
                )}
              </div>
              <div className="h-9 w-9 rounded-lg bg-benin-yellow/20 flex items-center justify-center">
                <Coins className="h-5 w-5 text-benin-yellow" />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Wallet balance */}
        <Card className="glass-card">
          <CardContent className="p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs text-muted-foreground">Solde disponible</p>
                <p className="text-xl font-bold text-foreground mt-1">
                  {formatXOF(balance?.availableXof ?? 0)}
                </p>
                {(balance?.pendingXof ?? 0) > 0 && (
                  <p className="text-xs text-muted-foreground">
                    + {formatXOF(balance?.pendingXof ?? 0)} en attente
                  </p>
                )}
              </div>
              <div className="h-9 w-9 rounded-lg bg-purple-500/20 flex items-center justify-center">
                <Wallet className="h-5 w-5 text-purple-400" />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Asset breakdown */}
        <Card className="glass-card">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-base">Répartition des actifs</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <Link href="/portfolio">
                Voir tout <ArrowRight className="ml-1 h-4 w-4" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            {distributionData.length > 0 ? (
              <TokenDistributionChart data={distributionData} height={250} />
            ) : (
              <div className="flex h-[250px] items-center justify-center">
                <div className="text-center">
                  <Briefcase className="h-10 w-10 text-muted-foreground mx-auto mb-3" />
                  <p className="text-sm text-muted-foreground">Aucun actif en portefeuille</p>
                  <Button variant="benin" size="sm" className="mt-3" asChild>
                    <Link href="/marketplace">Accéder au marché</Link>
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Dividend history */}
        <Card className="glass-card">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-base">Derniers dividendes</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <Link href="/portfolio">
                Voir tout <ArrowRight className="ml-1 h-4 w-4" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            <DividendChart dividends={dividends?.data ?? []} height={250} />
          </CardContent>
        </Card>
      </div>

      {/* Recent transactions */}
      <Card className="glass-card">
        <CardHeader className="flex flex-row items-center justify-between pb-2">
          <CardTitle className="text-base">Transactions récentes</CardTitle>
          <Button variant="ghost" size="sm" asChild>
            <Link href="/wallet">
              Voir tout <ArrowRight className="ml-1 h-4 w-4" />
            </Link>
          </Button>
        </CardHeader>
        <CardContent>
          <TransactionTable
            transactions={transactions?.data.slice(0, 5) ?? []}
            isLoading={txLoading}
          />
        </CardContent>
      </Card>
    </div>
  );
}
