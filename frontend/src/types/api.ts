// Base API response wrapper
export interface ApiResponse<T> {
  data: T;
  message: string;
  success: boolean;
}

export interface PaginatedResponse<T> {
  data: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface ApiError {
  message: string;
  code: string;
  details?: Record<string, string[]>;
}

// Auth
export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  accessToken: string;
  refreshToken: string;
  expiresIn: number;
  user: {
    id: string;
    email: string;
    role: "investor" | "admin" | "regulator";
    kycStatus: string;
  };
}

export interface RegisterRequest {
  email: string;
  password: string;
  firstName: string;
  lastName: string;
  phone?: string;
  country: string;
}

// Portfolio
export interface PortfolioSummary {
  totalValueXof: number;
  totalCostXof: number;
  unrealizedPnlXof: number;
  unrealizedPnlPercent: number;
  totalDividendsXof: number;
  holdings: Holding[];
}

export interface Holding {
  assetId: string;
  assetType: "property" | "bond";
  assetName: string;
  tokenSymbol: string;
  quantity: number;
  averageCostXof: number;
  currentPriceXof: number;
  currentValueXof: number;
  unrealizedPnlXof: number;
  unrealizedPnlPercent: number;
  yield: number;
  lastDividendDate: string | null;
  lastDividendAmountXof: number | null;
}

export interface DividendRecord {
  id: string;
  assetId: string;
  assetName: string;
  amountXof: number;
  paymentDate: string;
  status: "paid" | "pending" | "failed";
}

// Admin
export interface AdminStats {
  totalInvestors: number;
  activeInvestors: number;
  pendingKycCount: number;
  totalVolumeXof: number;
  activeAmlAlerts: number;
  contractsHealthy: number;
  contractsTotal: number;
}

export interface ContractInfo {
  name: string;
  address: string;
  status: "active" | "paused" | "deprecated";
  lastTransactionAt: string | null;
  lastTransactionHash: string | null;
  totalSupply: number;
  holdersCount: number;
}

export interface AmlAlert {
  id: string;
  investorId: string;
  investorName: string;
  alertType: "large_transaction" | "rapid_trading" | "unusual_pattern" | "watchlist_match";
  severity: "low" | "medium" | "high" | "critical";
  description: string;
  transactionHash: string | null;
  amountXof: number | null;
  createdAt: string;
  status: "open" | "under_review" | "resolved" | "escalated";
  reviewedBy: string | null;
}

export interface DailyReport {
  date: string;
  totalTransactions: number;
  totalVolumeXof: number;
  newInvestors: number;
  dividendsPaidXof: number;
  amlAlertsRaised: number;
  topAssets: Array<{ assetId: string; assetName: string; volumeXof: number }>;
}

export interface VolumeDataPoint {
  date: string;
  volumeXof: number;
  transactionCount: number;
}
