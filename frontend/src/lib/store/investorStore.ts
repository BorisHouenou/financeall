import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Investor } from "@/types/investor";
import { KycStatus } from "@/types/investor";

interface InvestorState {
  investor: Investor | null;
  kycStatus: KycStatus;
  kycStep: number; // 0-3
  isLoading: boolean;
  error: string | null;

  setInvestor: (investor: Investor) => void;
  setKycStatus: (status: KycStatus) => void;
  setKycStep: (step: number) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
  clearInvestor: () => void;
  updateKycStatus: (status: KycStatus) => void;
}

export const useInvestorStore = create<InvestorState>()(
  persist(
    (set) => ({
      investor: null,
      kycStatus: KycStatus.PENDING,
      kycStep: 0,
      isLoading: false,
      error: null,

      setInvestor: (investor) =>
        set({
          investor,
          kycStatus: investor.kycStatus,
        }),

      setKycStatus: (kycStatus) => set({ kycStatus }),

      setKycStep: (kycStep) => set({ kycStep }),

      setLoading: (isLoading) => set({ isLoading }),

      setError: (error) => set({ error }),

      clearInvestor: () =>
        set({
          investor: null,
          kycStatus: KycStatus.PENDING,
          kycStep: 0,
          error: null,
        }),

      updateKycStatus: (status) =>
        set((state) => ({
          kycStatus: status,
          investor: state.investor ? { ...state.investor, kycStatus: status } : null,
        })),
    }),
    {
      name: "financeall-investor",
      partialize: (state) => ({
        investor: state.investor,
        kycStatus: state.kycStatus,
        kycStep: state.kycStep,
      }),
    }
  )
);
