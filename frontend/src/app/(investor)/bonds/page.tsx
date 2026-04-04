"use client";

import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { BondCard } from "@/components/marketplace/BondCard";
import { OrderForm } from "@/components/marketplace/OrderForm";
import { OrderBook } from "@/components/marketplace/OrderBook";
import { useBonds } from "@/lib/hooks/useMarketplace";
import { useMarketplaceStore } from "@/lib/store/marketplaceStore";
import type { Bond } from "@/types/marketplace";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function BondsPage() {
  const { selectedAsset, isOrderDrawerOpen, openOrderDrawer, closeOrderDrawer } =
    useMarketplaceStore();
  const [orderSide, setOrderSide] = useState<"buy" | "sell">("buy");

  const { data: allBonds, isLoading } = useBonds({});
  const govBonds = allBonds?.data.filter((b) => b.bondType === "government") ?? [];
  const munisBonds = allBonds?.data.filter((b) => b.bondType === "municipal") ?? [];
  const corpBonds = allBonds?.data.filter((b) => b.bondType === "corporate") ?? [];

  function handleBuy(bond: Bond) {
    setOrderSide("buy");
    openOrderDrawer(bond, "buy");
  }

  function handleSell(bond: Bond) {
    setOrderSide("sell");
    openOrderDrawer(bond, "sell");
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <h1 className="text-2xl font-bold text-foreground">Obligations</h1>

      <Tabs defaultValue="government">
        <TabsList>
          <TabsTrigger value="government">
            Gouvernement ({govBonds.length})
          </TabsTrigger>
          <TabsTrigger value="municipal">
            Municipales ({munisBonds.length})
          </TabsTrigger>
          <TabsTrigger value="corporate">
            Entreprises ({corpBonds.length})
          </TabsTrigger>
        </TabsList>

        {["government", "municipal", "corporate"].map((type) => {
          const bonds =
            type === "government" ? govBonds : type === "municipal" ? munisBonds : corpBonds;

          return (
            <TabsContent key={type} value={type}>
              {isLoading ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                  {Array.from({ length: 4 }).map((_, i) => (
                    <Skeleton key={i} className="h-80 rounded-lg" />
                  ))}
                </div>
              ) : bonds.length === 0 ? (
                <div className="flex items-center justify-center py-16">
                  <p className="text-sm text-muted-foreground">
                    Aucune obligation disponible dans cette catégorie
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 mt-4">
                  {bonds.map((bond) => (
                    <BondCard
                      key={bond.id}
                      bond={bond}
                      onBuy={handleBuy}
                      onSell={handleSell}
                    />
                  ))}
                </div>
              )}
            </TabsContent>
          );
        })}
      </Tabs>

      {/* Order Dialog */}
      <Dialog open={isOrderDrawerOpen} onOpenChange={(open) => !open && closeOrderDrawer()}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {orderSide === "buy" ? "Acheter des obligations" : "Vendre des obligations"}
            </DialogTitle>
          </DialogHeader>
          {selectedAsset && (
            <div className="grid md:grid-cols-2 gap-6">
              <OrderForm
                asset={selectedAsset}
                onSuccess={closeOrderDrawer}
                onCancel={closeOrderDrawer}
              />
              <div>
                <h3 className="text-sm font-medium text-foreground mb-3">Carnet d&apos;ordres</h3>
                <OrderBook assetId={selectedAsset.id} />
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
