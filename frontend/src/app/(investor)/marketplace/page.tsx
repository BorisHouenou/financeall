"use client";

import { useState } from "react";
import { Search, SlidersHorizontal, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { PropertyCard } from "@/components/marketplace/PropertyCard";
import { BondCard } from "@/components/marketplace/BondCard";
import { OrderForm } from "@/components/marketplace/OrderForm";
import { OrderBook } from "@/components/marketplace/OrderBook";
import { useProperties, useBonds } from "@/lib/hooks/useMarketplace";
import { useMarketplaceStore } from "@/lib/store/marketplaceStore";
import type { Asset, Property, Bond } from "@/types/marketplace";

export default function MarketplacePage() {
  const {
    selectedAsset,
    isOrderDrawerOpen,
    searchQuery,
    openOrderDrawer,
    closeOrderDrawer,
    setSearchQuery,
  } = useMarketplaceStore();

  const [orderSide, setOrderSide] = useState<"buy" | "sell">("buy");

  const { data: propertiesData, isLoading: propertiesLoading } = useProperties({
    search: searchQuery || undefined,
  });

  const { data: bondsData, isLoading: bondsLoading } = useBonds({
    search: searchQuery || undefined,
  });

  function handleBuy(asset: Asset) {
    setOrderSide("buy");
    openOrderDrawer(asset, "buy");
  }

  function handleSell(asset: Asset) {
    setOrderSide("sell");
    openOrderDrawer(asset, "sell");
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-foreground">Marché</h1>

        {/* Search */}
        <div className="relative max-w-xs w-full">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Rechercher un actif..."
            className="pl-9 pr-4"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          {searchQuery && (
            <button
              className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              onClick={() => setSearchQuery("")}
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      <Tabs defaultValue="all">
        <TabsList className="mb-6">
          <TabsTrigger value="all">Tous les actifs</TabsTrigger>
          <TabsTrigger value="properties">Immobilier</TabsTrigger>
          <TabsTrigger value="bonds">Obligations</TabsTrigger>
        </TabsList>

        {/* ALL */}
        <TabsContent value="all">
          <div className="space-y-8">
            {/* Properties section */}
            <div>
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-foreground">Propriétés immobilières</h2>
                <span className="text-sm text-muted-foreground">
                  {propertiesData?.total ?? 0} actifs
                </span>
              </div>
              {propertiesLoading ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                  {Array.from({ length: 4 }).map((_, i) => (
                    <Skeleton key={i} className="h-72 rounded-lg" />
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                  {propertiesData?.data.map((property) => (
                    <PropertyCard
                      key={property.id}
                      property={property}
                      onBuy={handleBuy}
                      onSell={handleSell}
                    />
                  ))}
                </div>
              )}
            </div>

            {/* Bonds section */}
            <div>
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-foreground">Obligations gouvernementales</h2>
                <span className="text-sm text-muted-foreground">
                  {bondsData?.total ?? 0} actifs
                </span>
              </div>
              {bondsLoading ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                  {Array.from({ length: 4 }).map((_, i) => (
                    <Skeleton key={i} className="h-80 rounded-lg" />
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                  {bondsData?.data.map((bond) => (
                    <BondCard
                      key={bond.id}
                      bond={bond}
                      onBuy={handleBuy}
                      onSell={handleSell}
                    />
                  ))}
                </div>
              )}
            </div>
          </div>
        </TabsContent>

        {/* PROPERTIES */}
        <TabsContent value="properties">
          {propertiesLoading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {Array.from({ length: 8 }).map((_, i) => (
                <Skeleton key={i} className="h-72 rounded-lg" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {propertiesData?.data.map((property) => (
                <PropertyCard
                  key={property.id}
                  property={property}
                  onBuy={handleBuy}
                  onSell={handleSell}
                />
              ))}
            </div>
          )}
        </TabsContent>

        {/* BONDS */}
        <TabsContent value="bonds">
          {bondsLoading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {Array.from({ length: 8 }).map((_, i) => (
                <Skeleton key={i} className="h-80 rounded-lg" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {bondsData?.data.map((bond) => (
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
      </Tabs>

      {/* Order Dialog */}
      <Dialog open={isOrderDrawerOpen} onOpenChange={(open) => !open && closeOrderDrawer()}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {orderSide === "buy" ? "Acheter des tokens" : "Vendre des tokens"}
            </DialogTitle>
          </DialogHeader>
          {selectedAsset && (
            <div className="grid md:grid-cols-2 gap-6">
              {/* Order form */}
              <div>
                <OrderForm
                  asset={selectedAsset}
                  onSuccess={closeOrderDrawer}
                  onCancel={closeOrderDrawer}
                />
              </div>
              {/* Order book */}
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
