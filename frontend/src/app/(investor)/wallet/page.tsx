"use client";

import { useState } from "react";
import { Wallet, ArrowDownLeft, ArrowUpRight } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { TransactionTable } from "@/components/wallet/TransactionTable";
import { DepositFlow } from "@/components/wallet/DepositFlow";
import { WithdrawFlow } from "@/components/wallet/WithdrawFlow";
import { useWalletBalance, useTransactions } from "@/lib/hooks/useWallet";
import { formatXOF } from "@/lib/utils/currency";

export default function WalletPage() {
  const [depositOpen, setDepositOpen] = useState(false);
  const [withdrawOpen, setWithdrawOpen] = useState(false);
  const [txPage, setTxPage] = useState(1);

  const { data: balance, isLoading: balanceLoading } = useWalletBalance();
  const { data: transactions, isLoading: txLoading } = useTransactions(txPage);

  return (
    <div className="space-y-6 animate-fade-in">
      <h1 className="text-2xl font-bold text-foreground">Portefeuille monétaire</h1>

      {/* Balance card */}
      <Card className="glass-card border-primary/20">
        <CardContent className="p-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-6">
            <div>
              <p className="text-sm text-muted-foreground mb-1">Solde disponible</p>
              {balanceLoading ? (
                <Skeleton className="h-10 w-48" />
              ) : (
                <p className="text-4xl font-bold text-foreground">
                  {formatXOF(balance?.availableXof ?? 0)}
                </p>
              )}
              {(balance?.pendingXof ?? 0) > 0 && !balanceLoading && (
                <p className="text-sm text-muted-foreground mt-2">
                  En attente : {formatXOF(balance?.pendingXof ?? 0)}
                </p>
              )}
              {balance?.walletAddress && (
                <p className="text-xs font-mono text-muted-foreground mt-2">
                  {balance.walletAddress.slice(0, 10)}...{balance.walletAddress.slice(-8)}
                </p>
              )}
            </div>

            <div className="flex gap-3">
              <Button
                variant="benin"
                className="flex-1 sm:flex-none"
                onClick={() => setDepositOpen(true)}
              >
                <ArrowDownLeft className="mr-2 h-4 w-4" />
                Déposer
              </Button>
              <Button
                variant="outline"
                className="flex-1 sm:flex-none"
                onClick={() => setWithdrawOpen(true)}
                disabled={(balance?.availableXof ?? 0) === 0}
              >
                <ArrowUpRight className="mr-2 h-4 w-4" />
                Retirer
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Quick stats */}
      <div className="grid grid-cols-3 gap-4">
        <Card className="glass-card">
          <CardContent className="p-4 text-center">
            <p className="text-xs text-muted-foreground">Disponible</p>
            <p className="text-lg font-bold text-benin-green mt-1">
              {formatXOF(balance?.availableXof ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card className="glass-card">
          <CardContent className="p-4 text-center">
            <p className="text-xs text-muted-foreground">En attente</p>
            <p className="text-lg font-bold text-yellow-400 mt-1">
              {formatXOF(balance?.pendingXof ?? 0)}
            </p>
          </CardContent>
        </Card>
        <Card className="glass-card">
          <CardContent className="p-4 text-center">
            <p className="text-xs text-muted-foreground">Total</p>
            <p className="text-lg font-bold text-foreground mt-1">
              {formatXOF(balance?.totalXof ?? 0)}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Transactions */}
      <Card className="glass-card">
        <CardHeader>
          <CardTitle className="text-base">Historique des transactions</CardTitle>
        </CardHeader>
        <CardContent>
          <Tabs defaultValue="all">
            <TabsList className="mb-4">
              <TabsTrigger value="all">Toutes</TabsTrigger>
              <TabsTrigger value="deposit">Dépôts</TabsTrigger>
              <TabsTrigger value="withdrawal">Retraits</TabsTrigger>
              <TabsTrigger value="dividend">Dividendes</TabsTrigger>
            </TabsList>

            <TabsContent value="all">
              <TransactionTable
                transactions={transactions?.data ?? []}
                isLoading={txLoading}
              />
            </TabsContent>
            <TabsContent value="deposit">
              <TransactionTable
                transactions={(transactions?.data ?? []).filter((t) => t.type === "deposit")}
                isLoading={txLoading}
              />
            </TabsContent>
            <TabsContent value="withdrawal">
              <TransactionTable
                transactions={(transactions?.data ?? []).filter((t) => t.type === "withdrawal")}
                isLoading={txLoading}
              />
            </TabsContent>
            <TabsContent value="dividend">
              <TransactionTable
                transactions={(transactions?.data ?? []).filter((t) => t.type === "dividend")}
                isLoading={txLoading}
              />
            </TabsContent>
          </Tabs>

          {/* Pagination */}
          {(transactions?.totalPages ?? 0) > 1 && (
            <div className="flex items-center justify-between mt-4">
              <Button
                variant="outline"
                size="sm"
                disabled={txPage <= 1}
                onClick={() => setTxPage((p) => p - 1)}
              >
                Précédent
              </Button>
              <span className="text-sm text-muted-foreground">
                Page {txPage} / {transactions?.totalPages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={txPage >= (transactions?.totalPages ?? 1)}
                onClick={() => setTxPage((p) => p + 1)}
              >
                Suivant
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Deposit Dialog */}
      <Dialog open={depositOpen} onOpenChange={setDepositOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Dépôt via Mobile Money</DialogTitle>
          </DialogHeader>
          <DepositFlow
            onComplete={() => setDepositOpen(false)}
            onCancel={() => setDepositOpen(false)}
          />
        </DialogContent>
      </Dialog>

      {/* Withdraw Dialog */}
      <Dialog open={withdrawOpen} onOpenChange={setWithdrawOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Retrait via Mobile Money</DialogTitle>
          </DialogHeader>
          <WithdrawFlow
            availableXof={balance?.availableXof ?? 0}
            onComplete={() => setWithdrawOpen(false)}
            onCancel={() => setWithdrawOpen(false)}
          />
        </DialogContent>
      </Dialog>
    </div>
  );
}
