"use client";
import { createContext, useContext } from "react";
export type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "session_error";
const value = { status: "unauthenticated" as AuthStatus, identity: null as string | null, loginLocal: async () => false, logout: async () => undefined };
const Ctx = createContext(value);
export function PcosAuthProvider({ children }: { children: React.ReactNode }) { return <Ctx.Provider value={value}>{children}</Ctx.Provider>; }
export function usePcosAuth() { return useContext(Ctx); }
