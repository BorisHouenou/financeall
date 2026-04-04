/**
 * Format a number as XOF (CFA Franc) currency.
 * e.g., 125000 → "₣ 125,000 XOF"
 */
export function formatXOF(amount: number, compact = false): string {
  if (compact) {
    if (amount >= 1_000_000_000) {
      return `₣ ${(amount / 1_000_000_000).toFixed(1)}G XOF`;
    }
    if (amount >= 1_000_000) {
      return `₣ ${(amount / 1_000_000).toFixed(1)}M XOF`;
    }
    if (amount >= 1_000) {
      return `₣ ${(amount / 1_000).toFixed(1)}K XOF`;
    }
  }

  const formatted = new Intl.NumberFormat("fr-FR", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(amount);

  return `₣ ${formatted} XOF`;
}

/**
 * Format a number as a plain XOF amount without suffix
 * e.g., 125000 → "₣ 125,000"
 */
export function formatXOFShort(amount: number): string {
  const formatted = new Intl.NumberFormat("fr-FR", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(amount);
  return `₣ ${formatted}`;
}

/**
 * Format a percentage
 * e.g., 0.0752 → "7.52%"
 */
export function formatPercent(value: number, decimals = 2): string {
  return `${value.toFixed(decimals)}%`;
}

/**
 * Parse XOF string back to number
 * e.g., "₣ 125,000 XOF" → 125000
 */
export function parseXOF(formatted: string): number {
  const cleaned = formatted.replace(/[₣\s,XOF]/g, "").replace(/\./g, "");
  return parseInt(cleaned, 10) || 0;
}

/**
 * Format a number of tokens
 */
export function formatTokens(amount: number): string {
  return new Intl.NumberFormat("fr-FR").format(amount);
}

/**
 * Calculate percent change
 */
export function percentChange(current: number, previous: number): number {
  if (previous === 0) return 0;
  return ((current - previous) / Math.abs(previous)) * 100;
}
