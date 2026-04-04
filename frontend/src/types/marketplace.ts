export type AssetType = "property" | "bond";
export type OrderSide = "buy" | "sell";
export type OrderStatus = "pending" | "filled" | "cancelled" | "partial";

export interface Property {
  id: string;
  name: string;
  description: string;
  location: string;
  city: string;
  country: string;
  assetType: "property";
  tokenSymbol: string;
  contractAddress: string;
  totalTokens: number;
  availableTokens: number;
  pricePerTokenXof: number;
  annualYieldPercent: number;
  totalValueXof: number;
  imageUrl: string | null;
  propertyType: "residential" | "commercial" | "industrial" | "agricultural";
  squareMeters: number | null;
  occupancyRate: number | null;
  lastDividendDate: string | null;
  nextDividendDate: string | null;
  status: "active" | "sold_out" | "coming_soon" | "paused";
  createdAt: string;
}

export interface Bond {
  id: string;
  name: string;
  description: string;
  issuer: string;
  assetType: "bond";
  tokenSymbol: string;
  contractAddress: string;
  totalTokens: number;
  availableTokens: number;
  faceValueXof: number;
  pricePerTokenXof: number;
  couponRatePercent: number;
  maturityDate: string;
  issuanceDate: string;
  couponFrequency: "monthly" | "quarterly" | "semi_annual" | "annual";
  bondType: "government" | "municipal" | "corporate";
  isinCode: string | null;
  creditRating: string | null;
  status: "active" | "sold_out" | "matured" | "paused";
  createdAt: string;
}

export type Asset = Property | Bond;

export interface Order {
  id: string;
  assetId: string;
  assetType: AssetType;
  assetName: string;
  tokenSymbol: string;
  side: OrderSide;
  quantity: number;
  pricePerTokenXof: number;
  totalAmountXof: number;
  status: OrderStatus;
  filledQuantity: number;
  createdAt: string;
  updatedAt: string;
  transactionHash: string | null;
}

export interface PlaceOrderRequest {
  assetId: string;
  assetType: AssetType;
  side: OrderSide;
  quantity: number;
  pricePerTokenXof: number;
}

export interface OrderBookEntry {
  price: number;
  quantity: number;
  totalOrders: number;
}

export interface OrderBook {
  assetId: string;
  bids: OrderBookEntry[];
  asks: OrderBookEntry[];
  lastPrice: number | null;
  volume24h: number;
}

export type CommodityFilter = "all" | "property" | "bond" | "government" | "municipal";
