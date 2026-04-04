import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Shield,
  Smartphone,
  TrendingUp,
  Building2,
  ArrowRight,
  CheckCircle2,
  Globe,
} from "lucide-react";

const features = [
  {
    icon: Building2,
    title: "Actifs tokenisés",
    description:
      "Propriétés immobilières et obligations gouvernementales du Bénin sous forme de tokens ERC-20 fractionnables.",
    color: "text-benin-green",
    bg: "bg-benin-green/10",
  },
  {
    icon: Shield,
    title: "Réglementé BCEAO",
    description:
      "Plateforme conforme aux exigences de la BCEAO, du Ministère des Finances et de la Commission Bancaire de l'UEMOA.",
    color: "text-blue-400",
    bg: "bg-blue-400/10",
  },
  {
    icon: Smartphone,
    title: "Mobile Money",
    description:
      "Dépôts et retraits instantanés via MTN Mobile Money, Moov Money et Celtiis directement depuis votre téléphone.",
    color: "text-benin-yellow",
    bg: "bg-benin-yellow/10",
  },
  {
    icon: TrendingUp,
    title: "Règlement DvP",
    description:
      "Livraison contre paiement sécurisée par smart contract : vos fonds et vos tokens sont échangés simultanément.",
    color: "text-purple-400",
    bg: "bg-purple-400/10",
  },
];

const stats = [
  { label: "Investisseurs actifs", value: "2,400+" },
  { label: "Volume total (XOF)", value: "₣ 4.2G" },
  { label: "Actifs tokenisés", value: "48" },
  { label: "Rendement moyen", value: "8.5%" },
];

const steps = [
  { step: "01", title: "Créer votre compte", description: "Inscription en 2 minutes avec votre email" },
  { step: "02", title: "Vérification KYC", description: "RAVIP + confirmation consulaire pour la diaspora" },
  { step: "03", title: "Déposer des fonds", description: "Via Mobile Money depuis votre pays de résidence" },
  { step: "04", title: "Investir", description: "Achetez des tokens immobiliers ou des obligations" },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="border-b border-border bg-card/50 backdrop-blur-sm sticky top-0 z-50">
        <div className="container mx-auto flex h-16 items-center justify-between px-4">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 rounded-lg benin-gradient flex items-center justify-center">
              <span className="text-white font-bold text-sm">F</span>
            </div>
            <span className="font-bold text-xl text-foreground">Financeall</span>
          </div>
          <nav className="hidden md:flex items-center gap-6">
            <Link href="#features" className="text-sm text-muted-foreground hover:text-foreground transition-colors">
              Fonctionnalités
            </Link>
            <Link href="#how-it-works" className="text-sm text-muted-foreground hover:text-foreground transition-colors">
              Comment ça marche
            </Link>
          </nav>
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="sm" asChild>
              <Link href="/sign-in">Se connecter</Link>
            </Button>
            <Button variant="benin" size="sm" asChild>
              <Link href="/sign-up">Commencer</Link>
            </Button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden py-24 md:py-36">
        {/* Background gradient */}
        <div className="absolute inset-0 bg-gradient-to-br from-benin-green/5 via-transparent to-benin-yellow/5" />
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 h-[600px] w-[600px] rounded-full bg-benin-green/5 blur-3xl" />

        <div className="container mx-auto px-4 text-center relative">
          <div className="inline-flex items-center gap-2 rounded-full border border-benin-green/30 bg-benin-green/10 px-4 py-1.5 text-sm text-benin-green mb-8">
            <Globe className="h-4 w-4" />
            Plateforme réglementée BCEAO · Bénin
          </div>

          <h1 className="text-4xl md:text-6xl lg:text-7xl font-bold text-foreground mb-6 leading-tight">
            Investissez dans le{" "}
            <span className="text-transparent bg-clip-text benin-gradient">Bénin</span>
            <br />depuis la diaspora
          </h1>

          <p className="text-xl text-muted-foreground max-w-2xl mx-auto mb-10">
            Achetez des tokens immobiliers et des obligations gouvernementales sécurisées par
            la blockchain. Recevez vos dividendes directement sur mobile money.
          </p>

          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Button variant="benin" size="lg" asChild className="text-base px-8">
              <Link href="/sign-up">
                Commencer maintenant
                <ArrowRight className="ml-2 h-5 w-5" />
              </Link>
            </Button>
            <Button variant="outline" size="lg" asChild className="text-base px-8">
              <Link href="#how-it-works">En savoir plus</Link>
            </Button>
          </div>

          {/* Trust indicators */}
          <div className="flex flex-wrap items-center justify-center gap-6 mt-12 text-sm text-muted-foreground">
            {["Régulé BCEAO", "KYC via RAVIP", "Smart contracts audités", "DvP sécurisé"].map((item) => (
              <div key={item} className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-benin-green" />
                {item}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Stats */}
      <section className="border-y border-border bg-card/30">
        <div className="container mx-auto px-4 py-12">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8">
            {stats.map((stat) => (
              <div key={stat.label} className="text-center">
                <div className="text-3xl font-bold text-foreground mb-1">{stat.value}</div>
                <div className="text-sm text-muted-foreground">{stat.label}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="py-24">
        <div className="container mx-auto px-4">
          <div className="text-center mb-16">
            <h2 className="text-3xl md:text-4xl font-bold text-foreground mb-4">
              Pourquoi Financeall ?
            </h2>
            <p className="text-muted-foreground max-w-xl mx-auto">
              Une infrastructure financière moderne pour connecter la diaspora béninoise avec
              les opportunités d&apos;investissement au pays.
            </p>
          </div>

          <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
            {features.map((feature) => (
              <Card key={feature.title} className="glass-card hover:border-border/80 transition-colors">
                <CardContent className="p-6">
                  <div className={`inline-flex p-3 rounded-lg ${feature.bg} mb-4`}>
                    <feature.icon className={`h-6 w-6 ${feature.color}`} />
                  </div>
                  <h3 className="font-semibold text-foreground mb-2">{feature.title}</h3>
                  <p className="text-sm text-muted-foreground">{feature.description}</p>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="py-24 bg-card/20">
        <div className="container mx-auto px-4">
          <div className="text-center mb-16">
            <h2 className="text-3xl md:text-4xl font-bold text-foreground mb-4">
              Comment ça marche ?
            </h2>
          </div>

          <div className="grid md:grid-cols-4 gap-8 max-w-4xl mx-auto">
            {steps.map((step, index) => (
              <div key={step.step} className="text-center relative">
                {index < steps.length - 1 && (
                  <div className="hidden md:block absolute top-6 left-[60%] right-[-40%] h-px bg-border" />
                )}
                <div className="inline-flex h-12 w-12 items-center justify-center rounded-full benin-gradient text-white font-bold text-sm mb-4">
                  {step.step}
                </div>
                <h3 className="font-semibold text-foreground mb-2">{step.title}</h3>
                <p className="text-sm text-muted-foreground">{step.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="py-24">
        <div className="container mx-auto px-4 text-center">
          <div className="max-w-2xl mx-auto">
            <h2 className="text-3xl md:text-4xl font-bold text-foreground mb-6">
              Rejoignez la diaspora qui investit au Bénin
            </h2>
            <p className="text-muted-foreground mb-8">
              Créez votre compte gratuitement et commencez à investir dès aujourd&apos;hui.
              Vérification KYC rapide via le registre RAVIP.
            </p>
            <Button variant="benin" size="lg" asChild className="text-base px-10">
              <Link href="/sign-up">
                Créer mon compte gratuit
                <ArrowRight className="ml-2 h-5 w-5" />
              </Link>
            </Button>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border bg-card/30 py-12">
        <div className="container mx-auto px-4">
          <div className="flex flex-col md:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="h-6 w-6 rounded benin-gradient flex items-center justify-center">
                <span className="text-white font-bold text-xs">F</span>
              </div>
              <span className="font-semibold text-foreground">Financeall</span>
            </div>
            <p className="text-sm text-muted-foreground text-center">
              © 2025 Financeall. Régulé par la BCEAO. Tous droits réservés.
            </p>
            <div className="flex gap-4 text-sm text-muted-foreground">
              <Link href="#" className="hover:text-foreground transition-colors">Confidentialité</Link>
              <Link href="#" className="hover:text-foreground transition-colors">CGU</Link>
              <Link href="#" className="hover:text-foreground transition-colors">Contact</Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
