"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, User, Bell, Shield } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { profileSchema, type ProfileFormData } from "@/lib/utils/validation";
import { useInvestorStore } from "@/lib/store/investorStore";
import { KycStatus } from "@/types/investor";
import { Badge } from "@/components/ui/badge";
import { toast } from "sonner";

function Switch_({ checked, onCheckedChange }: { checked: boolean; onCheckedChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${checked ? "bg-primary" : "bg-muted"}`}
      onClick={() => onCheckedChange(!checked)}
    >
      <span
        className={`pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow-lg transition-transform ${checked ? "translate-x-6" : "translate-x-1"}`}
      />
    </button>
  );
}

const KYC_STATUS_LABELS: Record<KycStatus, string> = {
  [KycStatus.PENDING]: "En attente",
  [KycStatus.IDENTITY_SUBMITTED]: "Identité soumise",
  [KycStatus.RAVIP_VERIFIED]: "RAVIP vérifié",
  [KycStatus.CONSULAR_CONFIRMED]: "Consulat confirmé",
  [KycStatus.ACTIVE]: "Actif",
  [KycStatus.REJECTED]: "Rejeté",
  [KycStatus.SUSPENDED]: "Suspendu",
};

export default function SettingsPage() {
  const { investor, kycStatus } = useInvestorStore();

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ProfileFormData>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      firstName: investor?.firstName ?? "",
      lastName: investor?.lastName ?? "",
      phone: investor?.phone ?? "",
      preferredLanguage: "fr",
      emailNotifications: true,
      smsNotifications: false,
      dividendAlerts: true,
      priceAlerts: false,
    },
  });

  const emailNotif = watch("emailNotifications");
  const smsNotif = watch("smsNotifications");
  const dividendAlerts = watch("dividendAlerts");
  const priceAlerts = watch("priceAlerts");

  async function onSubmit(data: ProfileFormData) {
    // Would call API to update profile
    await new Promise((r) => setTimeout(r, 800));
    toast.success("Paramètres sauvegardés");
  }

  return (
    <div className="space-y-6 animate-fade-in max-w-2xl">
      <h1 className="text-2xl font-bold text-foreground">Paramètres</h1>

      {/* Profile */}
      <Card className="glass-card">
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-benin-green/20 flex items-center justify-center">
              <User className="h-5 w-5 text-benin-green" />
            </div>
            <div>
              <CardTitle className="text-base">Profil</CardTitle>
              <CardDescription>Vos informations personnelles</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <Label>Prénom</Label>
                <Input {...register("firstName")} />
                {errors.firstName && <p className="text-xs text-destructive">{errors.firstName.message}</p>}
              </div>
              <div className="space-y-1.5">
                <Label>Nom</Label>
                <Input {...register("lastName")} />
                {errors.lastName && <p className="text-xs text-destructive">{errors.lastName.message}</p>}
              </div>
            </div>

            <div className="space-y-1.5">
              <Label>Téléphone</Label>
              <Input type="tel" {...register("phone")} />
            </div>

            <div className="space-y-1.5">
              <Label>Langue préférée</Label>
              <Select
                defaultValue="fr"
                onValueChange={(val) => setValue("preferredLanguage", val as "fr" | "en")}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="fr">🇫🇷 Français</SelectItem>
                  <SelectItem value="en">🇬🇧 English</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <Button type="submit" variant="benin" disabled={isSubmitting}>
              {isSubmitting ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Sauvegarde...
                </>
              ) : (
                "Sauvegarder"
              )}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Notifications */}
      <Card className="glass-card">
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-blue-500/20 flex items-center justify-center">
              <Bell className="h-5 w-5 text-blue-400" />
            </div>
            <div>
              <CardTitle className="text-base">Notifications</CardTitle>
              <CardDescription>Gérez vos préférences de notification</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {[
            { key: "emailNotifications" as const, label: "Notifications par email", value: emailNotif },
            { key: "smsNotifications" as const, label: "Notifications par SMS", value: smsNotif },
            { key: "dividendAlerts" as const, label: "Alertes dividendes", value: dividendAlerts },
            { key: "priceAlerts" as const, label: "Alertes de prix", value: priceAlerts },
          ].map((item) => (
            <div key={item.key} className="flex items-center justify-between py-1">
              <Label className="cursor-pointer">{item.label}</Label>
              <Switch_
                checked={item.value}
                onCheckedChange={(val) => setValue(item.key, val)}
              />
            </div>
          ))}
        </CardContent>
      </Card>

      {/* KYC Status */}
      <Card className="glass-card">
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-purple-500/20 flex items-center justify-center">
              <Shield className="h-5 w-5 text-purple-400" />
            </div>
            <div>
              <CardTitle className="text-base">Vérification d&apos;identité (KYC)</CardTitle>
              <CardDescription>Statut de votre vérification</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="flex items-center justify-between">
            <span className="text-sm text-muted-foreground">Statut actuel</span>
            <Badge
              variant={
                kycStatus === KycStatus.ACTIVE
                  ? "success"
                  : kycStatus === KycStatus.REJECTED || kycStatus === KycStatus.SUSPENDED
                  ? "error"
                  : "warning"
              }
            >
              {KYC_STATUS_LABELS[kycStatus]}
            </Badge>
          </div>
          {kycStatus !== KycStatus.ACTIVE && kycStatus !== KycStatus.SUSPENDED && (
            <Button variant="outline" size="sm" className="mt-4 w-full" asChild>
              <a href="/kyc">Compléter la vérification KYC</a>
            </Button>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
