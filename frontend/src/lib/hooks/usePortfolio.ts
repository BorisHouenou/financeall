import { useQuery } from "@tanstack/react-query";
import { marketplaceApi } from "@/lib/api/marketplace";
import { reportsApi } from "@/lib/api/reports";

export const portfolioKeys = {
  all: ["portfolio"] as const,
  summary: () => [...portfolioKeys.all, "summary"] as const,
  dividends: (page: number) => [...portfolioKeys.all, "dividends", page] as const,
  history: (days: number) => [...portfolioKeys.all, "history", days] as const,
  positions: () => [...portfolioKeys.all, "positions"] as const,
};

export function usePortfolioSummary() {
  return useQuery({
    queryKey: portfolioKeys.summary(),
    queryFn: () => marketplaceApi.getPortfolio(),
    staleTime: 60_000, // 1 minute
    refetchInterval: 5 * 60_000, // refresh every 5 min
  });
}

export function useDividendHistory(page = 1) {
  return useQuery({
    queryKey: portfolioKeys.dividends(page),
    queryFn: () => marketplaceApi.getDividendHistory(page),
    staleTime: 5 * 60_000,
  });
}

export function usePortfolioHistory(days = 90) {
  return useQuery({
    queryKey: portfolioKeys.history(days),
    queryFn: () => reportsApi.getPortfolioHistory(days),
    staleTime: 10 * 60_000,
  });
}

export function usePositions() {
  return useQuery({
    queryKey: portfolioKeys.positions(),
    queryFn: () => reportsApi.getPositions(),
    staleTime: 60_000,
    refetchInterval: 5 * 60_000,
  });
}
