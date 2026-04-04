import { format, formatDistanceToNow, isPast, parseISO, isValid } from "date-fns";
import { fr } from "date-fns/locale";

/**
 * Format a date string to display format
 * e.g., "2024-01-15T10:30:00Z" → "15 jan. 2024"
 */
export function formatDate(dateStr: string, locale: "fr" | "en" = "fr"): string {
  try {
    const date = parseISO(dateStr);
    if (!isValid(date)) return "—";
    return format(date, "d MMM yyyy", { locale: locale === "fr" ? fr : undefined });
  } catch {
    return "—";
  }
}

/**
 * Format a datetime string
 * e.g., "2024-01-15T10:30:00Z" → "15 jan. 2024, 10:30"
 */
export function formatDateTime(dateStr: string): string {
  try {
    const date = parseISO(dateStr);
    if (!isValid(date)) return "—";
    return format(date, "d MMM yyyy, HH:mm", { locale: fr });
  } catch {
    return "—";
  }
}

/**
 * Format relative time
 * e.g., "2024-01-15T10:30:00Z" → "il y a 3 jours"
 */
export function formatRelative(dateStr: string): string {
  try {
    const date = parseISO(dateStr);
    if (!isValid(date)) return "—";
    return formatDistanceToNow(date, { addSuffix: true, locale: fr });
  } catch {
    return "—";
  }
}

/**
 * Check if a date string is in the past (expired)
 */
export function isExpired(dateStr: string): boolean {
  try {
    const date = parseISO(dateStr);
    if (!isValid(date)) return false;
    return isPast(date);
  } catch {
    return false;
  }
}

/**
 * Format a date for API requests (ISO 8601)
 */
export function toApiDate(date: Date): string {
  return date.toISOString();
}

/**
 * Get date range labels for charts
 */
export function getDateRangeLabels(days: number): string[] {
  const labels: string[] = [];
  const today = new Date();
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(today);
    d.setDate(d.getDate() - i);
    labels.push(format(d, "d MMM", { locale: fr }));
  }
  return labels;
}

/**
 * Format a date for report filename
 */
export function formatReportDate(dateStr: string): string {
  try {
    const date = parseISO(dateStr);
    if (!isValid(date)) return "date-inconnue";
    return format(date, "yyyy-MM-dd");
  } catch {
    return "date-inconnue";
  }
}
