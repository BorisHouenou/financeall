"use client";

import { Bell, Globe } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useInvestorStore } from "@/lib/store/investorStore";
import { KycStatus } from "@/types/investor";
import { useState, useRef, useEffect } from "react";

interface HeaderProps {
  title?: string;
  onMenuClick?: () => void;
}

export function Header({ title, onMenuClick }: HeaderProps) {
  const { kycStatus } = useInvestorStore();
  const [langOpen, setLangOpen] = useState(false);
  const [currentLang, setCurrentLang] = useState<"fr" | "en">("fr");
  const langRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (langRef.current && !langRef.current.contains(event.target as Node)) {
        setLangOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <header className="sticky top-0 z-40 flex h-16 items-center gap-4 border-b border-border bg-card/80 backdrop-blur-sm px-6">
      {/* Title */}
      {title && <h1 className="text-lg font-semibold text-foreground flex-1">{title}</h1>}
      {!title && <div className="flex-1" />}

      {/* Right actions */}
      <div className="flex items-center gap-2">
        {/* KYC warning badge */}
        {kycStatus !== KycStatus.ACTIVE && kycStatus !== KycStatus.SUSPENDED && (
          <Badge variant="warning" className="hidden sm:flex text-xs">
            KYC {kycStatus === KycStatus.PENDING ? "requis" : "en cours"}
          </Badge>
        )}

        {/* Language switcher */}
        <div className="relative" ref={langRef}>
          <Button
            variant="ghost"
            size="icon"
            className="text-muted-foreground"
            onClick={() => setLangOpen(!langOpen)}
          >
            <Globe className="h-5 w-5" />
          </Button>
          {langOpen && (
            <div className="absolute right-0 top-full mt-1 z-50 w-32 rounded-md border border-border bg-card shadow-lg overflow-hidden">
              <button
                className={`flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-muted transition-colors ${currentLang === "fr" ? "text-primary" : "text-foreground"}`}
                onClick={() => { setCurrentLang("fr"); setLangOpen(false); }}
              >
                🇫🇷 Français
              </button>
              <button
                className={`flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-muted transition-colors ${currentLang === "en" ? "text-primary" : "text-foreground"}`}
                onClick={() => { setCurrentLang("en"); setLangOpen(false); }}
              >
                🇬🇧 English
              </button>
            </div>
          )}
        </div>

        {/* Notifications */}
        <Button variant="ghost" size="icon" className="relative text-muted-foreground">
          <Bell className="h-5 w-5" />
          <span className="absolute top-2 right-2 h-2 w-2 rounded-full bg-benin-yellow" />
        </Button>
      </div>
    </header>
  );
}
