"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bot,
  Boxes,
  LogOut,
  Shield,
  Sparkles,
} from "lucide-react";
import { useAuth } from "@/context/auth-context";
import { UserRole } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  {
    href: "/inventory",
    label: "Inventory & Excel",
    description: "Catalog, stock & XLSX/CSV",
    icon: Boxes,
  },
  {
    href: "/ai-workspace",
    label: "AI Workspace",
    description: "Prompt-to-CRUD & charts",
    icon: Sparkles,
  },
  {
    href: "/agent-access",
    label: "Agent Access",
    description: "JSON feeds & RBAC tester",
    icon: Bot,
  },
];

function roleBadgeVariant(role: UserRole): "accent" | "warning" | "secondary" {
  if (role === "admin") return "accent";
  if (role === "inventory_manager") return "warning";
  return "secondary";
}

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { session, isReady, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (isReady && !session) {
      router.replace("/login");
    }
  }, [isReady, session, router]);

  if (!isReady || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Verifying admin session...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-slate-900 text-slate-100 md:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-800 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f27c22] text-white">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-bold leading-tight text-white">
              Agentic Admin
            </p>
            <p className="text-[11px] text-slate-400">Nike D2C Operations</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1.5 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-start gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors",
                  active
                    ? "bg-[#f27c22] text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                )}
              >
                <Icon className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <div className="font-medium leading-tight">{item.label}</div>
                  <div
                    className={cn(
                      "mt-0.5 text-[11px]",
                      active ? "text-orange-100" : "text-slate-400"
                    )}
                  >
                    {item.description}
                  </div>
                </div>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4 pb-12 text-xs text-slate-400">
          <p className="font-medium text-slate-200">Internal Admin Portal</p>
          <p className="mt-0.5">Unified JWT + Agent RBAC</p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 md:hidden">
              {NAV_ITEMS.map((item) => {
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "rounded-md px-2.5 py-1 text-xs font-medium",
                      active
                        ? "bg-[#f27c22] text-white"
                        : "bg-slate-100 text-slate-700"
                    )}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </div>
            <span className="hidden text-sm font-medium text-slate-500 md:inline">
              {NAV_ITEMS.find((n) => pathname.startsWith(n.href))?.label || "Admin Console"}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-xs font-semibold text-slate-900">
                {session.fullName}
              </p>
              <p className="text-[11px] text-slate-500">{session.email}</p>
            </div>
            <Badge variant={roleBadgeVariant(session.role)}>
              Role: {session.role}
            </Badge>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                logout();
                router.replace("/login");
              }}
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign Out</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
