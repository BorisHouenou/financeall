import apiClient from "./client";
import type { ApiResponse, PortfolioSummary } from "@/types/api";

export interface Position {
  assetId: string;
  assetType: "property" | "bond";
  assetName: string;
  tokenSymbol: string;
  quantity: number;
  pricePerTokenXof: number;
  totalValueXof: number;
  costBasisXof: number;
  unrealizedPnlXof: number;
  unrealizedPnlPercent: number;
  realizedPnlXof: number;
}

export const reportsApi = {
  async getPositions(): Promise<Position[]> {
    const res = await apiClient.get<ApiResponse<Position[]>>("/investor/positions");
    return res.data.data;
  },

  async getPortfolioHistory(days = 90): Promise<
    Array<{ date: string; valueXof: number }>
  > {
    const res = await apiClient.get<
      ApiResponse<Array<{ date: string; valueXof: number }>>
    >("/investor/portfolio/history", { params: { days } });
    return res.data.data;
  },

  async getDailyReport(date: string): Promise<{
    date: string;
    portfolioValueXof: number;
    transactionCount: number;
    dividendsReceivedXof: number;
    positions: Position[];
  }> {
    const res = await apiClient.get("/investor/reports/daily", { params: { date } });
    return res.data.data as {
      date: string;
      portfolioValueXof: number;
      transactionCount: number;
      dividendsReceivedXof: number;
      positions: Position[];
    };
  },

  async exportStatement(
    from: string,
    to: string,
    format: "pdf" | "csv"
  ): Promise<Blob> {
    const res = await apiClient.get("/investor/reports/statement", {
      params: { from, to, format },
      responseType: "blob",
    });
    return res.data as Blob;
  },
};
