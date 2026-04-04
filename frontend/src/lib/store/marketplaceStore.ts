import { create } from "zustand";
import type { Asset, CommodityFilter, OrderSide } from "@/types/marketplace";

interface OrderFormState {
  side: OrderSide;
  quantity: number;
  pricePerTokenXof: number;
}

interface MarketplaceState {
  selectedAsset: Asset | null;
  isOrderDrawerOpen: boolean;
  commodityFilter: CommodityFilter;
  searchQuery: string;
  orderForm: OrderFormState;
  minYield: number | null;
  maxPriceXof: number | null;

  setSelectedAsset: (asset: Asset | null) => void;
  openOrderDrawer: (asset: Asset, side?: OrderSide) => void;
  closeOrderDrawer: () => void;
  setCommodityFilter: (filter: CommodityFilter) => void;
  setSearchQuery: (query: string) => void;
  updateOrderForm: (updates: Partial<OrderFormState>) => void;
  setMinYield: (value: number | null) => void;
  setMaxPriceXof: (value: number | null) => void;
  resetFilters: () => void;
}

export const useMarketplaceStore = create<MarketplaceState>()((set) => ({
  selectedAsset: null,
  isOrderDrawerOpen: false,
  commodityFilter: "all",
  searchQuery: "",
  orderForm: {
    side: "buy",
    quantity: 1,
    pricePerTokenXof: 0,
  },
  minYield: null,
  maxPriceXof: null,

  setSelectedAsset: (asset) => set({ selectedAsset: asset }),

  openOrderDrawer: (asset, side = "buy") =>
    set({
      selectedAsset: asset,
      isOrderDrawerOpen: true,
      orderForm: {
        side,
        quantity: 1,
        pricePerTokenXof: asset.pricePerTokenXof,
      },
    }),

  closeOrderDrawer: () =>
    set({
      isOrderDrawerOpen: false,
    }),

  setCommodityFilter: (commodityFilter) => set({ commodityFilter }),

  setSearchQuery: (searchQuery) => set({ searchQuery }),

  updateOrderForm: (updates) =>
    set((state) => ({
      orderForm: { ...state.orderForm, ...updates },
    })),

  setMinYield: (minYield) => set({ minYield }),

  setMaxPriceXof: (maxPriceXof) => set({ maxPriceXof }),

  resetFilters: () =>
    set({
      commodityFilter: "all",
      searchQuery: "",
      minYield: null,
      maxPriceXof: null,
    }),
}));
