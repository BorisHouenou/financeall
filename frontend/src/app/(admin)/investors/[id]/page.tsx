"use client";

import { useParams } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, User, Shield, Wallet, AlertTriangle, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { adminApi } from "@/lib/api/admin";
import { KycStatus } from "@/types/investor";
import { formatXOF } from "@/lib/utils/currency";
import { formatDate, formatDateTime } from "@/lib/utils/dates";
import { toast } from "sonner";
import { useState } from "react";

const KYC_LABELS: Record<KycStatus, string> = {
  [KycStatus.PENDING]: "En attente",
  [KycStatus.IDENTITY_SUBMITTED]: "Identité soumise",
  [KycStatus.RAVIP_VERIFIED]: "RAVIP vérifié",
  [KycStatus.CONSULAR_CONFIRMED]: "Consulat confirmé",
  [KycStatus.ACTIVE]: "Actif",
  [KycStatus.REJECTED]: "Rejeté",
  [KycStatus.SUSPENDED]: "Suspendu",
};

export default function InvestorDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const queryClient = useQueryClient();
  const [isActing, setIsActing] = useState(false);

  const { data: investor, isLoading } = useQuery({
    queryKey: ["admin", "investor", id],
    queryFn: () => adminApi.getInvestor(id),
    enabled: Boolean(id),
  });

  async function handleKycAction(status: KycStatus.ACTIVE | KycStatus.REJECTED | KycStatus.SUSPENDED) {
    setIsActing(true);
    try {
      await adminApi.updateKycStatus(id, status);
      toast.success(`Statut KYC mis à jour : ${KYC_LABELS[status]}`);
      void queryClient.invalidateQueries({ queryKey: ["admin", "investor", id] });
    } catch {
      toast.error("Erreur lors de la mise à jour du statut");
    } finally {
      setIsActing(false);
    }
  }

  async function handleSuspend() {
    setIsActing(true);
    try {
      await adminApi.suspendInvestor(id, "Admin action");
      toast.success("Investisseur suspendu");
      void queryClient.invalidateQueries({ queryKey: ["admin", "investor", id] });
    } catch {
      toast.error("Erreur lors de la suspension");
    } finally {
      setIsActing(false);
    }
  }

  async function handleUnsuspend() {
    setIsActing(true);
    try {
      await adminApi.unsuspendInvestor(id);
      toast.success("Investisseur réactivé");
      void queryClient.invalidateQueries({ queryKey: ["admin", "investor", id] });
    } catch {
      toast.error("Erreur lors de la réactivation");
    } finally {
      setIsActing(false);
    }
  }

  return (
    <div className="space-y-6 animate-fade-in max-w-4xl">
      <div className="flex items-center gap-4">
        <Button variant="ghost" size="sm" asChild>
          <Link href="/admin/investors">
            <ArrowLeft className="h-4 w-4 mr-1" />
            Retour
          </Link>
        </Button>
        <h1 className="text-2xl font-bold text-foreground">
          {isLoading ? <Skeleton className="h-7 w-48 inline-block" /> : `${investor?.firstName} ${investor?.lastName}`}
        </h1>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left column */}
        <div className="lg:col-span-2 space-y-6">
          {/* Profile */}
          <Card className="glass-card">
            <CardHeader>
              <div className="flex items-center gap-3">
                <div className="h-9 w-9 rounded-lg bg-benin-green/20 flex items-center justify-center">
                  <User className="h-5 w-5 text-benin-green" />
                </div>
                <CardTitle className="text-base">Profil</CardTitle>
              </div>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div className="space-y-3">
                  {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-5 w-full" />)}
                </div>
              ) : (
                <dl className="grid grid-cols-2 gap-4 text-sm">
                  {[
                    { label: "Email", value: investor?.email },
                    { label: "Téléphone", value: investor?.phone ?? "—" },
                    { label: "Pays", value: investor?.country },
                    { label: "Inscrit le", value: investor ? formatDate(investor.joinedAt) : "—" },
                    { label: "Wallet", value: investor?.walletAddress ? `${investor.walletAddress.slice(0, 10)}...` : "Non lié" },
                    { label: "Investi", value: investor ? formatXOF(investor.totalInvestedXof) : "—" },
                  ].map(({ label, value }) => (
                    <div key={label}>
                      <dt className="text-muted-foreground">{label}</dt>
                      <dd className="font-medium text-foreground mt-0.5">{value}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </CardContent>
          </Card>

          {/* KYC details */}
          <Card className="glass-card">
            <CardHeader>
              <div className="flex items-center gap-3">
                <div className="h-9 w-9 rounded-lg bg-purple-500/20 flex items-center justify-center">
                  <Shield className="h-5 w-5 text-purple-400" />
                </div>
                <CardTitle className="text-base">Vérification KYC</CardTitle>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {isLoading ? (
                <div className="space-y-3">
                  {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-5 w-full" />)}
                </div>
              ) : (
                <>
                  <div className="flex items-center justify-between">
                    <span className="text-sm text-muted-foreground">Statut</span>
                    <Badge
                      variant={
                        investor?.kycStatus === KycStatus.ACTIVE
                          ? "success"
                          : investor?.kycStatus === KycStatus.REJECTED || investor?.kycStatus === KycStatus.SUSPENDED
                          ? "error"
                          : "warning"
                      }
                    >
                      {investor?.kycStatus ? KYC_LABELS[investor.kycStatus] : "—"}
                    </Badge>
                  </div>

                  {investor?.personalInfo && (
                    <>
                      <Separator />
                      <dl className="grid grid-cols-2 gap-3 text-sm">
                        <div>
                          <dt className="text-muted-foreground">Nationalité</dt>
                          <dd className="text-foreground">{investor.personalInfo.nationality}</dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">Passeport</dt>
                          <dd className="font-mono text-foreground">{investor.personalInfo.passportNumber}</dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">Consulat</dt>
                          <dd className="text-foreground">{investor.personalInfo.consulate}</dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">Expiry passeport</dt>
                          <dd className="text-foreground">{formatDate(investor.personalInfo.passportExpiry)}</dd>
                        </div>
                      </dl>
                    </>
                  )}

                  {investor?.ravipVerification && (
                    <>
                      <Separator />
                      <div className="flex items-center justify-between text-sm">
                        <span className="text-muted-foreground">RAVIP vérifié le</span>
                        <span className="text-foreground">
                          {investor.ravipVerification.verifiedAt
                            ? formatDateTime(investor.ravipVerification.verifiedAt)
                            : "Non vérifié"}
                        </span>
                      </div>
                    </>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right column — Actions */}
        <div className="space-y-4">
          {/* KYC Actions */}
          <Card className="glass-card">
            <CardHeader>
              <CardTitle className="text-base">Actions KYC</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              <Button
                variant="outline"
                className="w-full border-benin-green/50 text-benin-green hover:bg-benin-green/10"
                disabled={isActing || investor?.kycStatus === KycStatus.ACTIVE}
                onClick={() => handleKycAction(KycStatus.ACTIVE)}
              >
                {isActing ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                Approuver le KYC
              </Button>
              <Button
                variant="outline"
                className="w-full border-destructive/50 text-destructive hover:bg-destructive/10"
                disabled={isActing || investor?.kycStatus === KycStatus.REJECTED}
                onClick={() => handleKycAction(KycStatus.REJECTED)}
              >
                Rejeter le KYC
              </Button>
            </CardContent>
          </Card>

          {/* Account Actions */}
          <Card className="glass-card">
            <CardHeader>
              <CardTitle className="text-base">Actions compte</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {investor?.kycStatus === KycStatus.SUSPENDED ? (
                <Button
                  variant="outline"
                  className="w-full border-benin-green/50 text-benin-green hover:bg-benin-green/10"
                  disabled={isActing}
                  onClick={handleUnsuspend}
                >
                  {isActing ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                  Réactiver le compte
                </Button>
              ) : (
                <Button
                  variant="outline"
                  className="w-full border-destructive/50 text-destructive hover:bg-destructive/10"
                  disabled={isActing}
                  onClick={handleSuspend}
                >
                  <AlertTriangle className="mr-2 h-4 w-4" />
                  Suspendre le compte
                </Button>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
