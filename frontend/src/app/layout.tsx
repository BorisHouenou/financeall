import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";
import { Toaster } from "sonner";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Financeall — Plateforme d'investissement tokenisé du Bénin",
  description:
    "Investissez dans l'immobilier béninois et les obligations gouvernementales depuis la diaspora. Actifs tokenisés, réglementés BCEAO, paiement mobile money.",
  keywords: ["Bénin", "investissement", "diaspora", "tokenisation", "immobilier", "BCEAO", "XOF"],
  openGraph: {
    title: "Financeall — Finance tokenisée du Bénin",
    description: "Investissez dans le Bénin depuis partout dans le monde",
    locale: "fr_BJ",
    type: "website",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" suppressHydrationWarning>
      <body className={inter.className}>
        <Providers>
          {children}
          <Toaster
            theme="dark"
            position="top-right"
            toastOptions={{
              style: {
                background: "hsl(222 47% 14%)",
                border: "1px solid hsl(217 33% 25%)",
                color: "hsl(210 40% 98%)",
              },
            }}
          />
        </Providers>
      </body>
    </html>
  );
}
