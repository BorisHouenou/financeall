import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { marketplaceApi, type MarketplaceFilters } from "@/lib/api/marketplace";
import type { PlaceOrderRequest } from "@/types/marketplace";
import { toast } from "sonner";

export const marketplaceKeys = {
  all: ["marketplace"] as const,
  properties: (filters: MarketplaceFilters) => [...marketplaceKeys.all, "properties", filters] as const,
  property: (id: string) => [...marketplaceKeys.all, "property", id] as const,
  bonds: (filters: MarketplaceFilters) => [...marketplaceKeys.all, "bonds", filters] as const,
  bond: (id: string) => [...marketplaceKeys.all, "bond", id] as const,
  orders: () => [...marketplaceKeys.all, "orders"] as const,
  orderBook: (assetId: string) => [...marketplaceKeys.all, "orderbook", assetId] as const,
};

export function useProperties(filters: MarketplaceFilters = {}) {
  return useQuery({
    queryKey: marketplaceKeys.properties(filters),
    queryFn: () => marketplaceApi.getProperties(filters),
    staleTime: 60_000,
  });
}

export function useProperty(id: string) {
  return useQuery({
    queryKey: marketplaceKeys.property(id),
    queryFn: () => marketplaceApi.getProperty(id),
    enabled: Boolean(id),
    staleTime: 60_000,
  });
}

export function useBonds(filters: MarketplaceFilters = {}) {
  return useQuery({
    queryKey: marketplaceKeys.bonds(filters),
    queryFn: () => marketplaceApi.getBonds(filters),
    staleTime: 60_000,
  });
}

export function useBond(id: string) {
  return useQuery({
    queryKey: marketplaceKeys.bond(id),
    queryFn: () => marketplaceApi.getBond(id),
    enabled: Boolean(id),
    staleTime: 60_000,
  });
}

export function useMyOrders() {
  return useQuery({
    queryKey: marketplaceKeys.orders(),
    queryFn: () => marketplaceApi.getMyOrders(),
    staleTime: 30_000,
  });
}

export function useOrderBook(assetId: string) {
  return useQuery({
    queryKey: marketplaceKeys.orderBook(assetId),
    queryFn: () => marketplaceApi.getOrderBook(assetId),
    enabled: Boolean(assetId),
    refetchInterval: 10_000,
  });
}

export function usePlaceOrder() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: PlaceOrderRequest) => marketplaceApi.placeOrder(data),
    onSuccess: () => {
      toast.success("Ordre passé avec succès");
      void queryClient.invalidateQueries({ queryKey: marketplaceKeys.orders() });
      void queryClient.invalidateQueries({ queryKey: ["portfolio"] });
      void queryClient.invalidateQueries({ queryKey: ["wallet"] });
    },
    onError: (error: Error) => {
      toast.error(`Erreur: ${error.message}`);
    },
  });
}

export function useCancelOrder() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (orderId: string) => marketplaceApi.cancelOrder(orderId),
    onSuccess: () => {
      toast.success("Ordre annulé");
      void queryClient.invalidateQueries({ queryKey: marketplaceKeys.orders() });
    },
    onError: (error: Error) => {
      toast.error(`Erreur: ${error.message}`);
    },
  });
}
