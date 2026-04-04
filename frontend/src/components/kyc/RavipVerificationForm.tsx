"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, CheckCircle2, XCircle, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import { ravipSchema, type RavipFormData } from "@/lib/utils/validation";
import { investorApi } from "@/lib/api/investors";
import type { RavipVerification } from "@/types/investor";

interface RavipVerificationFormProps {
  onVerified: () => void;
}

export function RavipVerificationForm({ onVerified }: RavipVerificationFormProps) {
  const [verificationResult, setVerificationResult] = useState<RavipVerification | null>(null);
  const [isPolling, setIsPolling] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RavipFormData>({
    resolver: zodResolver(ravipSchema),
    defaultValues: { nationalIdNumber: "" },
  });

  async function onSubmit(data: RavipFormData) {
    try {
      const result = await investorApi.submitRavipVerification(data.nationalIdNumber);
      setVerificationResult(result);

      if (result.verificationStatus === "verified") {
        onVerified();
        return;
      }

      // Poll for status if pending
      if (result.verificationStatus === "pending") {
        setIsPolling(true);
        pollStatus();
      }
    } catch (error) {
      setVerificationResult({
        nationalIdNumber: data.nationalIdNumber,
        verificationStatus: "failed",
        verifiedAt: null,
        failureReason: "Erreur de connexion. Veuillez réessayer.",
      });
    }
  }

  function pollStatus() {
    let attempts = 0;
    const maxAttempts = 12; // 1 minute at 5s intervals

    const interval = setInterval(async () => {
      attempts++;
      try {
        const status = await investorApi.getRavipStatus();
        setVerificationResult(status);

        if (status.verificationStatus !== "pending" || attempts >= maxAttempts) {
          clearInterval(interval);
          setIsPolling(false);
          if (status.verificationStatus === "verified") {
            onVerified();
          }
        }
      } catch {
        clearInterval(interval);
        setIsPolling(false);
      }
    }, 5000);
  }

  return (
    <div className="space-y-6">
      {/* Info box */}
      <Card className="border-blue-500/30 bg-blue-500/5">
        <CardContent className="flex gap-3 p-4">
          <Info className="h-5 w-5 text-blue-400 shrink-0 mt-0.5" />
          <div className="text-sm text-blue-300">
            <p className="font-medium mb-1">À propos du RAVIP</p>
            <p className="text-blue-300/80">
              Le RAVIP (Recensement Administratif à Vocation d&apos;Identification de la
              Population) est le registre national d&apos;identité du Bénin. Votre numéro RAVIP
              figure sur votre Carte Nationale d&apos;Identité béninoise.
            </p>
          </div>
        </CardContent>
      </Card>

      {/* Form */}
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="nationalIdNumber">Numéro RAVIP / CNI</Label>
          <Input
            id="nationalIdNumber"
            placeholder="Ex: BJ2024XXXXXXX"
            className="font-mono uppercase"
            {...register("nationalIdNumber")}
          />
          {errors.nationalIdNumber && (
            <p className="text-xs text-destructive">{errors.nationalIdNumber.message}</p>
          )}
          <p className="text-xs text-muted-foreground">
            Format : lettres et chiffres uniquement (pas de tirets ni d&apos;espaces)
          </p>
        </div>

        {/* Verification result */}
        {verificationResult && (
          <Card
            className={
              verificationResult.verificationStatus === "verified"
                ? "border-benin-green/30 bg-benin-green/5"
                : verificationResult.verificationStatus === "failed"
                ? "border-destructive/30 bg-destructive/5"
                : "border-yellow-500/30 bg-yellow-500/5"
            }
          >
            <CardContent className="flex items-start gap-3 p-4">
              {verificationResult.verificationStatus === "verified" ? (
                <CheckCircle2 className="h-5 w-5 text-benin-green shrink-0" />
              ) : verificationResult.verificationStatus === "failed" ? (
                <XCircle className="h-5 w-5 text-destructive shrink-0" />
              ) : (
                <Loader2 className="h-5 w-5 text-yellow-400 shrink-0 animate-spin" />
              )}
              <div>
                <p className="text-sm font-medium">
                  {verificationResult.verificationStatus === "verified"
                    ? "Identité vérifiée avec succès"
                    : verificationResult.verificationStatus === "failed"
                    ? "Vérification échouée"
                    : "Vérification en cours..."}
                </p>
                {verificationResult.failureReason && (
                  <p className="text-xs text-muted-foreground mt-1">
                    {verificationResult.failureReason}
                  </p>
                )}
                {verificationResult.verificationStatus === "pending" && (
                  <p className="text-xs text-muted-foreground mt-1">
                    Veuillez patienter. La vérification peut prendre quelques minutes.
                  </p>
                )}
              </div>
            </CardContent>
          </Card>
        )}

        <Button
          type="submit"
          variant="benin"
          className="w-full"
          disabled={isSubmitting || isPolling || verificationResult?.verificationStatus === "verified"}
        >
          {isSubmitting || isPolling ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              {isPolling ? "Vérification en cours..." : "Envoi en cours..."}
            </>
          ) : verificationResult?.verificationStatus === "verified" ? (
            <>
              <CheckCircle2 className="mr-2 h-4 w-4" />
              Vérifié
            </>
          ) : (
            "Vérifier mon identité"
          )}
        </Button>
      </form>
    </div>
  );
}
