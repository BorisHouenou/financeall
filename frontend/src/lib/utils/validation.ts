import { z } from "zod";

// Auth schemas
export const loginSchema = z.object({
  email: z.string().email("Adresse email invalide"),
  password: z.string().min(8, "Le mot de passe doit contenir au moins 8 caractères"),
});

export const registerSchema = z
  .object({
    firstName: z.string().min(2, "Prénom requis (min. 2 caractères)"),
    lastName: z.string().min(2, "Nom requis (min. 2 caractères)"),
    email: z.string().email("Adresse email invalide"),
    password: z
      .string()
      .min(8, "Min. 8 caractères")
      .regex(/[A-Z]/, "Doit contenir une majuscule")
      .regex(/[0-9]/, "Doit contenir un chiffre"),
    confirmPassword: z.string(),
    phone: z.string().optional(),
    country: z.string().min(1, "Pays requis"),
    terms: z.boolean().refine((v) => v === true, "Vous devez accepter les conditions"),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Les mots de passe ne correspondent pas",
    path: ["confirmPassword"],
  });

// KYC Step 1 — Personal info
export const personalInfoSchema = z.object({
  firstName: z.string().min(2, "Prénom requis"),
  lastName: z.string().min(2, "Nom requis"),
  dateOfBirth: z
    .string()
    .min(1, "Date de naissance requise")
    .refine((val) => {
      const dob = new Date(val);
      const age = (Date.now() - dob.getTime()) / (365.25 * 24 * 60 * 60 * 1000);
      return age >= 18;
    }, "Vous devez avoir au moins 18 ans"),
  nationality: z.string().min(1, "Nationalité requise"),
  passportNumber: z
    .string()
    .min(6, "Numéro de passeport invalide")
    .max(20, "Numéro de passeport invalide"),
  passportExpiry: z
    .string()
    .min(1, "Date d'expiration requise")
    .refine((val) => new Date(val) > new Date(), "Le passeport est expiré"),
  consulate: z.string().min(1, "Consulat requis"),
  phone: z.string().min(8, "Numéro de téléphone invalide"),
  address: z.string().min(5, "Adresse requise"),
  city: z.string().min(2, "Ville requise"),
  country: z.string().min(1, "Pays requis"),
});

// KYC Step 2 — RAVIP verification
export const ravipSchema = z.object({
  nationalIdNumber: z
    .string()
    .min(8, "Numéro RAVIP invalide")
    .max(20, "Numéro RAVIP invalide")
    .regex(/^[A-Z0-9]+$/i, "Format invalide (lettres et chiffres uniquement)"),
});

// KYC Step 3 — Consular confirmation
export const consularSchema = z.discriminatedUnion("method", [
  z.object({
    method: z.literal("upload"),
    certificate: z.instanceof(File, { message: "Fichier requis" }),
    consulateReference: z.string().optional(),
  }),
  z.object({
    method: z.literal("in_person"),
    appointmentDate: z.string().optional(),
    notes: z.string().optional(),
    consulateReference: z.string().optional(),
  }),
]);

// Order form
export const orderFormSchema = z.object({
  side: z.enum(["buy", "sell"]),
  quantity: z
    .number({ invalid_type_error: "Quantité invalide" })
    .int("Doit être un nombre entier")
    .positive("Doit être positif")
    .max(100_000, "Quantité trop élevée"),
  pricePerTokenXof: z.number().positive("Prix invalide"),
  agreedToDvp: z.boolean().refine((v) => v, "Vous devez accepter le mécanisme DvP"),
});

// Deposit/withdraw forms
export const depositSchema = z.object({
  phone: z
    .string()
    .min(8, "Numéro invalide")
    .regex(/^\+?[0-9]{8,15}$/, "Format: +22991234567"),
  amountXof: z
    .number({ invalid_type_error: "Montant invalide" })
    .min(5000, "Minimum ₣ 5,000 XOF")
    .max(10_000_000, "Maximum ₣ 10,000,000 XOF"),
  provider: z.enum(["mtn", "moov", "celtiis"], {
    errorMap: () => ({ message: "Opérateur requis" }),
  }),
});

export const withdrawSchema = z.object({
  phone: z
    .string()
    .min(8, "Numéro invalide")
    .regex(/^\+?[0-9]{8,15}$/, "Format: +22991234567"),
  amountXof: z
    .number({ invalid_type_error: "Montant invalide" })
    .min(1000, "Minimum ₣ 1,000 XOF"),
  provider: z.enum(["mtn", "moov", "celtiis"], {
    errorMap: () => ({ message: "Opérateur requis" }),
  }),
  pin: z.string().length(4, "Le PIN doit contenir 4 chiffres").regex(/^\d+$/, "Chiffres uniquement"),
});

// Settings / profile
export const profileSchema = z.object({
  firstName: z.string().min(2, "Prénom requis"),
  lastName: z.string().min(2, "Nom requis"),
  phone: z.string().optional(),
  preferredLanguage: z.enum(["fr", "en"]),
  emailNotifications: z.boolean(),
  smsNotifications: z.boolean(),
  dividendAlerts: z.boolean(),
  priceAlerts: z.boolean(),
});

export type LoginFormData = z.infer<typeof loginSchema>;
export type RegisterFormData = z.infer<typeof registerSchema>;
export type PersonalInfoFormData = z.infer<typeof personalInfoSchema>;
export type RavipFormData = z.infer<typeof ravipSchema>;
export type OrderFormData = z.infer<typeof orderFormSchema>;
export type DepositFormData = z.infer<typeof depositSchema>;
export type WithdrawFormData = z.infer<typeof withdrawSchema>;
export type ProfileFormData = z.infer<typeof profileSchema>;
