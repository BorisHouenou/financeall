"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { InvestorTable } from "@/components/admin/InvestorTable";
import { adminApi } from "@/lib/api/admin";
import { KycStatus } from "@/types/investor";
import { Button } from "@/components/ui/button";
import { ChevronLeft, ChevronRight } from "lucide-react";

export default function AdminInvestorsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [kycFilter, setKycFilter] = useState<KycStatus | "">("");

  const { data, isLoading } = useQuery({
    queryKey: ["admin", "investors", page, search, kycFilter],
    queryFn: () =>
      adminApi.getInvestors({
        page,
        pageSize: 20,
        search: search || undefined,
        kycStatus: kycFilter || undefined,
      }),
    staleTime: 30_000,
  });

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-foreground">Investisseurs</h1>
        {data && (
          <p className="text-sm text-muted-foreground">
            {data.total.toLocaleString("fr-FR")} investisseurs au total
          </p>
        )}
      </div>

      <InvestorTable
        investors={data?.data ?? []}
        isLoading={isLoading}
        searchQuery={search}
        onSearchChange={(q) => { setSearch(q); setPage(1); }}
        kycFilter={kycFilter}
        onKycFilterChange={(s) => { setKycFilter(s); setPage(1); }}
      />

      {/* Pagination */}
      {(data?.totalPages ?? 0) > 1 && (
        <div className="flex items-center justify-between">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            <ChevronLeft className="h-4 w-4 mr-1" />
            Précédent
          </Button>
          <span className="text-sm text-muted-foreground">
            Page {page} / {data?.totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= (data?.totalPages ?? 1)}
            onClick={() => setPage((p) => p + 1)}
          >
            Suivant
            <ChevronRight className="h-4 w-4 ml-1" />
          </Button>
        </div>
      )}
    </div>
  );
}
