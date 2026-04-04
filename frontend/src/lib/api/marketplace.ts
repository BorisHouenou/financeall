import apiClient from "./client";
import type { ApiResponse, PaginatedResponse, PortfolioSummary, DividendRecord } from "@/types/api";
import type { Property, Bond, Order, PlaceOrderRequest, OrderBook, CommodityFilter } from "@/types/marketplace";

export interface MarketplaceFilters {
  type?: CommodityFilter;
  minYield?: number;
  maxPrice?: number;
  status?: string;
  page?: number;
  pageSize?: number;
  search?: string;
}

export const marketplaceApi = {
  async getProperties(filters: MarketplaceFilters = {}): Promise<PaginatedResponse<Property>> {
    const res = await apiClient.get<ApiResponse<PaginatedResponse<Property>>>(
      "/marketplace/properties",
      { params: filters }
    );
    return res.data.data;
  },

  async getProperty(id: string): Promise<Property> {
    const res = await apiClient.get<ApiResponse<Property>>(`/marketplace/properties/${id}`);
    return res.data.data;
  },

  async getBonds(filters: MarketplaceFilters = {}): Promise<PaginatedResponse<Bond>> {
    const res = await apiClient.get<ApiResponse<PaginatedResponse<Bond>>>(
      "/marketplace/bonds",
      { params: filters }
    );
    return res.data.data;
  },

  async getBond(id: string): Promise<Bond> {
    const res = await apiClient.get<ApiResponse<Bond>>(`/marketplace/bonds/${id}`);
    return res.data.data;
  },

  async placeOrder(data: PlaceOrderRequest): Promise<Order> {
    const res = await apiClient.post<ApiResponse<Order>>("/marketplace/orders", data);
    return res.data.data;
  },

  async cancelOrder(orderId: string): Promise<void> {
    await apiClient.delete(`/marketplace/orders/${orderId}`);
  },

  async getMyOrders(status?: string): Promise<Order[]> {
    const res = await apiClient.get<ApiResponse<Order[]>>("/marketplace/orders/mine", {
      params: status ? { status } : undefined,
    });
    return res.data.data;
  },

  async getOrderBook(assetId: string): Promise<OrderBook> {
    const res = await apiClient.get<ApiResponse<OrderBook>>(
      `/marketplace/assets/${assetId}/orderbook`
    );
    return res.data.data;
  },

  async getPortfolio(): Promise<PortfolioSummary> {
    const res = await apiClient.get<ApiResponse<PortfolioSummary>>("/investor/portfolio");
    return res.data.data;
  },

  async getDividendHistory(page = 1, pageSize = 20): Promise<PaginatedResponse<DividendRecord>> {
    const res = await apiClient.get<ApiResponse<PaginatedResponse<DividendRecord>>>(
      "/investor/dividends",
      { params: { page, pageSize } }
    );
    return res.data.data;
  },
};
