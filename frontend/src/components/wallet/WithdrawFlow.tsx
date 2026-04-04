"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { CheckCircle2, Loader2, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import { withdrawSchema, type WithdrawFormData } from "@/lib/utils/validation";
import { useWithdraw } from "@/lib/hooks/useWallet";
import { formatXOF } from "@/lib/utils/currency";
import { cn } from "@/lib/utils/cn";

interface WithdrawFlowProps {
  availableXof: number;
  onComplete?: () => void;
  onCancel?: () => void;
}

const PROVIDERS = [
  { value: "mtn", label: "MTN Mobile Money", color: "bg-yellow-500" },
  { value: "moov", label: "Moov Money", color: "bg-blue-500" },
  { value: "celtiis", label: "Celtiis Cash", color: "bg-orange-500" },
] as const;

export function WithdrawFlow({ availableXof, onComplete, onCancel }: WithdrawFlowProps) {
  const [success, setSuccess] = useState(false);
  const withdraw = useWithdraw();

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<WithdrawFormData>({
    resolver: zodResolver(withdrawSchema),
    defaultValues: { phone: "", amountXof: 0, provider: "mtn", pin: "" },
  });

  const provider = watch("provider");
  const amount = watch("amountXof");

  async function onSubmit(data: WithdrawFormData) {
    try {
      await withdraw.mutateAsync(data);
      setSuccess(true);
    } catch {
      // error handled by hook
    }
  }

  if (success) {
    return (
      <div className="text-center space-y-4 py-4">
        <div className="inline-flex h-16 w-16 rounded-full bg-benin-green/20 items-center justify-center mx-auto">
          <CheckCircle2 className="h-8 w-8 text-benin-green" />
        </div>
        <div>
          <h3 className="font-semibold text-foreground mb-1">Retrait initié</h3>
          <p className="text-sm text-muted-foreground">
            Votre retrait de {formatXOF(amount)} sera traité dans quelques minutes.
          </p>
        </div>
        <Button variant="benin" className="w-full" onClick={onComplete}>
          Terminer
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
      {/* Available balance */}
      <Card className="bg-muted/20">
        <CardContent className="p-4 flex justify-between items-center">
          <span className="text-sm text-muted-foreground">Solde disponible</span>
          <span className="font-bold text-primary">{formatXOF(availableXof)}</span>
        </CardContent>
      </Card>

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
                "flex flex-col items-center gap-2 rounded-lg border-2 p-3 transition-colors",
                provider === p.value ? "border-primary bg-primary/5" : "border-border hover:border-border/80"
              )}
            >
              <div className={cn("h-6 w-6 rounded-full", p.color)} />
              <span className="text-xs font-medium">{p.label.split(" ")[0]}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Phone */}
      <div className="space-y-1.5">
        <Label htmlFor="w-phone">Numéro de téléphone</Label>
        <Input id="w-phone" type="tel" placeholder="+22991234567" {...register("phone")} />
        {errors.phone && <p className="text-xs text-destructive">{errors.phone.message}</p>}
      </div>

      {/* Amount */}
      <div className="space-y-1.5">
        <Label htmlFor="w-amount">Montant (XOF)</Label>
        <Input
          id="w-amount"
          type="number"
          min="1000"
          step="1000"
          {...register("amountXof", { valueAsNumber: true })}
        />
        {errors.amountXof && <p className="text-xs text-destructive">{errors.amountXof.message}</p>}
        <div className="flex gap-2 flex-wrap">
          {[10000, 25000, 50000].map((amt) => (
            <button
              key={amt}
              type="button"
              onClick={() => setValue("amountXof", Math.min(amt, availableXof))}
              className="rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:border-primary hover:text-primary transition-colors"
            >
              {formatXOF(amt)}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setValue("amountXof", availableXof)}
            className="rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:border-primary hover:text-primary transition-colors"
          >
            Tout retirer
          </button>
        </div>
      </div>

      {/* PIN */}
      <div className="space-y-1.5">
        <Label htmlFor="w-pin" className="flex items-center gap-2">
          <Lock className="h-4 w-4" />
          PIN de confirmation (4 chiffres)
        </Label>
        <Input
          id="w-pin"
          type="password"
          maxLength={4}
          placeholder="••••"
          className="text-center text-xl tracking-widest font-mono"
          {...register("pin")}
        />
        {errors.pin && <p className="text-xs text-destructive">{errors.pin.message}</p>}
      </div>

      <div className="flex gap-3">
        <Button type="button" variant="outline" className="flex-1" onClick={onCancel}>
          Annuler
        </Button>
        <Button
          type="submit"
          className="flex-1 bg-destructive hover:bg-destructive/90 text-destructive-foreground"
          disabled={withdraw.isPending}
        >
          {withdraw.isPending ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Traitement...
            </>
          ) : (
            "Confirmer le retrait"
          )}
        </Button>
      </div>
    </form>
  );
}
