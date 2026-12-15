"use client";

import React, { useState } from "react";
import { Bot, KeyRound, Play, ShieldAlert } from "lucide-react";
import { API_BASE_URL } from "@/lib/api";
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

interface AgentPreset {
  label: string;
  key: string;
  role: string;
  description: string;
}

const AGENT_PRESETS: AgentPreset[] = [
  {
    label: "Ops-Agent-Full",
    key: "agent_live_admin_key_2026",
    role: "inventory_manager",
    description: "Can read agent feeds and mutate inventory stock levels.",
  },
  {
    label: "Auditor-Agent-ReadOnly",
    key: "agent_live_analyst_key_2026",
    role: "analyst",
    description: "Read-only feeds allowed; stock mutations return 403 Forbidden.",
  },
];

const AGENT_ENDPOINTS = [
  {
    label: "Agent Catalog Feed",
    method: "GET",
    path: "/api/agent/catalog",
    description: "Structured D2C catalog with margins and reorder thresholds.",
  },
  {
    label: "Agent Inventory Feed",
    method: "GET",
    path: "/api/agent/inventory",
    description: "Stock levels, warehouse locations, and recommended reorder qty.",
  },
  {
    label: "Agent Sales Feed",
    method: "GET",
    path: "/api/agent/sales",
    description: "Channel-aggregated revenue and recent historical orders.",
  },
];

export default function AgentAccessPage() {
  const [selectedKey, setSelectedKey] = useState(AGENT_PRESETS[0].key);
  const [mutationSku, setMutationSku] = useState("NKE-PEG41-BLK-10");
  const [mutationDelta, setMutationDelta] = useState("5");

  const [loading, setLoading] = useState(false);
  const [lastRequest, setLastRequest] = useState<string | null>(null);
  const [statusCode, setStatusCode] = useState<number | null>(null);
  const [responseBody, setResponseBody] = useState<string>("");

  async function executeAgentRequest(
    method: "GET" | "PATCH",
    path: string,
    body?: Record<string, unknown>
  ) {
    setLoading(true);
    setLastRequest(`${method} ${path}`);
    try {
      const res = await fetch(`${API_BASE_URL}${path}`, {
        method,
        headers: {
          "Content-Type": "application/json",
          "X-Agent-API-Key": selectedKey,
        },
        body: body ? JSON.stringify(body) : undefined,
      });
      setStatusCode(res.status);
      const text = await res.text();
      try {
        setResponseBody(JSON.stringify(JSON.parse(text), null, 2));
      } catch {
        setResponseBody(text);
      }
    } catch (err) {
      setStatusCode(0);
      setResponseBody(
        err instanceof Error ? err.message : "Network error contacting backend"
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Agent-Ready JSON Feeds &amp; RBAC Tester
        </h1>
        <p className="text-sm text-slate-500">
          Test machine-to-machine endpoints using <code className="font-mono">X-Agent-API-Key</code>{" "}
          and verify unified RBAC enforcement.
        </p>
      </div>

      {/* Key Selector */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-[#f27c22]" />
            Select Agent API Key
          </CardTitle>
          <CardDescription>
            Switch between read-write Ops Agent and read-only Auditor Agent keys.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            {AGENT_PRESETS.map((preset) => {
              const active = selectedKey === preset.key;
              return (
                <button
                  key={preset.key}
                  type="button"
                  onClick={() => setSelectedKey(preset.key)}
                  className={`rounded-lg border p-3.5 text-left transition-colors ${
                    active
                      ? "border-[#f27c22] bg-orange-50/70"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                      <Bot className="h-4 w-4 text-[#f27c22]" />
                      {preset.label}
                    </span>
                    <Badge variant={preset.role === "analyst" ? "secondary" : "warning"}>
                      {preset.role}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">{preset.description}</p>
                  <p className="mt-1.5 font-mono text-[11px] text-slate-600">
                    {preset.key}
                  </p>
                </button>
              );
            })}
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Active X-Agent-API-Key Header
            </label>
            <Input
              value={selectedKey}
              onChange={(e) => setSelectedKey(e.target.value)}
              className="font-mono text-xs"
            />
          </div>
        </CardContent>
      </Card>

      {/* Endpoints & Mutation RBAC Test */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Agent JSON Feeds</CardTitle>
            <CardDescription>
              Read-only endpoints accessible to both agent roles.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {AGENT_ENDPOINTS.map((ep) => (
              <div
                key={ep.path}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 p-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <Badge variant="secondary">{ep.method}</Badge>
                    <span className="font-mono text-xs font-semibold text-slate-900">
                      {ep.path}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">{ep.description}</p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={loading}
                  onClick={() => void executeAgentRequest("GET", ep.path)}
                >
                  <Play className="h-3.5 w-3.5" />
                  Test
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#f27c22]" />
              RBAC Stock Mutation Test
            </CardTitle>
            <CardDescription>
              Sends <code className="font-mono">PATCH /api/inventory/&#123;sku&#125;</code>.
              Expect 200 OK for <code className="font-mono">inventory_manager</code> and
              403 Forbidden for <code className="font-mono">analyst</code>.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Target SKU
                </label>
                <Input
                  value={mutationSku}
                  onChange={(e) => setMutationSku(e.target.value)}
                  className="font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Stock Delta (+/-)
                </label>
                <Input
                  type="number"
                  value={mutationDelta}
                  onChange={(e) => setMutationDelta(e.target.value)}
                />
              </div>
            </div>

            <Button
              type="button"
              variant="accent"
              disabled={loading || !mutationSku.trim()}
              onClick={() =>
                void executeAgentRequest(
                  "PATCH",
                  `/api/inventory/${encodeURIComponent(mutationSku.trim())}`,
                  { delta: Number.parseInt(mutationDelta || "0", 10) }
                )
              }
            >
              <Play className="h-3.5 w-3.5" />
              Run Mutation Test
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Response Viewer */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>
              Response Inspector {lastRequest ? `— ${lastRequest}` : ""}
            </CardTitle>
            {statusCode !== null ? (
              <Badge
                variant={
                  statusCode >= 200 && statusCode < 300
                    ? "success"
                    : statusCode === 403
                      ? "destructive"
                      : "warning"
                }
              >
                HTTP {statusCode}
              </Badge>
            ) : null}
          </div>
        </CardHeader>
        <CardContent>
          <pre className="max-h-[420px] overflow-auto rounded-lg bg-slate-950 p-4 font-mono text-xs text-slate-100">
            {responseBody || "Click any Test button above to inspect the live JSON response."}
          </pre>
        </CardContent>
      </Card>
    </div>
  );
}
