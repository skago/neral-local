"use client";

/**
 * AUTH-P0-4 — email normalization for all public auth flows:
 * trim() + toLowerCase() before anything reaches Supabase.
 */
export function normalizeEmail(raw: string): string {
  return raw.trim().toLowerCase();
}
