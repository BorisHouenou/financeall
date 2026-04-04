import apiClient from "./client";
import type { ApiResponse, PaginatedResponse, AdminStats, ContractInfo, AmlAlert, DailyReport, VolumeDataPoint } from "@/types/api";
import type { Investor, InvestorListItem, KycStatus } from "@/types/investor";

export interface InvestorListFilters {
  page?: number;
  pageSize?: number;
  search?: string;
  kycStatus?: KycStatus | "";
  country?: string;
  sortBy?: "joinedAt" | "totalInvested" | "lastActive";
  sortOrder?: "asc" | "desc";
}

export const adminApi = {
  async getStats(): Promise<AdminStats> {
    const res = await apiClient.get<ApiResponse<AdminStats>>("/admin/stats");
    return res.data.data;
  },

  async getInvestors(
    filters: InvestorListFilters = {}
  ): Promise<PaginatedResponse<InvestorListItem>> {
    const res = await apiClient.get<ApiResponse<PaginatedResponse<InvestorListItem>>>(
      "/admin/investors",
      { params: filters }
    );
    return res.data.data;
  },

  async getInvestor(id: string): Promise<Investor> {
    const res = await apiClient.get<ApiResponse<Investor>>(`/admin/investors/${id}`);
    return res.data.data;
  },

  async updateKycStatus(
    investorId: string,
    status: KycStatus,
    reason?: string
  ): Promise<void> {
    await apiClient.patch(`/admin/investors/${investorId}/kyc-status`, { status, reason });
  },

  async suspendInvestor(investorId: string, reason: string): Promise<void> {
    await apiClient.post(`/admin/investors/${investorId}/suspend`, { reason });
  },

  async unsuspendInvestor(investorId: string): Promise<void> {
    await apiClient.post(`/admin/investors/${investorId}/unsuspend`);
  },

  async getContracts(): Promise<ContractInfo[]> {
    const res = await apiClient.get<ApiResponse<ContractInfo[]>>("/admin/contracts");
    return res.data.data;
  },

  async pauseContract(contractAddress: string, reason: string): Promise<void> {
    await apiClient.post(`/admin/contracts/${contractAddress}/pause`, { reason });
  },

  async unpauseContract(contractAddress: string): Promise<void> {
    await apiClient.post(`/admin/contracts/${contractAddress}/unpause`);
  },

  async getAmlAlerts(
    status?: "open" | "under_review" | "resolved" | "escalated"
  ): Promise<AmlAlert[]> {
    const res = await apiClient.get<ApiResponse<AmlAlert[]>>("/admin/aml-alerts", {
      params: status ? { status } : undefined,
    });
    return res.data.data;
  },

  async reviewAmlAlert(
    alertId: string,
    action: "resolve" | "escalate" | "dismiss",
    notes?: string
  ): Promise<void> {
    await apiClient.patch(`/admin/aml-alerts/${alertId}`, { action, notes });
  },

  async getVolumeHistory(days = 30): Promise<VolumeDataPoint[]> {
    const res = await apiClient.get<ApiResponse<VolumeDataPoint[]>>("/admin/volume-history", {
      params: { days },
    });
    return res.data.data;
  },

  async getDailyReport(date: string): Promise<DailyReport> {
    const res = await apiClient.get<ApiResponse<DailyReport>>("/admin/reports/daily", {
      params: { date },
    });
    return res.data.data;
  },

  async exportReport(
    type: "daily" | "monthly",
    date: string,
    format: "json" | "iso20022" | "csv"
  ): Promise<Blob> {
    const res = await apiClient.get("/admin/reports/export", {
      params: { type, date, format },
      responseType: "blob",
    });
    return res.data as Blob;
  },

  async runAmlBatchScreen(opts: {
    dryRun?: boolean;
    maxInvestors?: number;
  }): Promise<{
    screened: number;
    hits: number;
    flagged: number;
    dry_run: boolean;
    hit_investor_ids: string[];
  }> {
    const res = await apiClient.post<
      ApiResponse<{
        screened: number;
        hits: number;
        flagged: number;
        dry_run: boolean;
        hit_investor_ids: string[];
      }>
    >("/admin/aml/batch-screen", {
      dry_run: opts.dryRun ?? false,
      max_investors: opts.maxInvestors ?? 500,
    });
    return res.data.data;
  },

  async eraseInvestor(investorId: string): Promise<{ erased_at: string }> {
    const res = await apiClient.delete<ApiResponse<{ erased_at: string }>>(
      `/admin/users/${investorId}/erase`
    );
    return res.data.data;
  },

  async submitRtgsBatch(
    obligations: Array<{
      end_to_end_id: string;
      amount_xof: number;
      debtor_bic: string;
      debtor_iban: string;
      debtor_name: string;
      creditor_bic: string;
      creditor_iban: string;
      creditor_name: string;
      remittance_info?: string;
    }>,
    valueDate?: string
  ): Promise<{
    msg_id: string;
    status: string;
    submitted_at: string;
    transfer_count: number;
    error: string | null;
  }> {
    const res = await apiClient.post<
      ApiResponse<{
        msg_id: string;
        status: string;
        submitted_at: string;
        transfer_count: number;
        error: string | null;
      }>
    >("/admin/rtgs/submit-batch", {
      obligations,
      value_date: valueDate,
    });
    return res.data.data;
  },
};
