"use client";

import { ArrowDownLeft, ArrowUpRight, TrendingUp, Minus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { formatXOF } from "@/lib/utils/currency";
import { formatDateTime } from "@/lib/utils/dates";
import { cn } from "@/lib/utils/cn";
import type { Transaction, TransactionType, TransactionStatus } from "@/lib/api/wallet";

interface TransactionTableProps {
  transactions: Transaction[];
  isLoading?: boolean;
}

const TX_TYPE_LABELS: Record<TransactionType, string> = {
  deposit: "Dépôt",
  withdrawal: "Retrait",
  purchase: "Achat",
  sale: "Vente",
  dividend: "Dividende",
  fee: "Frais",
  refund: "Remboursement",
};

const TX_STATUS_VARIANTS: Record<TransactionStatus, "success" | "warning" | "error" | "info" | "outline"> = {
  completed: "success",
  pending: "warning",
  processing: "info",
  failed: "error",
  cancelled: "outline",
};

const TX_STATUS_LABELS: Record<TransactionStatus, string> = {
  completed: "Complété",
  pending: "En attente",
  processing: "En cours",
  failed: "Échoué",
  cancelled: "Annulé",
};

function TxIcon({ type, isCredit }: { type: TransactionType; isCredit: boolean }) {
  if (type === "dividend") return <TrendingUp className="h-4 w-4 text-benin-yellow" />;
  if (isCredit) return <ArrowDownLeft className="h-4 w-4 text-benin-green" />;
  return <ArrowUpRight className="h-4 w-4 text-destructive" />;
}

function isCredit(type: TransactionType): boolean {
  return ["deposit", "dividend", "sale", "refund"].includes(type);
}

export function TransactionTable({ transactions, isLoading }: TransactionTableProps) {
  if (isLoading) {
    return (
      <div className="space-y-3">
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="flex items-center gap-4">
            <Skeleton className="h-10 w-10 rounded-full" />
            <div className="flex-1 space-y-1.5">
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-3 w-32" />
            </div>
            <Skeleton className="h-5 w-24" />
          </div>
        ))}
      </div>
    );
  }

  if (transactions.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-center">
        <Minus className="h-8 w-8 text-muted-foreground mb-3" />
        <p className="text-sm text-muted-foreground">Aucune transaction</p>
      </div>
    );
  }

  return (
    <div className="divide-y divide-border/50">
      {transactions.map((tx) => {
        const credit = isCredit(tx.type);

        return (
          <div key={tx.id} className="flex items-center gap-4 py-3.5 hover:bg-muted/20 rounded-lg px-2 transition-colors">
            {/* Icon */}
            <div
              className={cn(
                "h-10 w-10 rounded-full flex items-center justify-center shrink-0",
                credit ? "bg-benin-green/15" : "bg-destructive/15"
              )}
            >
              <TxIcon type={tx.type} isCredit={credit} />
            </div>

            {/* Details */}
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <p className="text-sm font-medium text-foreground">
                  {TX_TYPE_LABELS[tx.type]}
                </p>
                {tx.assetName && (
                  <span className="text-xs text-muted-foreground truncate">· {tx.assetName}</span>
                )}
              </div>
              <div className="flex items-center gap-2 mt-0.5">
                <p className="text-xs text-muted-foreground">{formatDateTime(tx.createdAt)}</p>
                {tx.reference && (
                  <span className="text-xs font-mono text-muted-foreground truncate max-w-[120px]">
                    {tx.reference}
                  </span>
                )}
              </div>
            </div>

            {/* Amount & status */}
            <div className="text-right shrink-0">
              <p
                className={cn(
                  "text-sm font-semibold",
                  credit ? "text-benin-green" : "text-destructive"
                )}
              >
                {credit ? "+" : "-"}
                {formatXOF(Math.abs(tx.netAmountXof))}
              </p>
              <Badge
                variant={TX_STATUS_VARIANTS[tx.status]}
                className="mt-1 text-xs"
              >
                {TX_STATUS_LABELS[tx.status]}
              </Badge>
            </div>
          </div>
        );
      })}
    </div>
  );
}
