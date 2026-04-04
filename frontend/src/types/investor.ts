export enum KycStatus {
  PENDING = "PENDING",
  IDENTITY_SUBMITTED = "IDENTITY_SUBMITTED",
  RAVIP_VERIFIED = "RAVIP_VERIFIED",
  CONSULAR_CONFIRMED = "CONSULAR_CONFIRMED",
  ACTIVE = "ACTIVE",
  REJECTED = "REJECTED",
  SUSPENDED = "SUSPENDED",
}

export enum ConsulateLocation {
  PARIS = "Paris, France",
  BRUXELLES = "Bruxelles, Belgique",
  WASHINGTON = "Washington D.C., USA",
  BERLIN = "Berlin, Allemagne",
  ABIDJAN = "Abidjan, Côte d'Ivoire",
  LAGOS = "Lagos, Nigeria",
  ACCRA = "Accra, Ghana",
  DAKAR = "Dakar, Sénégal",
  ROME = "Rome, Italie",
  BEIJING = "Beijing, Chine",
  NEW_YORK = "New York, USA",
  LONDON = "Londres, Royaume-Uni",
  MONTREAL = "Montréal, Canada",
}

export enum Nationality {
  BENINOIS = "Béninois(e)",
  TOGOLAIS = "Togolais(e)",
  SENEGALAIS = "Sénégalais(e)",
  IVOIRIEN = "Ivoirien(ne)",
  BURKINABE = "Burkinabé",
  MALIEN = "Malien(ne)",
  NIGERIEN = "Nigérien(ne)",
  GUINEEN = "Guinéen(ne)",
  ANOTHER = "Autre nationalité",
}

export interface PersonalInfo {
  firstName: string;
  lastName: string;
  dateOfBirth: string;
  nationality: string;
  passportNumber: string;
  passportExpiry: string;
  consulate: ConsulateLocation;
  phone: string;
  address: string;
  city: string;
  country: string;
}

export interface RavipVerification {
  nationalIdNumber: string;
  verificationStatus: "pending" | "verified" | "failed";
  verifiedAt: string | null;
  failureReason: string | null;
}

export interface ConsularConfirmation {
  method: "upload" | "in_person";
  certificateUrl: string | null;
  confirmedAt: string | null;
  consulateReference: string | null;
}

export interface Investor {
  id: string;
  email: string;
  firstName: string;
  lastName: string;
  phone: string | null;
  kycStatus: KycStatus;
  walletAddress: string | null;
  createdAt: string;
  updatedAt: string;
  personalInfo: PersonalInfo | null;
  ravipVerification: RavipVerification | null;
  consularConfirmation: ConsularConfirmation | null;
  country: string;
  totalInvestedXof: number;
  joinedAt: string;
}

export interface InvestorListItem {
  id: string;
  email: string;
  firstName: string;
  lastName: string;
  kycStatus: KycStatus;
  country: string;
  totalInvestedXof: number;
  joinedAt: string;
  lastActiveAt: string;
  walletAddress: string | null;
  amlFlags: number;
}
