import { apiBase } from "../api/client";

export type PublicBetaStatus = {
  enabled: boolean;
  status: "disabled" | "open" | "capacity_full" | "ai_budget_paused";
  max_users: number;
  capacity_remaining: number;
  signup_enabled: boolean;
  billing_enabled: boolean;
};

export async function getPublicBetaStatus(): Promise<PublicBetaStatus | null> {
  try {
    const response = await fetch(`${apiBase}/api/public/beta/status`, {
      method: "GET",
      headers: { Accept: "application/json" },
    });
    if (!response.ok) return null;
    return await response.json() as PublicBetaStatus;
  } catch {
    // Availability copy is advisory. The API remains the hard capacity gate;
    // a status outage must not lock existing users out of sign-in.
    return null;
  }
}
