"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Smartphone, CheckCircle2, Loader2, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { depositSchema, type DepositFormData } from "@/lib/utils/validation";
import { useDeposit, useConfirmDeposit } from "@/lib/hooks/useWallet";
import { formatXOF } from "@/lib/utils/currency";
import { cn } from "@/lib/utils/cn";

interface DepositFlowProps {
  onComplete?: () => void;
  onCancel?: () => void;
}

type Step = "form" | "confirm" | "otp" | "success";

const PROVIDERS = [
  { value: "mtn", label: "MTN Mobile Money", color: "bg-yellow-500" },
  { value: "moov", label: "Moov Money", color: "bg-blue-500" },
  { value: "celtiis", label: "Celtiis Cash", color: "bg-orange-500" },
] as const;

export function DepositFlow({ onComplete, onCancel }: DepositFlowProps) {
  const [step, setStep] = useState<Step>("form");
  const [transactionId, setTransactionId] = useState<string>("");
  const [otp, setOtp] = useState("");
  const [confirmedData, setConfirmedData] = useState<DepositFormData | null>(null);

  const deposit = useDeposit();
  const confirmDeposit = useConfirmDeposit();

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<DepositFormData>({
    resolver: zodResolver(depositSchema),
    defaultValues: { phone: "", amountXof: 0, provider: "mtn" },
  });

  const amount = watch("amountXof");
  const provider = watch("provider");

  async function onFormSubmit(data: DepositFormData) {
    setConfirmedData(data);
    setStep("confirm");
  }

  async function handleConfirm() {
    if (!confirmedData) return;
    try {
      const result = await deposit.mutateAsync({
        phone: confirmedData.phone,
        amountXof: confirmedData.amountXof,
        provider: confirmedData.provider,
      });
      setTransactionId(result.transactionId);
      if (result.otpRequired) {
        setStep("otp");
      } else {
        setStep("success");
      }
    } catch {
      // error handled by hook
    }
  }

  async function handleOtpConfirm() {
    if (!otp || otp.length < 4) return;
    try {
      await confirmDeposit.mutateAsync({ transactionId, otp });
      setStep("success");
    } catch {
      // error handled by hook
    }
  }

  const selectedProvider = PROVIDERS.find((p) => p.value === provider);

  return (
    <div className="space-y-5">
      {step === "form" && (
        <form onSubmit={handleSubmit(onFormSubmit)} className="space-y-5">
          {/* Provider */}
          <div className="space-y-2">
            <Label>Opérateur Mobile Money</Label>
            <div className="grid grid-cols-3 gap-2">
              {PROVIDERS.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => setValue("provider", p.value)}
                  className={cn(
                    "flex flex-col items-center gap-2 rounded-lg border-2 p-3 text-center transition-colors",
                    provider === p.value
                      ? "border-primary bg-primary/5"
                      : "border-border hover:border-border/80"
                  )}
                >
                  <div className={cn("h-6 w-6 rounded-full", p.color)} />
                  <span className="text-xs font-medium text-foreground">{p.label.split(" ")[0]}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Phone */}
          <div className="space-y-1.5">
            <Label htmlFor="phone">Numéro de téléphone</Label>
            <Input
              id="phone"
              type="tel"
              placeholder="+22991234567"
              {...register("phone")}
            />
            {errors.phone && <p className="text-xs text-destructive">{errors.phone.message}</p>}
          </div>

          {/* Amount */}
          <div className="space-y-1.5">
            <Label htmlFor="amount">Montant à déposer (XOF)</Label>
            <Input
              id="amount"
              type="number"
              min="5000"
              step="1000"
              placeholder="50000"
              {...register("amountXof", { valueAsNumber: true })}
            />
            {errors.amountXof && <p className="text-xs text-destructive">{errors.amountXof.message}</p>}
            {amount > 0 && (
              <p className="text-xs text-muted-foreground">{formatXOF(amount)}</p>
            )}
          </div>

          {/* Quick amounts */}
          <div className="flex flex-wrap gap-2">
            {[25000, 50000, 100000, 250000].map((amt) => (
              <button
                key={amt}
                type="button"
                onClick={() => setValue("amountXof", amt)}
                className="rounded-md border border-border px-3 py-1.5 text-xs text-muted-foreground hover:border-primary hover:text-primary transition-colors"
              >
                {formatXOF(amt)}
              </button>
            ))}
          </div>

          <div className="flex gap-3">
            <Button type="button" variant="outline" className="flex-1" onClick={onCancel}>
              Annuler
            </Button>
            <Button type="submit" variant="benin" className="flex-1">
              Continuer
              <ChevronRight className="ml-2 h-4 w-4" />
            </Button>
          </div>
        </form>
      )}

      {step === "confirm" && confirmedData && (
        <div className="space-y-5">
          <Card className="bg-muted/20">
            <CardContent className="p-5 space-y-3">
              <h3 className="font-semibold text-foreground">Confirmer le dépôt</h3>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Opérateur</span>
                  <span className="font-medium text-foreground">{selectedProvider?.label}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Téléphone</span>
                  <span className="font-mono text-foreground">{confirmedData.phone}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Montant</span>
                  <span className="font-bold text-primary text-lg">
                    {formatXOF(confirmedData.amountXof)}
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>

          <div className="flex items-start gap-3 rounded-lg border border-yellow-500/30 bg-yellow-500/5 p-4">
            <Smartphone className="h-5 w-5 text-yellow-400 shrink-0" />
            <p className="text-sm text-yellow-300">
              Vous allez recevoir une demande de confirmation sur votre téléphone mobile.
              Approuvez la transaction dans votre application Mobile Money.
            </p>
          </div>

          <div className="flex gap-3">
            <Button variant="outline" className="flex-1" onClick={() => setStep("form")}>
              Retour
            </Button>
            <Button
              variant="benin"
              className="flex-1"
              onClick={handleConfirm}
              disabled={deposit.isPending}
            >
              {deposit.isPending ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  En cours...
                </>
              ) : (
                "Confirmer le dépôt"
              )}
            </Button>
          </div>
        </div>
      )}

      {step === "otp" && (
        <div className="space-y-5">
          <div className="text-center">
            <Smartphone className="h-12 w-12 text-primary mx-auto mb-3" />
            <h3 className="font-semibold text-foreground mb-1">Code OTP requis</h3>
            <p className="text-sm text-muted-foreground">
              Entrez le code à 6 chiffres reçu par SMS sur votre téléphone.
            </p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="otp">Code OTP</Label>
            <Input
              id="otp"
              type="text"
              placeholder="123456"
              maxLength={6}
              className="text-center text-xl font-mono tracking-widest"
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
            />
          </div>

          <Button
            variant="benin"
            className="w-full"
            onClick={handleOtpConfirm}
            disabled={otp.length < 4 || confirmDeposit.isPending}
          >
            {confirmDeposit.isPending ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Confirmation...
              </>
            ) : (
              "Valider"
            )}
          </Button>
        </div>
      )}

      {step === "success" && (
        <div className="text-center space-y-4 py-4">
          <div className="inline-flex h-16 w-16 rounded-full bg-benin-green/20 items-center justify-center mx-auto">
            <CheckCircle2 className="h-8 w-8 text-benin-green" />
          </div>
          <div>
            <h3 className="font-semibold text-foreground mb-1">Dépôt en cours de traitement</h3>
            <p className="text-sm text-muted-foreground">
              Votre dépôt de {confirmedData ? formatXOF(confirmedData.amountXof) : ""} sera
              crédité dans quelques minutes.
            </p>
          </div>
          <Button variant="benin" className="w-full" onClick={onComplete}>
            Terminer
          </Button>
        </div>
      )}
    </div>
  );
}
