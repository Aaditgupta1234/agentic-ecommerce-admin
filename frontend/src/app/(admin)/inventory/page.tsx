"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ColumnDef,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  SortingState,
  useReactTable,
} from "@tanstack/react-table";
import {
  AlertTriangle,
  ArrowUpDown,
  Check,
  Download,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useAuth } from "@/context/auth-context";
import {
  ApiError,
  apiFetch,
  downloadAuthenticatedFile,
  ProductItem,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";

interface ProductsResponse {
  count: number;
  items: ProductItem[];
}

interface UploadResponse {
  status: string;
  created: number;
  updated: number;
  total_processed: number;
}

export default function InventoryPage() {
  const { session } = useAuth();
  const canWrite =
    session?.role === "admin" || session?.role === "inventory_manager";
  const isAdmin = session?.role === "admin";

  const [items, setItems] = useState<ProductItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [sorting, setSorting] = useState<SortingState>([]);

  // Inline stock editing state
  const [editingSku, setEditingSku] = useState<string | null>(null);
  const [editingQty, setEditingQty] = useState<string>("");
  const [savingSku, setSavingSku] = useState<string | null>(null);

  // Add Product modal state
  const [addOpen, setAddOpen] = useState(false);
  const [newSku, setNewSku] = useState("");
  const [newName, setNewName] = useState("");
  const [newCategory, setNewCategory] = useState("Running Footwear");
  const [newPrice, setNewPrice] = useState("140");
  const [newCost, setNewCost] = useState("60");
  const [newThreshold, setNewThreshold] = useState("20");
  const [newQty, setNewQty] = useState("50");
  const [newWarehouse, setNewWarehouse] = useState("WH-PDX-A1");
  const [creating, setCreating] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploading, setUploading] = useState(false);

  const fetchProducts = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<ProductsResponse>("/api/products", {
        token: session.token,
      });
      setItems(data.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load inventory.");
    } finally {
      setLoading(false);
    }
  }, [session]);

  useEffect(() => {
    void fetchProducts();
  }, [fetchProducts]);

  const categories = useMemo(() => {
    const set = new Set(items.map((i) => i.category));
    return ["ALL", ...Array.from(set).sort()];
  }, [items]);

  const filteredItems = useMemo(() => {
    const term = search.trim().toLowerCase();
    return items.filter((item) => {
      if (categoryFilter !== "ALL" && item.category !== categoryFilter) {
        return false;
      }
      const isLow = item.quantity_on_hand <= item.reorder_threshold;
      if (lowStockOnly && !isLow) return false;
      if (!term) return true;
      return (
        item.sku.toLowerCase().includes(term) ||
        item.name.toLowerCase().includes(term) ||
        item.category.toLowerCase().includes(term)
      );
    });
  }, [items, search, categoryFilter, lowStockOnly]);

  const lowStockCount = useMemo(
    () => items.filter((i) => i.quantity_on_hand <= i.reorder_threshold).length,
    [items]
  );

  const totalUnits = useMemo(
    () => items.reduce((sum, i) => sum + i.quantity_on_hand, 0),
    [items]
  );

  const handleSaveStock = useCallback(
    async (sku: string) => {
      if (!session || !canWrite) return;
      const parsed = Number.parseInt(editingQty, 10);
      if (Number.isNaN(parsed) || parsed < 0) {
        setError("Stock quantity must be a non-negative integer.");
        return;
      }
      setSavingSku(sku);
      setError(null);
      setBanner(null);
      try {
        await apiFetch(`/api/inventory/${encodeURIComponent(sku)}`, {
          method: "PATCH",
          token: session.token,
          body: JSON.stringify({ quantity_on_hand: parsed }),
        });
        setEditingSku(null);
        setBanner(`Updated stock for ${sku} to ${parsed} units.`);
        await fetchProducts();
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Failed to update stock.");
      } finally {
        setSavingSku(null);
      }
    },
    [session, canWrite, editingQty, fetchProducts]
  );

  const handleDeleteProduct = useCallback(
    async (sku: string) => {
      if (!session || !isAdmin) return;
      if (!window.confirm(`Permanently delete SKU ${sku}? This cannot be undone.`)) {
        return;
      }
      setError(null);
      setBanner(null);
      try {
        await apiFetch(`/api/products/${encodeURIComponent(sku)}`, {
          method: "DELETE",
          token: session.token,
        });
        setBanner(`Deleted product ${sku}.`);
        await fetchProducts();
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Delete failed.");
      }
    },
    [session, isAdmin, fetchProducts]
  );

  async function handleCreateProduct(e: React.FormEvent) {
    e.preventDefault();
    if (!session || !canWrite) return;
    setCreating(true);
    setError(null);
    setBanner(null);
    try {
      await apiFetch("/api/products", {
        method: "POST",
        token: session.token,
        body: JSON.stringify({
          sku: newSku.trim().toUpperCase(),
          name: newName.trim(),
          category: newCategory.trim(),
          unit_price: Number.parseFloat(newPrice),
          cost_price: Number.parseFloat(newCost || "0"),
          reorder_threshold: Number.parseInt(newThreshold || "15", 10),
          quantity_on_hand: Number.parseInt(newQty || "0", 10),
          warehouse_location: newWarehouse.trim() || "WH-PDX-A1",
        }),
      });
      setAddOpen(false);
      setNewSku("");
      setNewName("");
      setBanner("Product created successfully.");
      await fetchProducts();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to create product.");
    } finally {
      setCreating(false);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !session || !canWrite) return;

    setUploading(true);
    setError(null);
    setBanner(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiFetch<UploadResponse>("/api/excel/upload", {
        method: "POST",
        token: session.token,
        body: formData,
      });
      setBanner(
        `Bulk import complete: ${res.created} created, ${res.updated} updated (${res.total_processed} processed).`
      );
      await fetchProducts();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Excel/CSV upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleDownload(format: "xlsx" | "csv") {
    if (!session) return;
    setError(null);
    try {
      await downloadAuthenticatedFile(
        `/api/excel/download?format=${format}`,
        session.token,
        `inventory_export.${format}`
      );
      setBanner(`Downloaded inventory_export.${format}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Download failed.");
    }
  }

  const columns = useMemo<ColumnDef<ProductItem>[]>(
    () => [
      {
        accessorKey: "sku",
        header: "SKU",
        cell: ({ row }) => (
          <span className="font-mono text-xs font-semibold text-slate-900">
            {row.original.sku}
          </span>
        ),
      },
      {
        accessorKey: "name",
        header: "Name",
        cell: ({ row }) => (
          <div>
            <div className="font-medium text-slate-900">{row.original.name}</div>
            <div className="text-[11px] text-slate-400">
              {row.original.warehouse_location}
            </div>
          </div>
        ),
      },
      {
        accessorKey: "category",
        header: "Category",
        cell: ({ row }) => (
          <Badge variant="secondary">{row.original.category}</Badge>
        ),
      },
      {
        accessorKey: "unit_price",
        header: "Unit Price",
        cell: ({ row }) => (
          <span className="font-medium tabular-nums">
            ${row.original.unit_price.toFixed(2)}
          </span>
        ),
      },
      {
        accessorKey: "quantity_on_hand",
        header: "Stock Qty",
        cell: ({ row }) => {
          const item = row.original;
          const isEditing = editingSku === item.sku;
          const isLow = item.quantity_on_hand <= item.reorder_threshold;

          if (isEditing && canWrite) {
            return (
              <div className="flex items-center gap-1.5">
                <Input
                  type="number"
                  min={0}
                  value={editingQty}
                  onChange={(e) => setEditingQty(e.target.value)}
                  className="h-7 w-20 text-xs"
                />
                <Button
                  type="button"
                  size="icon"
                  variant="accent"
                  className="h-7 w-7"
                  disabled={savingSku === item.sku}
                  onClick={() => void handleSaveStock(item.sku)}
                >
                  <Check className="h-3.5 w-3.5" />
                </Button>
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  className="h-7 w-7"
                  onClick={() => setEditingSku(null)}
                >
                  <X className="h-3.5 w-3.5" />
                </Button>
              </div>
            );
          }

          return (
            <div className="flex items-center gap-2">
              <span
                className={
                  isLow
                    ? "font-semibold tabular-nums text-amber-700"
                    : "font-medium tabular-nums text-slate-900"
                }
              >
                {item.quantity_on_hand}
              </span>
              {isLow ? (
                <Badge variant="warning" className="gap-1">
                  <AlertTriangle className="h-3 w-3" />
                  Low Stock
                </Badge>
              ) : null}
            </div>
          );
        },
      },
      {
        accessorKey: "reorder_threshold",
        header: "Reorder Threshold",
        cell: ({ row }) => (
          <span className="tabular-nums text-slate-600">
            {row.original.reorder_threshold}
          </span>
        ),
      },
      {
        id: "actions",
        header: "Actions",
        cell: ({ row }) => {
          const item = row.original;
          if (!canWrite && !isAdmin) {
            return <span className="text-xs text-slate-400">Read-only</span>;
          }
          return (
            <div className="flex items-center gap-1.5">
              {canWrite ? (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setEditingSku(item.sku);
                    setEditingQty(String(item.quantity_on_hand));
                  }}
                >
                  <Pencil className="h-3 w-3" />
                  Edit Stock
                </Button>
              ) : null}
              {isAdmin ? (
                <Button
                  type="button"
                  size="sm"
                  variant="destructive"
                  onClick={() => void handleDeleteProduct(item.sku)}
                >
                  <Trash2 className="h-3 w-3" />
                  Delete
                </Button>
              ) : null}
            </div>
          );
        },
      },
    ],
    [
      canWrite,
      isAdmin,
      editingSku,
      editingQty,
      savingSku,
      handleSaveStock,
      handleDeleteProduct,
    ]
  );

  const table = useReactTable({
    data: filteredItems,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Inventory &amp; Excel Operations
          </h1>
          <p className="text-sm text-slate-500">
            Manage Nike D2C SKUs, inline stock levels, and bulk spreadsheet import/export.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleDownload("xlsx")}
          >
            <Download className="h-3.5 w-3.5" />
            Download .xlsx
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleDownload("csv")}
          >
            <Download className="h-3.5 w-3.5" />
            Download .csv
          </Button>
          {canWrite ? (
            <>
              <input
                ref={fileInputRef}
                type="file"
                accept=".xlsx,.xls,.csv"
                className="hidden"
                onChange={(e) => void handleFileUpload(e)}
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
              >
                <Upload className="h-3.5 w-3.5" />
                {uploading ? "Uploading..." : "Upload Excel/CSV"}
              </Button>
              <Button
                type="button"
                variant="accent"
                size="sm"
                onClick={() => setAddOpen(true)}
              >
                <Plus className="h-3.5 w-3.5" />
                Add Product
              </Button>
            </>
          ) : null}
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Total Active SKUs
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-slate-900">{items.length}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Total Units on Hand
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-slate-900">{totalUnits}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Low Stock Alerts
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-[#f27c22]">{lowStockCount}</div>
          </CardContent>
        </Card>
      </div>

      {banner ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {banner}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">
          {error}
        </div>
      ) : null}

      {/* Filters + TanStack Table */}
      <Card>
        <CardHeader className="border-b border-slate-100 pb-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="relative w-full max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search SKU, product, or category..."
                className="pl-9"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="h-9 rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-[#f27c22]"
              >
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat === "ALL" ? "All Categories" : cat}
                  </option>
                ))}
              </select>

              <Button
                type="button"
                size="sm"
                variant={lowStockOnly ? "accent" : "outline"}
                onClick={() => setLowStockOnly((v) => !v)}
              >
                <AlertTriangle className="h-3.5 w-3.5" />
                Low Stock Only
              </Button>

              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => void fetchProducts()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </Button>
            </div>
          </div>
        </CardHeader>

        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((header) => (
                      <th key={header.id} className="px-4 py-3 font-semibold">
                        {header.isPlaceholder ? null : (
                          <button
                            type="button"
                            className="inline-flex items-center gap-1 hover:text-slate-900"
                            onClick={header.column.getToggleSortingHandler()}
                          >
                            {flexRender(
                              header.column.columnDef.header,
                              header.getContext()
                            )}
                            {header.column.getCanSort() ? (
                              <ArrowUpDown className="h-3 w-3 text-slate-400" />
                            ) : null}
                          </button>
                        )}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td
                      colSpan={columns.length}
                      className="px-4 py-8 text-center text-slate-500"
                    >
                      Loading inventory...
                    </td>
                  </tr>
                ) : table.getRowModel().rows.length === 0 ? (
                  <tr>
                    <td
                      colSpan={columns.length}
                      className="px-4 py-8 text-center text-slate-500"
                    >
                      No products match the current filters.
                    </td>
                  </tr>
                ) : (
                  table.getRowModel().rows.map((row) => (
                    <tr key={row.id} className="hover:bg-slate-50/80">
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-4 py-3 align-middle">
                          {flexRender(
                            cell.column.columnDef.cell,
                            cell.getContext()
                          )}
                        </td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Add Product Modal */}
      <Modal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        title="Add New Product"
        description="Create a new SKU and initialize its warehouse inventory record."
      >
        <form onSubmit={handleCreateProduct} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                SKU
              </label>
              <Input
                required
                value={newSku}
                onChange={(e) => setNewSku(e.target.value)}
                placeholder="NKE-ZOOM-001"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Category
              </label>
              <Input
                required
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
                placeholder="Running Footwear"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Product Name
            </label>
            <Input
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Nike ZoomX Streakfly"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Unit Price ($)
              </label>
              <Input
                required
                type="number"
                step="0.01"
                min="0.01"
                value={newPrice}
                onChange={(e) => setNewPrice(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Cost Price ($)
              </label>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={newCost}
                onChange={(e) => setNewCost(e.target.value)}
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Initial Stock
              </label>
              <Input
                type="number"
                min="0"
                value={newQty}
                onChange={(e) => setNewQty(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Reorder Threshold
              </label>
              <Input
                type="number"
                min="0"
                value={newThreshold}
                onChange={(e) => setNewThreshold(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Warehouse
              </label>
              <Input
                value={newWarehouse}
                onChange={(e) => setNewWarehouse(e.target.value)}
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setAddOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="accent" disabled={creating}>
              {creating ? "Saving..." : "Create Product"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
