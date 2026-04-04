"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  ShoppingBag,
  Briefcase,
  FileText,
  Wallet,
  Settings,
  LogOut,
  TrendingUp,
  ShieldAlert,
} from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { clearSession } from "@/lib/auth/session";
import { Button } from "@/components/ui/button";
import { useRouter } from "next/navigation";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const investorNavItems: NavItem[] = [
  { href: "/dashboard", label: "Tableau de bord", icon: LayoutDashboard },
  { href: "/marketplace", label: "Marché", icon: ShoppingBag },
  { href: "/portfolio", label: "Portefeuille", icon: Briefcase },
  { href: "/bonds", label: "Obligations", icon: TrendingUp },
  { href: "/wallet", label: "Portefeuille monétaire", icon: Wallet },
  { href: "/settings", label: "Paramètres", icon: Settings },
];

const adminNavItems: NavItem[] = [
  { href: "/admin/dashboard", label: "Vue d'ensemble", icon: LayoutDashboard },
  { href: "/admin/investors", label: "Investisseurs", icon: Briefcase },
  { href: "/admin/contracts", label: "Contrats", icon: FileText },
  { href: "/admin/reports", label: "Rapports BCEAO", icon: FileText },
  { href: "/admin/compliance", label: "Conformité & AML", icon: ShieldAlert },
];

interface SidebarProps {
  variant?: "investor" | "admin";
}

export function Sidebar({ variant = "investor" }: SidebarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const navItems = variant === "admin" ? adminNavItems : investorNavItems;

  function handleSignOut() {
    clearSession();
    router.push("/sign-in");
  }

  return (
    <aside className="fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-border bg-card">
      {/* Logo */}
      <div className="flex h-16 items-center gap-3 px-6 border-b border-border">
        <div className="h-8 w-8 rounded-lg benin-gradient flex items-center justify-center">
          <span className="text-white font-bold text-sm">F</span>
        </div>
        <div>
          <span className="font-bold text-foreground text-lg">Financeall</span>
          {variant === "admin" && (
            <p className="text-xs text-muted-foreground">Administration</p>
          )}
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto py-4 px-3">
        <ul className="space-y-1">
          {navItems.map((item) => {
            const isActive = pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  className={cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-primary/10 text-primary border border-primary/20"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  )}
                >
                  <item.icon
                    className={cn("h-5 w-5", isActive ? "text-primary" : "text-muted-foreground")}
                  />
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* Bottom section */}
      <div className="border-t border-border p-4">
        <Button
          variant="ghost"
          size="sm"
          className="w-full justify-start gap-2 text-muted-foreground hover:text-destructive"
          onClick={handleSignOut}
        >
          <LogOut className="h-4 w-4" />
          Se déconnecter
        </Button>
      </div>
    </aside>
  );
}
