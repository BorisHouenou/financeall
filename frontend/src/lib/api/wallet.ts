import apiClient from "./client";
import type { ApiResponse, PaginatedResponse } from "@/types/api";

export interface WalletBalance {
  availableXof: number;
  pendingXof: number;
  totalXof: number;
  walletAddress: string | null;
}

export type TransactionType =
  | "deposit"
  | "withdrawal"
  | "purchase"
  | "sale"
  | "dividend"
  | "fee"
  | "refund";

export type TransactionStatus = "pending" | "processing" | "completed" | "failed" | "cancelled";

export interface Transaction {
  id: string;
  type: TransactionType;
  amountXof: number;
  feeXof: number;
  netAmountXof: number;
  status: TransactionStatus;
  description: string;
  reference: string | null;
  transactionHash: string | null;
  createdAt: string;
  completedAt: string | null;
  assetName: string | null;
  assetId: string | null;
  phone: string | null;
  provider: string | null;
}

export interface DepositRequest {
  phone: string;
  amountXof: number;
  provider: "mtn" | "moov" | "celtiis";
}

export interface WithdrawRequest {
  phone: string;
  amountXof: number;
  provider: "mtn" | "moov" | "celtiis";
  pin: string;
}

export interface DepositResponse {
  transactionId: string;
  reference: string;
  status: string;
  otpRequired: boolean;
}

export const walletApi = {
  async getBalance(): Promise<WalletBalance> {
    const res = await apiClient.get<ApiResponse<WalletBalance>>("/investor/wallet/balance");
    return res.data.data;
  },

  async deposit(data: DepositRequest): Promise<DepositResponse> {
    const res = await apiClient.post<ApiResponse<DepositResponse>>(
      "/investor/wallet/deposit",
      data
    );
    return res.data.data;
  },

  async confirmDeposit(transactionId: string, otp: string): Promise<{ status: string }> {
    const res = await apiClient.post<ApiResponse<{ status: string }>>(
      `/investor/wallet/deposit/${transactionId}/confirm`,
      { otp }
    );
    return res.data.data;
  },

  async withdraw(data: WithdrawRequest): Promise<{ transactionId: string; status: string }> {
    const res = await apiClient.post<ApiResponse<{ transactionId: string; status: string }>>(
      "/investor/wallet/withdraw",
      data
    );
    return res.data.data;
  },

  async getTransactions(
    page = 1,
    pageSize = 20,
    type?: TransactionType
  ): Promise<PaginatedResponse<Transaction>> {
    const res = await apiClient.get<ApiResponse<PaginatedResponse<Transaction>>>(
      "/investor/wallet/transactions",
      { params: { page, pageSize, ...(type ? { type } : {}) } }
    );
    return res.data.data;
  },

  async getTransaction(id: string): Promise<Transaction> {
    const res = await apiClient.get<ApiResponse<Transaction>>(
      `/investor/wallet/transactions/${id}`
    );
    return res.data.data;
  },
};
