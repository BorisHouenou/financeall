"use client";

import { useState } from "react";
import Link from "next/link";
import { Search, ChevronRight } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { formatXOF } from "@/lib/utils/currency";
import { formatDate } from "@/lib/utils/dates";
import { KycStatus } from "@/types/investor";
import type { InvestorListItem } from "@/types/investor";

interface InvestorTableProps {
  investors: InvestorListItem[];
  isLoading?: boolean;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  kycFilter: KycStatus | "";
  onKycFilterChange: (status: KycStatus | "") => void;
}

const KYC_LABELS: Record<KycStatus, string> = {
  [KycStatus.PENDING]: "En attente",
  [KycStatus.IDENTITY_SUBMITTED]: "Identité soumise",
  [KycStatus.RAVIP_VERIFIED]: "RAVIP vérifié",
  [KycStatus.CONSULAR_CONFIRMED]: "Consulat confirmé",
  [KycStatus.ACTIVE]: "Actif",
  [KycStatus.REJECTED]: "Rejeté",
  [KycStatus.SUSPENDED]: "Suspendu",
};

function kycBadgeVariant(
  status: KycStatus
): "success" | "warning" | "error" | "info" | "outline" {
  switch (status) {
    case KycStatus.ACTIVE:
      return "success";
    case KycStatus.REJECTED:
    case KycStatus.SUSPENDED:
      return "error";
    case KycStatus.PENDING:
      return "outline";
    default:
      return "warning";
  }
}

export function InvestorTable({
  investors,
  isLoading,
  searchQuery,
  onSearchChange,
  kycFilter,
  onKycFilterChange,
}: InvestorTableProps) {
  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Rechercher par nom, email..."
            className="pl-9"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
          />
        </div>
        <Select
          value={kycFilter}
          onValueChange={(val) => onKycFilterChange(val as KycStatus | "")}
        >
          <SelectTrigger className="w-full sm:w-52">
            <SelectValue placeholder="Tous les statuts KYC" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="">Tous les statuts</SelectItem>
            {Object.values(KycStatus).map((status) => (
              <SelectItem key={status} value={status}>
                {KYC_LABELS[status]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="w-full min-w-[700px]">
          <thead className="bg-muted/30">
            <tr>
              <th className="text-left text-xs text-muted-foreground font-medium py-3 px-4">Investisseur</th>
              <th className="text-left text-xs text-muted-foreground font-medium py-3 pr-4">KYC</th>
              <th className="text-left text-xs text-muted-foreground font-medium py-3 pr-4 hidden sm:table-cell">Pays</th>
              <th className="text-right text-xs text-muted-foreground font-medium py-3 pr-4 hidden md:table-cell">Investi</th>
              <th className="text-left text-xs text-muted-foreground font-medium py-3 pr-4 hidden lg:table-cell">Inscrit</th>
              <th className="text-right text-xs text-muted-foreground font-medium py-3 pr-4">Actions</th>
            </tr>
          </thead>
          <tbody>
            {isLoading ? (
              Array.from({ length: 5 }).map((_, i) => (
                <tr key={i} className="border-t border-border/50">
                  {Array.from({ length: 6 }).map((_, j) => (
                    <td key={j} className="py-3 px-4">
                      <Skeleton className="h-5 w-full" />
                    </td>
                  ))}
                </tr>
              ))
            ) : investors.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-12 text-center text-sm text-muted-foreground">
                  Aucun investisseur trouvé
                </td>
              </tr>
            ) : (
              investors.map((investor) => (
                <tr key={investor.id} className="border-t border-border/50 hover:bg-muted/20 transition-colors">
                  <td className="py-3 px-4">
                    <div>
                      <p className="text-sm font-medium text-foreground">
                        {investor.firstName} {investor.lastName}
                      </p>
                      <p className="text-xs text-muted-foreground">{investor.email}</p>
                    </div>
                  </td>
                  <td className="py-3 pr-4">
                    <Badge variant={kycBadgeVariant(investor.kycStatus)} className="text-xs">
                      {KYC_LABELS[investor.kycStatus]}
                    </Badge>
                    {investor.amlFlags > 0 && (
                      <Badge variant="error" className="text-xs ml-1">
                        {investor.amlFlags} AML
                      </Badge>
                    )}
                  </td>
                  <td className="py-3 pr-4 text-sm text-muted-foreground hidden sm:table-cell">
                    {investor.country}
                  </td>
                  <td className="py-3 pr-4 text-right text-sm text-foreground hidden md:table-cell">
                    {formatXOF(investor.totalInvestedXof)}
                  </td>
                  <td className="py-3 pr-4 text-sm text-muted-foreground hidden lg:table-cell">
                    {formatDate(investor.joinedAt)}
                  </td>
                  <td className="py-3 pr-4 text-right">
                    <Button variant="ghost" size="sm" asChild>
                      <Link href={`/admin/investors/${investor.id}`}>
                        <ChevronRight className="h-4 w-4" />
                      </Link>
                    </Button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
