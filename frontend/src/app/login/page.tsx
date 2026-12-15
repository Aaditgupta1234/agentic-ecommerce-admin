"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Lock, ShieldCheck, Sparkles, UserCheck } from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { ApiError } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";

interface DemoAccount {
  label: string;
  roleLabel: string;
  email: string;
  password: string;
  summary: string;
}

const DEMO_ACCOUNTS: DemoAccount[] = [
  {
    label: "Admin",
    roleLabel: "admin",
    email: "admin@demo.com",
    password: "Admin@123",
    summary: "Full CRUD, Excel I/O, AI console, and destructive Delete access.",
  },
  {
    label: "Inventory Manager",
    roleLabel: "inventory_manager",
    email: "manager@demo.com",
    password: "Manager@123",
    summary: "Create products, edit stock, upload Excel/CSV; delete is blocked.",
  },
  {
    label: "Analyst (Read-Only)",
    roleLabel: "analyst",
    email: "analyst@demo.com",
    password: "Analyst@123",
    summary: "Read-only catalog, dashboards, Excel export, and AI queries.",
  },
];

export default function LoginPage() {
  const { session, isReady, login } = useAuth();
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loadingKey, setLoadingKey] = useState<string | null>(null);

  useEffect(() => {
    if (isReady && session) {
      router.replace("/inventory");
    }
  }, [isReady, session, router]);

  async function handleLogin(targetEmail: string, targetPassword: string, key: string) {
    setError(null);
    setLoadingKey(key);
    try {
      await login(targetEmail, targetPassword);
      router.replace("/inventory");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError("Unable to reach backend API. Ensure FastAPI is running on port 8000.");
      }
    } finally {
      setLoadingKey(null);
    }
  }

  function onFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    void handleLogin(email, password, "form");
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 py-12">
      <div className="grid w-full max-w-4xl gap-6 md:grid-cols-2">
        <Card className="border-slate-800 bg-slate-900 text-slate-100">
          <CardHeader className="space-y-3">
            <div className="inline-flex w-fit items-center gap-2 rounded-full border border-[#f27c22]/40 bg-[#f27c22]/15 px-3 py-1 text-xs font-medium text-[#f9a05d]">
              <ShieldCheck className="h-3.5 w-3.5" />
              Internal Operations Only
            </div>
            <CardTitle className="text-2xl font-bold text-white">
              Agentic E-Commerce Admin
            </CardTitle>
            <CardDescription className="text-slate-400">
              Sign in with your RBAC credentials to manage Nike D2C inventory,
              Excel workflows, Gemini AI prompts, and MCP agent endpoints.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={onFormSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="email"
                  className="text-xs font-medium uppercase tracking-wider text-slate-300"
                >
                  Work Email
                </label>
                <Input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@demo.com"
                  className="border-slate-700 bg-slate-800 text-white placeholder:text-slate-500"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="password"
                  className="text-xs font-medium uppercase tracking-wider text-slate-300"
                >
                  Password
                </label>
                <Input
                  id="password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="border-slate-700 bg-slate-800 text-white placeholder:text-slate-500"
                />
              </div>

              {error ? (
                <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                  {error}
                </div>
              ) : null}

              <Button
                type="submit"
                variant="accent"
                className="w-full"
                disabled={loadingKey !== null}
              >
                <Lock className="h-4 w-4" />
                {loadingKey === "form" ? "Signing in..." : "Sign In"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="border-slate-200 bg-white">
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-lg">
                <Sparkles className="h-4 w-4 text-[#f27c22]" />
                Evaluator Quick Login
              </CardTitle>
              <Badge variant="accent">RBAC Demo</Badge>
            </div>
            <CardDescription>
              One-click login for testing role-based permissions across the UI and API.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {DEMO_ACCOUNTS.map((acct) => (
              <div
                key={acct.email}
                className="rounded-lg border border-slate-200 p-3.5 transition-colors hover:border-[#f27c22]/50 hover:bg-slate-50"
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">
                        {acct.label}
                      </span>
                      <Badge variant="secondary">{acct.roleLabel}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">{acct.summary}</p>
                    <p className="mt-1 font-mono text-[11px] text-slate-400">
                      {acct.email} / {acct.password}
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant={acct.roleLabel === "admin" ? "accent" : "outline"}
                    disabled={loadingKey !== null}
                    onClick={() => {
                      setEmail(acct.email);
                      setPassword(acct.password);
                      void handleLogin(acct.email, acct.password, acct.email);
                    }}
                  >
                    <UserCheck className="h-3.5 w-3.5" />
                    {loadingKey === acct.email ? "Logging in..." : "Use Role"}
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
