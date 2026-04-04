"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, ArrowRight, CheckCircle2, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { KycStepper } from "@/components/kyc/KycStepper";
import { RavipVerificationForm } from "@/components/kyc/RavipVerificationForm";
import { ConsularConfirmation } from "@/components/kyc/ConsularConfirmation";
import { personalInfoSchema, type PersonalInfoFormData } from "@/lib/utils/validation";
import { investorApi } from "@/lib/api/investors";
import { useInvestorStore } from "@/lib/store/investorStore";
import { KycStatus, ConsulateLocation, Nationality } from "@/types/investor";
import { toast } from "sonner";

const STEP_TITLES = [
  "Informations personnelles",
  "Vérification RAVIP",
  "Confirmation consulaire",
  "Compte activé",
];

const STEP_DESCRIPTIONS = [
  "Renseignez vos informations d'identité pour votre dossier KYC",
  "Vérifiez votre identité via le registre RAVIP national du Bénin",
  "Obtenez la confirmation de votre consulat béninois le plus proche",
  "Votre identité a été vérifiée. Vous pouvez maintenant investir.",
];

export default function KycPage() {
  const router = useRouter();
  const { kycStep, setKycStep, updateKycStatus } = useInvestorStore();
  const [currentStep, setCurrentStep] = useState(kycStep);

  function goToStep(step: number) {
    setCurrentStep(step);
    setKycStep(step);
  }

  return (
    <div className="min-h-screen bg-background">
      <div className="container mx-auto max-w-2xl px-4 py-12">
        {/* Header */}
        <div className="mb-8">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground transition-colors mb-6"
          >
            <ArrowLeft className="h-4 w-4" />
            Retour au tableau de bord
          </Link>
          <h1 className="text-3xl font-bold text-foreground mb-2">Vérification d&apos;identité</h1>
          <p className="text-muted-foreground">
            Complétez votre KYC pour accéder à toutes les fonctionnalités
          </p>
        </div>

        {/* Stepper */}
        <div className="mb-10">
          <KycStepper
            currentStep={currentStep}
            kycStatus={currentStep === 3 ? KycStatus.ACTIVE : KycStatus.PENDING}
          />
        </div>

        {/* Step content */}
        <Card className="glass-card">
          <CardHeader>
            <CardTitle>{STEP_TITLES[currentStep]}</CardTitle>
            <CardDescription>{STEP_DESCRIPTIONS[currentStep]}</CardDescription>
          </CardHeader>
          <CardContent>
            {currentStep === 0 && (
              <PersonalInfoStep
                onNext={() => goToStep(1)}
              />
            )}
            {currentStep === 1 && (
              <div className="space-y-6">
                <RavipVerificationForm onVerified={() => goToStep(2)} />
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-muted-foreground"
                  onClick={() => goToStep(0)}
                >
                  <ArrowLeft className="mr-2 h-4 w-4" />
                  Retour
                </Button>
              </div>
            )}
            {currentStep === 2 && (
              <div className="space-y-6">
                <ConsularConfirmation onConfirmed={() => goToStep(3)} />
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-muted-foreground"
                  onClick={() => goToStep(1)}
                >
                  <ArrowLeft className="mr-2 h-4 w-4" />
                  Retour
                </Button>
              </div>
            )}
            {currentStep === 3 && (
              <ActiveStep onGoToMarket={() => router.push("/marketplace")} />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

// Step 1: Personal Info
function PersonalInfoStep({ onNext }: { onNext: () => void }) {
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<PersonalInfoFormData>({
    resolver: zodResolver(personalInfoSchema),
    defaultValues: {
      firstName: "",
      lastName: "",
      dateOfBirth: "",
      nationality: "",
      passportNumber: "",
      passportExpiry: "",
      consulate: "" as ConsulateLocation,
      phone: "",
      address: "",
      city: "",
      country: "",
    },
  });

  async function onSubmit(data: PersonalInfoFormData) {
    try {
      await investorApi.submitPersonalInfo(data as Parameters<typeof investorApi.submitPersonalInfo>[0]);
      toast.success("Informations enregistrées");
      onNext();
    } catch {
      toast.error("Erreur lors de l'enregistrement. Réessayez.");
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
      {/* Name */}
      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label htmlFor="firstName">Prénom *</Label>
          <Input id="firstName" {...register("firstName")} />
          {errors.firstName && <p className="text-xs text-destructive">{errors.firstName.message}</p>}
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="lastName">Nom *</Label>
          <Input id="lastName" {...register("lastName")} />
          {errors.lastName && <p className="text-xs text-destructive">{errors.lastName.message}</p>}
        </div>
      </div>

      {/* DOB & Nationality */}
      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label htmlFor="dateOfBirth">Date de naissance *</Label>
          <Input id="dateOfBirth" type="date" {...register("dateOfBirth")} />
          {errors.dateOfBirth && <p className="text-xs text-destructive">{errors.dateOfBirth.message}</p>}
        </div>
        <div className="space-y-1.5">
          <Label>Nationalité *</Label>
          <Select onValueChange={(val) => setValue("nationality", val)}>
            <SelectTrigger>
              <SelectValue placeholder="Sélectionner" />
            </SelectTrigger>
            <SelectContent>
              {Object.values(Nationality).map((nat) => (
                <SelectItem key={nat} value={nat}>{nat}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          {errors.nationality && <p className="text-xs text-destructive">{errors.nationality.message}</p>}
        </div>
      </div>

      {/* Passport */}
      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label htmlFor="passportNumber">N° de passeport *</Label>
          <Input id="passportNumber" placeholder="AB1234567" {...register("passportNumber")} />
          {errors.passportNumber && <p className="text-xs text-destructive">{errors.passportNumber.message}</p>}
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="passportExpiry">Date d&apos;expiration *</Label>
          <Input id="passportExpiry" type="date" {...register("passportExpiry")} />
          {errors.passportExpiry && <p className="text-xs text-destructive">{errors.passportExpiry.message}</p>}
        </div>
      </div>

      {/* Consulate */}
      <div className="space-y-1.5">
        <Label>Consulat du Bénin le plus proche *</Label>
        <Select onValueChange={(val) => setValue("consulate", val as ConsulateLocation)}>
          <SelectTrigger>
            <SelectValue placeholder="Sélectionner votre consulat" />
          </SelectTrigger>
          <SelectContent>
            {Object.values(ConsulateLocation).map((loc) => (
              <SelectItem key={loc} value={loc}>{loc}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        {errors.consulate && <p className="text-xs text-destructive">{errors.consulate.message}</p>}
      </div>

      {/* Phone */}
      <div className="space-y-1.5">
        <Label htmlFor="phone">Téléphone *</Label>
        <Input id="phone" type="tel" placeholder="+33 6 12 34 56 78" {...register("phone")} />
        {errors.phone && <p className="text-xs text-destructive">{errors.phone.message}</p>}
      </div>

      {/* Address */}
      <div className="space-y-1.5">
        <Label htmlFor="address">Adresse *</Label>
        <Input id="address" placeholder="12 rue de la Paix" {...register("address")} />
        {errors.address && <p className="text-xs text-destructive">{errors.address.message}</p>}
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label htmlFor="city">Ville *</Label>
          <Input id="city" placeholder="Paris" {...register("city")} />
          {errors.city && <p className="text-xs text-destructive">{errors.city.message}</p>}
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="country">Pays *</Label>
          <Input id="country" placeholder="France" {...register("country")} />
          {errors.country && <p className="text-xs text-destructive">{errors.country.message}</p>}
        </div>
      </div>

      <Button type="submit" variant="benin" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? (
          <>
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Enregistrement...
          </>
        ) : (
          <>
            Continuer vers la vérification RAVIP
            <ArrowRight className="ml-2 h-4 w-4" />
          </>
        )}
      </Button>
    </form>
  );
}

// Step 4: Active confirmation
function ActiveStep({ onGoToMarket }: { onGoToMarket: () => void }) {
  return (
    <div className="text-center space-y-6 py-6">
      <div className="inline-flex h-20 w-20 rounded-full bg-benin-green/20 items-center justify-center mx-auto">
        <CheckCircle2 className="h-10 w-10 text-benin-green" />
      </div>
      <div>
        <h3 className="text-2xl font-bold text-foreground mb-2">Votre compte est actif !</h3>
        <p className="text-muted-foreground max-w-sm mx-auto">
          Félicitations ! Votre identité a été vérifiée avec succès. Vous pouvez maintenant
          acheter des tokens immobiliers et des obligations gouvernementales.
        </p>
      </div>
      <div className="flex flex-col sm:flex-row gap-3 justify-center">
        <Button variant="benin" size="lg" onClick={onGoToMarket}>
          Accéder au marché
          <ArrowRight className="ml-2 h-4 w-4" />
        </Button>
        <Button variant="outline" size="lg" asChild>
          <Link href="/dashboard">Voir mon tableau de bord</Link>
        </Button>
      </div>
    </div>
  );
}
