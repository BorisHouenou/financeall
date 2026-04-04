"use client";

import { useState } from "react";
import { Download, Calendar, Loader2, FileJson, FileText, Sheet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { adminApi } from "@/lib/api/admin";
import { toast } from "sonner";
import { formatReportDate } from "@/lib/utils/dates";

type ReportType = "daily" | "monthly";
type ReportFormat = "json" | "iso20022" | "csv";

export function ReportExporter() {
  const [reportType, setReportType] = useState<ReportType>("daily");
  const [format, setFormat] = useState<ReportFormat>("csv");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [isExporting, setIsExporting] = useState(false);

  async function handleExport() {
    setIsExporting(true);
    try {
      const blob = await adminApi.exportReport(reportType, date, format);
      const ext = format === "iso20022" ? "xml" : format;
      const filename = `financeall-report-${reportType}-${date}.${ext}`;

      // Trigger download
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      toast.success(`Rapport exporté : ${filename}`);
    } catch {
      toast.error("Erreur lors de l'export du rapport");
    } finally {
      setIsExporting(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {/* Report type */}
        <div className="space-y-1.5">
          <Label>Type de rapport</Label>
          <Select value={reportType} onValueChange={(v) => setReportType(v as ReportType)}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="daily">Quotidien</SelectItem>
              <SelectItem value="monthly">Mensuel</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {/* Date */}
        <div className="space-y-1.5">
          <Label>Date</Label>
          <div className="relative">
            <Calendar className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <input
              type={reportType === "monthly" ? "month" : "date"}
              value={reportType === "monthly" ? date.slice(0, 7) : date}
              onChange={(e) => setDate(e.target.value + (reportType === "monthly" ? "-01" : ""))}
              className="flex h-10 w-full rounded-md border border-input bg-input px-3 pl-9 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
        </div>

        {/* Format */}
        <div className="space-y-1.5">
          <Label>Format</Label>
          <Select value={format} onValueChange={(v) => setFormat(v as ReportFormat)}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="csv">
                <div className="flex items-center gap-2">
                  <Sheet className="h-4 w-4" />
                  CSV
                </div>
              </SelectItem>
              <SelectItem value="json">
                <div className="flex items-center gap-2">
                  <FileJson className="h-4 w-4" />
                  JSON
                </div>
              </SelectItem>
              <SelectItem value="iso20022">
                <div className="flex items-center gap-2">
                  <FileText className="h-4 w-4" />
                  ISO 20022 (XML)
                </div>
              </SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      {/* Format description */}
      {format === "iso20022" && (
        <Card className="border-blue-500/30 bg-blue-500/5">
          <CardContent className="p-3">
            <p className="text-xs text-blue-300">
              <span className="font-medium">ISO 20022 :</span> Format XML standard pour les
              rapports réglementaires BCEAO. Conforme aux exigences de reporting financier
              de la Commission Bancaire de l&apos;UEMOA.
            </p>
          </CardContent>
        </Card>
      )}

      <Button
        variant="benin"
        onClick={handleExport}
        disabled={isExporting}
        className="w-full sm:w-auto"
      >
        {isExporting ? (
          <>
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Export en cours...
          </>
        ) : (
          <>
            <Download className="mr-2 h-4 w-4" />
            Exporter le rapport
          </>
        )}
      </Button>
    </div>
  );
}
