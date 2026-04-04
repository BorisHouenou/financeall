import apiClient, { uploadFile } from "./client";
import type { ApiResponse } from "@/types/api";
import type { Investor, PersonalInfo, RavipVerification } from "@/types/investor";
import type { RegisterRequest, LoginRequest, LoginResponse } from "@/types/api";

export const authApi = {
  async login(data: LoginRequest): Promise<LoginResponse> {
    const res = await apiClient.post<ApiResponse<LoginResponse>>("/auth/login", data);
    return res.data.data;
  },

  async register(data: RegisterRequest): Promise<{ userId: string }> {
    const res = await apiClient.post<ApiResponse<{ userId: string }>>("/auth/register", data);
    return res.data.data;
  },

  async logout(): Promise<void> {
    await apiClient.post("/auth/logout");
  },

  async refreshToken(refreshToken: string): Promise<{ accessToken: string }> {
    const res = await apiClient.post<ApiResponse<{ accessToken: string }>>(
      "/auth/refresh",
      { refreshToken }
    );
    return res.data.data;
  },
};

export const investorApi = {
  async getProfile(): Promise<Investor> {
    const res = await apiClient.get<ApiResponse<Investor>>("/investor/profile");
    return res.data.data;
  },

  async updateProfile(data: Partial<Investor>): Promise<Investor> {
    const res = await apiClient.patch<ApiResponse<Investor>>("/investor/profile", data);
    return res.data.data;
  },

  // KYC Step 1: submit personal info
  async submitPersonalInfo(data: PersonalInfo): Promise<{ step: string }> {
    const res = await apiClient.post<ApiResponse<{ step: string }>>(
      "/investor/kyc/personal-info",
      data
    );
    return res.data.data;
  },

  // KYC Step 2: submit RAVIP national ID for verification
  async submitRavipVerification(nationalIdNumber: string): Promise<RavipVerification> {
    const res = await apiClient.post<ApiResponse<RavipVerification>>(
      "/investor/kyc/ravip-verify",
      { nationalIdNumber }
    );
    return res.data.data;
  },

  // KYC Step 2: poll RAVIP verification status
  async getRavipStatus(): Promise<RavipVerification> {
    const res = await apiClient.get<ApiResponse<RavipVerification>>(
      "/investor/kyc/ravip-status"
    );
    return res.data.data;
  },

  // KYC Step 3: upload consular certificate
  async uploadConsularCertificate(file: File, consulateReference?: string): Promise<{ url: string }> {
    const formData = new FormData();
    formData.append("certificate", file);
    if (consulateReference) {
      formData.append("consulateReference", consulateReference);
    }
    const res = await uploadFile("/investor/kyc/consular-upload", formData);
    return res.data.data as { url: string };
  },

  // KYC Step 3: submit in-person appointment
  async submitInPersonAppointment(data: {
    appointmentDate?: string;
    notes?: string;
    consulateReference?: string;
  }): Promise<void> {
    await apiClient.post("/investor/kyc/consular-in-person", data);
  },

  async getKycStatus(): Promise<{ status: string; step: number }> {
    const res = await apiClient.get<ApiResponse<{ status: string; step: number }>>(
      "/investor/kyc/status"
    );
    return res.data.data;
  },
};
