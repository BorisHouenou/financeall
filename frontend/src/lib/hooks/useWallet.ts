import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { walletApi, type DepositRequest, type WithdrawRequest, type TransactionType } from "@/lib/api/wallet";
import { toast } from "sonner";

export const walletKeys = {
  all: ["wallet"] as const,
  balance: () => [...walletKeys.all, "balance"] as const,
  transactions: (page: number, type?: TransactionType) =>
    [...walletKeys.all, "transactions", page, type] as const,
  transaction: (id: string) => [...walletKeys.all, "transaction", id] as const,
};

export function useWalletBalance() {
  return useQuery({
    queryKey: walletKeys.balance(),
    queryFn: () => walletApi.getBalance(),
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}

export function useTransactions(page = 1, type?: TransactionType) {
  return useQuery({
    queryKey: walletKeys.transactions(page, type),
    queryFn: () => walletApi.getTransactions(page, 20, type),
    staleTime: 30_000,
  });
}

export function useDeposit() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: DepositRequest) => walletApi.deposit(data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: walletKeys.balance() });
      void queryClient.invalidateQueries({ queryKey: [...walletKeys.all, "transactions"] });
    },
    onError: (error: Error) => {
      toast.error(`Dépôt échoué: ${error.message}`);
    },
  });
}

export function useConfirmDeposit() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ transactionId, otp }: { transactionId: string; otp: string }) =>
      walletApi.confirmDeposit(transactionId, otp),
    onSuccess: () => {
      toast.success("Dépôt confirmé avec succès !");
      void queryClient.invalidateQueries({ queryKey: walletKeys.balance() });
      void queryClient.invalidateQueries({ queryKey: [...walletKeys.all, "transactions"] });
    },
    onError: (error: Error) => {
      toast.error(`Confirmation échouée: ${error.message}`);
    },
  });
}

export function useWithdraw() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: WithdrawRequest) => walletApi.withdraw(data),
    onSuccess: () => {
      toast.success("Retrait initié avec succès");
      void queryClient.invalidateQueries({ queryKey: walletKeys.balance() });
      void queryClient.invalidateQueries({ queryKey: [...walletKeys.all, "transactions"] });
    },
    onError: (error: Error) => {
      toast.error(`Retrait échoué: ${error.message}`);
    },
  });
}
