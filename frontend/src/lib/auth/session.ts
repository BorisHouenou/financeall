"use client";

import { setAccessToken, clearTokens } from "@/lib/api/client";

export type UserRole = "investor" | "admin" | "regulator";

export interface SessionUser {
  id: string;
  email: string;
  role: UserRole;
  kycStatus: string;
  firstName?: string;
  lastName?: string;
}

interface StoredSession {
  user: SessionUser;
  accessToken: string;
  refreshToken: string;
  expiresAt: number;
}

const SESSION_KEY = "financeall_session";

export function saveSession(
  user: SessionUser,
  accessToken: string,
  refreshToken: string,
  expiresIn: number
): void {
  const session: StoredSession = {
    user,
    accessToken,
    refreshToken,
    expiresAt: Date.now() + expiresIn * 1000,
  };
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  localStorage.setItem("financeall_access_token", accessToken);
  localStorage.setItem("financeall_refresh_token", refreshToken);
  setAccessToken(accessToken);
}

export function getSession(): StoredSession | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    const session = JSON.parse(raw) as StoredSession;
    if (session.expiresAt < Date.now()) {
      clearSession();
      return null;
    }
    return session;
  } catch {
    return null;
  }
}

export function getCurrentUser(): SessionUser | null {
  return getSession()?.user ?? null;
}

export function clearSession(): void {
  localStorage.removeItem(SESSION_KEY);
  clearTokens();
}

export function isAuthenticated(): boolean {
  return getSession() !== null;
}

export function getUserRole(): UserRole | null {
  return getSession()?.user.role ?? null;
}

export function isInvestor(): boolean {
  return getUserRole() === "investor";
}

export function isAdmin(): boolean {
  const role = getUserRole();
  return role === "admin" || role === "regulator";
}

/**
 * Decode a JWT payload (without verification — verification happens on the server)
 */
export function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const payload = parts[1];
    const decoded = atob(payload.replace(/-/g, "+").replace(/_/g, "/"));
    return JSON.parse(decoded) as Record<string, unknown>;
  } catch {
    return null;
  }
}
