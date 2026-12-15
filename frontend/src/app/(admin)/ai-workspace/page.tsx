"use client";

import React, { useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  Download,
  Send,
  Sparkles,
  Terminal,
} from "lucide-react";
import { useAuth } from "@/context/auth-context";
import {
  ApiError,
  apiFetch,
  DashboardSpec,
  downloadAuthenticatedFile,
  PromptResponse,
} from "@/lib/api";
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
import { Modal } from "@/components/ui/modal";

const EXAMPLE_PROMPTS = [
  "Show all low stock Running shoes",
  "Update stock of NKE-PEG41-BLK-10 to 95",
  "Create a bar chart of stock quantity by category",
  "Show a pie chart of sales revenue by channel",
  "Export current inventory as Excel",
  "Delete product NKE-HRG-CAP-BLK",
];

const CHART_COLORS = [
  "#f27c22",
  "#0f172a",
  "#3b82f6",
  "#10b981",
  "#8b5cf6",
  "#f59e0b",
];

function DynamicChartCard({ spec }: { spec: DashboardSpec }) {
  const primaryKey = spec.y_keys[0] || "revenue";

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>{spec.title}</CardTitle>
            <CardDescription className="mt-1">
              {spec.explanation || `Metric: ${spec.metric}`}
            </CardDescription>
          </div>
          <Badge variant="accent">Chart: {spec.chart_type.toUpperCase()}</Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-6">
        <div className="h-80 w-full">
          <ResponsiveContainer width="100%" height="100%">
            {spec.chart_type === "pie" ? (
              <PieChart>
                <Pie
                  data={spec.data}
                  dataKey={primaryKey}
                  nameKey={spec.x_key}
                  cx="50%"
                  cy="50%"
                  outerRadius={110}
                  label
                >
                  {spec.data.map((_, idx) => (
                    <Cell
                      key={`cell-${idx}`}
                      fill={CHART_COLORS[idx % CHART_COLORS.length]}
                    />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            ) : spec.chart_type === "line" ? (
              <LineChart data={spec.data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey={spec.x_key} tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend />
                {spec.y_keys.map((key, idx) => (
                  <Line
                    key={key}
                    type="monotone"
                    dataKey={key}
                    stroke={CHART_COLORS[idx % CHART_COLORS.length]}
                    strokeWidth={2}
                  />
                ))}
              </LineChart>
            ) : spec.chart_type === "area" ? (
              <AreaChart data={spec.data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey={spec.x_key} tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend />
                {spec.y_keys.map((key, idx) => (
                  <Area
                    key={key}
                    type="monotone"
                    dataKey={key}
                    stroke={CHART_COLORS[idx % CHART_COLORS.length]}
                    fill={CHART_COLORS[idx % CHART_COLORS.length]}
                    fillOpacity={0.2}
                  />
                ))}
              </AreaChart>
            ) : (
              <BarChart data={spec.data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey={spec.x_key} tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend />
                {spec.y_keys.map((key, idx) => (
                  <Bar
                    key={key}
                    dataKey={key}
                    fill={CHART_COLORS[idx % CHART_COLORS.length]}
                    radius={[4, 4, 0, 0]}
                  />
                ))}
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>

        {/* Underlying Data Table */}
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2 font-semibold">{spec.x_key}</th>
                {spec.y_keys.map((k) => (
                  <th key={k} className="px-3 py-2 font-semibold">
                    {k}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {spec.data.map((row, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-2 font-medium text-slate-900">
                    {String(row[spec.x_key] ?? "")}
                  </td>
                  {spec.y_keys.map((k) => (
                    <td key={k} className="px-3 py-2 tabular-nums text-slate-700">
                      {String(row[k] ?? 0)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

export default function AiWorkspacePage() {
  const { session } = useAuth();
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PromptResponse | null>(null);
  const [confirmationModal, setConfirmationModal] = useState<PromptResponse | null>(
    null
  );

  async function runPrompt(
    promptText: string,
    opts?: { confirmDestructive?: boolean; pendingAction?: Record<string, unknown> }
  ) {
    if (!session || !promptText.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<PromptResponse>("/api/prompt", {
        method: "POST",
        token: session.token,
        body: JSON.stringify({
          prompt: promptText.trim(),
          confirm_destructive: Boolean(opts?.confirmDestructive),
          pending_action: opts?.pendingAction ?? null,
        }),
      });

      if (res.requires_confirmation) {
        setConfirmationModal(res);
        setResult(res);
        return;
      }

      setConfirmationModal(null);
      setResult(res);

      if (res.action_type === "file_action" && res.file_action) {
        await downloadAuthenticatedFile(
          res.file_action.download_url,
          session.token,
          res.file_action.filename
        );
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Prompt execution failed.");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void runPrompt(prompt);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          AI Workspace &amp; On-Demand Dashboards
        </h1>
        <p className="text-sm text-slate-500">
          Translate natural-language requests via Gemini into RBAC-enforced CRUD,
          Excel exports, or interactive Recharts visualizations.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#f27c22]" />
            Prompt Console
          </CardTitle>
          <CardDescription>
            Every prompt executes under your authenticated role ({session?.role}).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleSubmit} className="flex gap-2">
            <Input
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Ask for low stock SKUs, stock updates, charts, or Excel exports..."
              className="flex-1"
            />
            <Button type="submit" variant="accent" disabled={loading || !prompt.trim()}>
              <Send className="h-4 w-4" />
              {loading ? "Running..." : "Execute"}
            </Button>
          </form>

          <div className="flex flex-wrap gap-2">
            {EXAMPLE_PROMPTS.map((chip) => (
              <button
                key={chip}
                type="button"
                disabled={loading}
                onClick={() => {
                  setPrompt(chip);
                  void runPrompt(chip);
                }}
                className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-[#f27c22] hover:bg-orange-50 hover:text-[#c75b0c]"
              >
                {chip}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      ) : null}

      {result && result.action_type === "dashboard_spec" && result.dashboard_spec ? (
        <DynamicChartCard spec={result.dashboard_spec} />
      ) : null}

      {result && result.action_type === "file_action" && result.file_action ? (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Download className="h-4 w-4 text-[#f27c22]" />
              Export Triggered: {result.file_action.filename}
            </CardTitle>
            <CardDescription>{result.summary}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                if (session && result.file_action) {
                  void downloadAuthenticatedFile(
                    result.file_action.download_url,
                    session.token,
                    result.file_action.filename
                  );
                }
              }}
            >
              <Download className="h-3.5 w-3.5" />
              Download Again ({result.file_action.row_count} rows)
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {result && result.action_type === "db_crud" ? (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <Terminal className="h-4 w-4 text-[#f27c22]" />
                CRUD Result ({result.crud_operation?.toUpperCase()})
              </CardTitle>
              <Badge variant="success">{result.status}</Badge>
            </div>
            <CardDescription>{result.summary}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {result.items && result.items.length > 0 ? (
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-3 py-2 font-semibold">SKU</th>
                      <th className="px-3 py-2 font-semibold">Name</th>
                      <th className="px-3 py-2 font-semibold">Category</th>
                      <th className="px-3 py-2 font-semibold">Stock</th>
                      <th className="px-3 py-2 font-semibold">Threshold</th>
                      <th className="px-3 py-2 font-semibold">Price</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {result.items.map((item) => (
                      <tr key={item.sku}>
                        <td className="px-3 py-2 font-mono font-semibold">
                          {item.sku}
                        </td>
                        <td className="px-3 py-2">{item.name}</td>
                        <td className="px-3 py-2">{item.category}</td>
                        <td className="px-3 py-2 tabular-nums">
                          {item.quantity_on_hand}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {item.reorder_threshold}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          ${item.unit_price.toFixed(2)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <pre className="overflow-x-auto rounded-lg bg-slate-900 p-4 text-xs text-slate-100">
                {JSON.stringify(result, null, 2)}
              </pre>
            )}
          </CardContent>
        </Card>
      ) : null}

      {/* Destructive Action Confirmation Modal */}
      <Modal
        open={confirmationModal !== null}
        onClose={() => setConfirmationModal(null)}
        title="Confirm Destructive Action"
        description="RBAC guardrail requires explicit confirmation before deleting records."
      >
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <p>{confirmationModal?.confirmation_message}</p>
          </div>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setConfirmationModal(null)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              disabled={loading}
              onClick={() => {
                if (!confirmationModal) return;
                void runPrompt(prompt || "confirm delete", {
                  confirmDestructive: true,
                  pendingAction: confirmationModal.pending_action,
                });
              }}
            >
              {loading ? "Deleting..." : "Confirm Delete"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
