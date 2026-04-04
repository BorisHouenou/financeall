"use client";

import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, AlertCircle, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { orderFormSchema, type OrderFormData } from "@/lib/utils/validation";
import { usePlaceOrder } from "@/lib/hooks/useMarketplace";
import { formatXOF, formatPercent } from "@/lib/utils/currency";
import { useMarketplaceStore } from "@/lib/store/marketplaceStore";
import type { Asset, Property, Bond } from "@/types/marketplace";
import { cn } from "@/lib/utils/cn";

interface OrderFormProps {
  asset: Asset;
  onSuccess?: () => void;
  onCancel?: () => void;
}

function isProperty(asset: Asset): asset is Property {
  return asset.assetType === "property";
}

export function OrderForm({ asset, onSuccess, onCancel }: OrderFormProps) {
  const { orderForm, updateOrderForm } = useMarketplaceStore();
  const placeOrder = usePlaceOrder();

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<OrderFormData>({
    resolver: zodResolver(orderFormSchema),
    defaultValues: {
      side: orderForm.side,
      quantity: 1,
      pricePerTokenXof: asset.pricePerTokenXof,
      agreedToDvp: false,
    },
  });

  const quantity = watch("quantity") ?? 0;
  const price = watch("pricePerTokenXof") ?? asset.pricePerTokenXof;
  const side = watch("side");
  const agreedToDvp = watch("agreedToDvp");

  const totalXof = quantity * price;
  const fee = totalXof * 0.005; // 0.5% fee
  const netTotal = side === "buy" ? totalXof + fee : totalXof - fee;

  useEffect(() => {
    setValue("side", orderForm.side);
    setValue("pricePerTokenXof", asset.pricePerTokenXof);
  }, [orderForm.side, asset.pricePerTokenXof, setValue]);

  async function onSubmit(data: OrderFormData) {
    await placeOrder.mutateAsync({
      assetId: asset.id,
      assetType: asset.assetType,
      side: data.side,
      quantity: data.quantity,
      pricePerTokenXof: data.pricePerTokenXof,
    });
    onSuccess?.();
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
      {/* Asset summary */}
      <Card className="bg-muted/30 border-border/50">
        <CardContent className="p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="font-medium text-foreground text-sm line-clamp-1">{asset.name}</h3>
              <p className="text-xs text-muted-foreground mt-0.5">{asset.tokenSymbol}</p>
            </div>
            <Badge variant={isProperty(asset) ? "success" : "info"} className="shrink-0">
              {isProperty(asset) ? "Immobilier" : "Obligation"}
            </Badge>
          </div>
          <Separator className="my-3" />
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <span className="text-muted-foreground">Prix actuel</span>
              <p className="font-semibold text-foreground">{formatXOF(asset.pricePerTokenXof)}</p>
            </div>
            {isProperty(asset) ? (
              <div>
                <span className="text-muted-foreground">Rendement</span>
                <p className="font-semibold text-benin-yellow">
                  {formatPercent(asset.annualYieldPercent)}
                </p>
              </div>
            ) : (
              <div>
                <span className="text-muted-foreground">Coupon</span>
                <p className="font-semibold text-benin-yellow">
                  {formatPercent((asset as Bond).couponRatePercent)}
                </p>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Side selector */}
      <div className="space-y-1.5">
        <Label>Sens de l&apos;ordre</Label>
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => { setValue("side", "buy"); updateOrderForm({ side: "buy" }); }}
            className={cn(
              "rounded-md border-2 py-2.5 text-sm font-medium transition-colors",
              side === "buy"
                ? "border-benin-green bg-benin-green/10 text-benin-green"
                : "border-border text-muted-foreground hover:border-border/80"
            )}
          >
            Acheter
          </button>
          <button
            type="button"
            onClick={() => { setValue("side", "sell"); updateOrderForm({ side: "sell" }); }}
            className={cn(
              "rounded-md border-2 py-2.5 text-sm font-medium transition-colors",
              side === "sell"
                ? "border-destructive bg-destructive/10 text-destructive"
                : "border-border text-muted-foreground hover:border-border/80"
            )}
          >
            Vendre
          </button>
        </div>
      </div>

      {/* Quantity */}
      <div className="space-y-1.5">
        <Label htmlFor="quantity">Quantité de tokens</Label>
        <Input
          id="quantity"
          type="number"
          min="1"
          step="1"
          {...register("quantity", { valueAsNumber: true })}
        />
        {errors.quantity && (
          <p className="text-xs text-destructive">{errors.quantity.message}</p>
        )}
        <p className="text-xs text-muted-foreground">
          Disponible : {asset.availableTokens.toLocaleString("fr-FR")} tokens
        </p>
      </div>

      {/* Price (limit order) */}
      <div className="space-y-1.5">
        <Label htmlFor="pricePerToken">Prix par token (XOF)</Label>
        <Input
          id="pricePerToken"
          type="number"
          min="0"
          {...register("pricePerTokenXof", { valueAsNumber: true })}
        />
        {errors.pricePerTokenXof && (
          <p className="text-xs text-destructive">{errors.pricePerTokenXof.message}</p>
        )}
      </div>

      {/* Order summary */}
      <Card className="bg-muted/20">
        <CardContent className="p-4 space-y-2 text-sm">
          <div className="flex justify-between">
            <span className="text-muted-foreground">Sous-total</span>
            <span className="text-foreground">{formatXOF(totalXof)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">Frais (0,5%)</span>
            <span className="text-foreground">{formatXOF(fee)}</span>
          </div>
          <Separator />
          <div className="flex justify-between font-semibold">
            <span className="text-foreground">
              {side === "buy" ? "Total à payer" : "Total à recevoir"}
            </span>
            <span className="text-primary">{formatXOF(netTotal)}</span>
          </div>
        </CardContent>
      </Card>

      {/* DvP notice */}
      <Card className="border-blue-500/30 bg-blue-500/5">
        <CardContent className="flex gap-3 p-4">
          <Info className="h-4 w-4 text-blue-400 shrink-0 mt-0.5" />
          <p className="text-xs text-blue-300">
            <span className="font-medium">Règlement DvP :</span> Vos fonds seront bloqués dans
            le smart contract jusqu&apos;à la livraison des tokens. L&apos;échange est atomique
            et garanti par le contrat.
          </p>
        </CardContent>
      </Card>

      {/* DvP agreement */}
      <div className="flex items-start gap-3">
        <Checkbox
          id="agreedToDvp"
          checked={agreedToDvp}
          onCheckedChange={(checked) => setValue("agreedToDvp", checked === true)}
        />
        <label htmlFor="agreedToDvp" className="text-sm text-muted-foreground cursor-pointer">
          J&apos;accepte le mécanisme de règlement DvP et je comprends que mes fonds seront
          bloqués jusqu&apos;à la livraison des tokens.
        </label>
      </div>
      {errors.agreedToDvp && (
        <p className="text-xs text-destructive flex items-center gap-1">
          <AlertCircle className="h-3 w-3" />
          {errors.agreedToDvp.message}
        </p>
      )}

      {/* Actions */}
      <div className="flex gap-3">
        <Button
          type="button"
          variant="outline"
          className="flex-1"
          onClick={onCancel}
        >
          Annuler
        </Button>
        <Button
          type="submit"
          className={cn(
            "flex-1",
            side === "sell" ? "bg-destructive hover:bg-destructive/90 text-destructive-foreground" : "benin-gradient text-white"
          )}
          disabled={isSubmitting || placeOrder.isPending}
        >
          {isSubmitting || placeOrder.isPending ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              En cours...
            </>
          ) : (
            `Confirmer ${side === "buy" ? "l'achat" : "la vente"}`
          )}
        </Button>
      </div>
    </form>
  );
}
