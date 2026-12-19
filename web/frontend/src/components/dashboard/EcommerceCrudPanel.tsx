import { useCallback, useEffect, useState } from "react";
import {
  Eye,
  Package,
  Pencil,
  Plus,
  Search,
  ShoppingCart,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { api } from "@/api/client";
import type {
  CategoryItem,
  ClientDetail,
  ClientItem,
  OrderDetail,
  OrderSummary,
  ProductItem,
} from "@/api/types";
import { ConfirmModal } from "@/components/ConfirmModal";
import { Pagination } from "@/components/Pagination";
import { LoadingState } from "@/components/LoadingState";
import {
  MODEL_COLORS,
  MODEL_LABELS,
  MODEL_ORDER,
  ORDER_STATUS_OPTIONS,
  PAYMENT_MODE_OPTIONS,
  formatCurrency,
  type ModelKey,
} from "@/constants/theme";
import { useApp } from "@/context/AppContext";

type CrudTab = "clients" | "products" | "orders";

export function EcommerceCrudPanel() {
  const { dataset, pushToast } = useApp();
  const [model, setModel] = useState<ModelKey>("mysql");
  const [tab, setTab] = useState<CrudTab>("clients");

  // Clients state
  const [clients, setClients] = useState<ClientItem[]>([]);
  const [clientsTotal, setClientsTotal] = useState(0);
  const [clientsPage, setClientsPage] = useState(1);
  const [clientSearch, setClientSearch] = useState("");
  const [clientDetail, setClientDetail] = useState<ClientDetail | null>(null);
  const [clientFormOpen, setClientFormOpen] = useState(false);
  const [editingClient, setEditingClient] = useState<ClientItem | null>(null);
  const [clientForm, setClientForm] = useState({
    nom: "",
    email: "",
    ville: "Paris",
    region: "Île-de-France",
    statut: "ACTIF" as "ACTIF" | "INACTIF",
  });

  // Products state
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [products, setProducts] = useState<ProductItem[]>([]);
  const [productsTotal, setProductsTotal] = useState(0);
  const [productsPage, setProductsPage] = useState(1);
  const [productSearch, setProductSearch] = useState("");
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [productFormOpen, setProductFormOpen] = useState(false);
  const [editingProduct, setEditingProduct] = useState<ProductItem | null>(null);
  const [productForm, setProductForm] = useState({
    nom: "",
    id_categorie: 1,
    prix: 49.9,
    quantite: 25,
    seuil_alerte: 10,
    actif: true,
  });

  // Orders state
  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [ordersTotal, setOrdersTotal] = useState(0);
  const [ordersPage, setOrdersPage] = useState(1);
  const [orderStatusFilter, setOrderStatusFilter] = useState("");
  const [orderVilleFilter, setOrderVilleFilter] = useState("");
  const [orderDetail, setOrderDetail] = useState<OrderDetail | null>(null);
  const [orderFormOpen, setOrderFormOpen] = useState(false);
  const [orderForm, setOrderForm] = useState({
    id_client: 1,
    ville_livraison: "Paris",
    statut: "PAYEE",
    id_produit: 1,
    quantite: 1,
    mode_paiement: "CARTE",
  });

  const [loading, setLoading] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<{ kind: "client" | "product"; id: number; label: string } | null>(null);

  const loadClients = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getClients(model, dataset, clientSearch, undefined, clientsPage, 10);
      setClients(res.items);
      setClientsTotal(res.total);
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur chargement clients");
    } finally {
      setLoading(false);
    }
  }, [model, dataset, clientSearch, clientsPage, pushToast]);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    try {
      const [cats, prods] = await Promise.all([
        api.getCategories(model, dataset),
        api.getProducts(model, dataset, productSearch, null, lowStockOnly, productsPage, 10),
      ]);
      setCategories(cats.items);
      setProducts(prods.items);
      setProductsTotal(prods.total);
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur chargement produits");
    } finally {
      setLoading(false);
    }
  }, [model, dataset, productSearch, lowStockOnly, productsPage, pushToast]);

  const loadOrders = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getOrders(model, dataset, orderStatusFilter, orderVilleFilter, ordersPage, 10);
      setOrders(res.items);
      setOrdersTotal(res.total);
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur chargement commandes");
    } finally {
      setLoading(false);
    }
  }, [model, dataset, orderStatusFilter, orderVilleFilter, ordersPage, pushToast]);

  useEffect(() => {
    if (tab === "clients") void loadClients();
    if (tab === "products") void loadProducts();
    if (tab === "orders") void loadOrders();
  }, [tab, loadClients, loadProducts, loadOrders]);

  // Save Client
  const submitClient = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editingClient) {
        await api.updateClient(model, editingClient.id_client, dataset, clientForm);
        pushToast("success", `Client #${editingClient.id_client} mis à jour dans ${MODEL_LABELS[model]}.`);
      } else {
        const created = await api.createClient(model, dataset, clientForm);
        pushToast("success", `Client #${created.id_client} créé dans ${MODEL_LABELS[model]}.`);
      }
      setClientFormOpen(false);
      setEditingClient(null);
      await loadClients();
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur lors de l'enregistrement");
    }
  };

  // Save Product
  const submitProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editingProduct) {
        await api.updateProduct(model, editingProduct.id_produit, dataset, {
          nom: productForm.nom,
          id_categorie: productForm.id_categorie,
          prix: productForm.prix,
          actif: productForm.actif,
        });
        await api.updateStock(model, editingProduct.id_produit, dataset, productForm.quantite, productForm.seuil_alerte);
        pushToast("success", `Produit #${editingProduct.id_produit} et stock mis à jour.`);
      } else {
        const created = await api.createProduct(model, dataset, productForm);
        pushToast("success", `Produit #${created.id_produit} ajouté dans ${MODEL_LABELS[model]}.`);
      }
      setProductFormOpen(false);
      setEditingProduct(null);
      await loadProducts();
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur produit");
    }
  };

  // Quick stock edit
  const adjustStock = async (prod: ProductItem, delta: number) => {
    const nextQty = Math.max(0, prod.quantite + delta);
    try {
      await api.updateStock(model, prod.id_produit, dataset, nextQty, prod.seuil_alerte);
      pushToast("success", `Stock #${prod.id_produit} mis à jour : ${nextQty}.`);
      await loadProducts();
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur mise à jour stock");
    }
  };

  // Create order
  const submitOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await api.createOrder(model, dataset, {
        id_client: Number(orderForm.id_client),
        ville_livraison: orderForm.ville_livraison,
        statut: orderForm.statut,
        mode_paiement: orderForm.mode_paiement,
        statut_paiement: "ACCEPTE",
        items: [{ id_produit: Number(orderForm.id_produit), quantite: Number(orderForm.quantite) }],
      });
      pushToast("success", `Commande #${created.id_commande} créée (transaction ACID réussie).`);
      setOrderFormOpen(false);
      setOrderDetail(created);
      await loadOrders();
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Impossible de créer la commande");
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      if (deleteTarget.kind === "client") {
        await api.deleteClient(model, deleteTarget.id, dataset);
        pushToast("success", `Client #${deleteTarget.id} supprimé.`);
        await loadClients();
      } else {
        await api.deleteProduct(model, deleteTarget.id, dataset);
        pushToast("success", `Produit #${deleteTarget.id} supprimé.`);
        await loadProducts();
      }
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Suppression refusée");
    } finally {
      setDeleteTarget(null);
    }
  };

  return (
    <div className="cyber-panel-static p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Selecteur de modele actif pour le CRUD */}
        <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-[#263849] bg-[#0D1420] p-1">
          {MODEL_ORDER.map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => {
                setModel(m);
                setClientsPage(1);
                setProductsPage(1);
                setOrdersPage(1);
              }}
              className="rounded-md px-3 py-1.5 text-xs font-medium transition-all"
              style={
                model === m
                  ? {
                      backgroundColor: `${MODEL_COLORS[m]}26`,
                      border: `1px solid ${MODEL_COLORS[m]}88`,
                      color: "#EAF2FA",
                    }
                  : { border: "1px solid transparent", color: "#8FA3B8" }
              }
            >
              {MODEL_LABELS[m]}
            </button>
          ))}
        </div>

        {/* Sous-onglets metier */}
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "clients" as CrudTab, label: "Clients", icon: Users },
            { id: "products" as CrudTab, label: "Produits & stocks", icon: Package },
            { id: "orders" as CrudTab, label: "Commandes", icon: ShoppingCart },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-all ${
                  tab === item.id
                    ? "border-[#00D9FF]/50 bg-[#00D9FF]/15 text-[#00D9FF]"
                    : "border-[#263849] bg-[#0D1420] text-[#8FA3B8] hover:text-[#EAF2FA]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* A. CLIENTS */}
      {tab === "clients" && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="relative flex-1 min-w-[200px] max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#5F7891]" />
              <input
                type="text"
                placeholder="Rechercher nom, email ou ville..."
                value={clientSearch}
                onChange={(e) => {
                  setClientSearch(e.target.value);
                  setClientsPage(1);
                }}
                className="cyber-input w-full py-2 pl-9 pr-3 text-xs"
              />
            </div>
            <button
              type="button"
              onClick={() => {
                setEditingClient(null);
                setClientForm({ nom: "", email: "", ville: "Paris", region: "Île-de-France", statut: "ACTIF" });
                setClientFormOpen(true);
              }}
              className="cyber-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
            >
              <Plus className="h-3.5 w-3.5" /> Ajouter un client
            </button>
          </div>

          {loading ? (
            <LoadingState label="Chargement des clients..." />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-[#263849] bg-[#0D1420]">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#263849] text-[11px] uppercase text-[#8FA3B8]">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">Nom</th>
                    <th className="px-3 py-2">Email</th>
                    <th className="px-3 py-2">Ville</th>
                    <th className="px-3 py-2">Statut</th>
                    <th className="px-3 py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1C2A3B]">
                  {clients.map((c) => (
                    <tr key={c.id_client} className="hover:bg-[#142235]">
                      <td className="px-3 py-2 font-mono text-[#00D9FF]">#{c.id_client}</td>
                      <td className="px-3 py-2 font-medium text-[#EAF2FA]">{c.nom}</td>
                      <td className="px-3 py-2 text-[#8FA3B8]">{c.email}</td>
                      <td className="px-3 py-2 text-[#B8CCE0]">{c.ville}</td>
                      <td className="px-3 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            c.statut === "ACTIF"
                              ? "bg-[#22C55E]/15 text-[#86EFAC]"
                              : "bg-[#FF9D42]/15 text-[#FED7AA]"
                          }`}
                        >
                          {c.statut}
                        </span>
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => void api.getClientDetail(model, c.id_client, dataset).then(setClientDetail)}
                            className="rounded p-1.5 text-[#8FA3B8] hover:bg-[#1C2A3B] hover:text-[#00D9FF]"
                            title="Détails"
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingClient(c);
                              setClientForm({
                                nom: c.nom,
                                email: c.email,
                                ville: c.ville,
                                region: c.region,
                                statut: c.statut,
                              });
                              setClientFormOpen(true);
                            }}
                            className="rounded p-1.5 text-[#8FA3B8] hover:bg-[#1C2A3B] hover:text-[#FF9D42]"
                            title="Modifier"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setDeleteTarget({ kind: "client", id: c.id_client, label: c.nom })
                            }
                            className="rounded p-1.5 text-[#8FA3B8] hover:bg-red-500/20 hover:text-red-400"
                            title="Supprimer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={clientsPage} pageSize={10} total={clientsTotal} onChange={setClientsPage} />
        </div>
      )}

      {/* B. PRODUITS & STOCKS */}
      {tab === "products" && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-[200px]">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#5F7891]" />
                <input
                  type="text"
                  placeholder="Rechercher un produit..."
                  value={productSearch}
                  onChange={(e) => {
                    setProductSearch(e.target.value);
                    setProductsPage(1);
                  }}
                  className="cyber-input w-full py-2 pl-9 pr-3 text-xs"
                />
              </div>
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#263849] bg-[#0D1420] px-3 py-2 text-xs text-[#FF9D42]">
                <input
                  type="checkbox"
                  checked={lowStockOnly}
                  onChange={(e) => {
                    setLowStockOnly(e.target.checked);
                    setProductsPage(1);
                  }}
                  className="accent-[#FF9D42]"
                />
                Stock faible uniquement
              </label>
            </div>
            <button
              type="button"
              onClick={() => {
                setEditingProduct(null);
                setProductForm({
                  nom: "",
                  id_categorie: categories[0]?.id_categorie ?? 1,
                  prix: 49.9,
                  quantite: 25,
                  seuil_alerte: 10,
                  actif: true,
                });
                setProductFormOpen(true);
              }}
              className="cyber-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
            >
              <Plus className="h-3.5 w-3.5" /> Ajouter un produit
            </button>
          </div>

          {loading ? (
            <LoadingState label="Chargement des produits..." />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-[#263849] bg-[#0D1420]">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#263849] text-[11px] uppercase text-[#8FA3B8]">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">Produit</th>
                    <th className="px-3 py-2">Catégorie</th>
                    <th className="px-3 py-2 text-right">Prix</th>
                    <th className="px-3 py-2 text-center">Stock / Seuil</th>
                    <th className="px-3 py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1C2A3B]">
                  {products.map((p) => {
                    const isLow = p.quantite <= p.seuil_alerte;
                    return (
                      <tr key={p.id_produit} className="hover:bg-[#142235]">
                        <td className="px-3 py-2 font-mono text-[#00D9FF]">#{p.id_produit}</td>
                        <td className="px-3 py-2 font-medium text-[#EAF2FA]">{p.nom}</td>
                        <td className="px-3 py-2 text-[#8FA3B8]">{p.categorie}</td>
                        <td className="px-3 py-2 text-right font-mono">{formatCurrency(p.prix)}</td>
                        <td className="px-3 py-2">
                          <div className="flex items-center justify-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void adjustStock(p, -1)}
                              className="h-5 w-5 rounded border border-[#263849] bg-[#162436] text-[11px] hover:border-[#00D9FF]"
                            >
                              -
                            </button>
                            <span
                              className={`min-w-[54px] rounded-full px-2 py-0.5 text-center font-mono text-[10px] font-semibold ${
                                isLow ? "bg-red-500/20 text-red-300" : "bg-[#22C55E]/15 text-[#86EFAC]"
                              }`}
                            >
                              {p.quantite} / {p.seuil_alerte}
                            </span>
                            <button
                              type="button"
                              onClick={() => void adjustStock(p, 5)}
                              className="h-5 rounded border border-[#263849] bg-[#162436] px-1.5 text-[10px] hover:border-[#00D9FF]"
                            >
                              +5
                            </button>
                          </div>
                        </td>
                        <td className="px-3 py-2">
                          <div className="flex justify-end gap-1">
                            <button
                              type="button"
                              onClick={() => {
                                setEditingProduct(p);
                                setProductForm({
                                  nom: p.nom,
                                  id_categorie: p.id_categorie,
                                  prix: p.prix,
                                  quantite: p.quantite,
                                  seuil_alerte: p.seuil_alerte,
                                  actif: p.actif,
                                });
                                setProductFormOpen(true);
                              }}
                              className="rounded p-1.5 text-[#8FA3B8] hover:bg-[#1C2A3B] hover:text-[#FF9D42]"
                              title="Modifier"
                            >
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => setDeleteTarget({ kind: "product", id: p.id_produit, label: p.nom })}
                              className="rounded p-1.5 text-[#8FA3B8] hover:bg-red-500/20 hover:text-red-400"
                              title="Supprimer"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={productsPage} pageSize={10} total={productsTotal} onChange={setProductsPage} />
        </div>
      )}

      {/* C. COMMANDES */}
      {tab === "orders" && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <select
                value={orderStatusFilter}
                onChange={(e) => {
                  setOrderStatusFilter(e.target.value);
                  setOrdersPage(1);
                }}
                className="cyber-input px-3 py-2 text-xs"
              >
                <option value="">Tous les statuts</option>
                {ORDER_STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <input
                type="text"
                placeholder="Filtrer par ville..."
                value={orderVilleFilter}
                onChange={(e) => {
                  setOrderVilleFilter(e.target.value);
                  setOrdersPage(1);
                }}
                className="cyber-input px-3 py-2 text-xs"
              />
            </div>
            <button
              type="button"
              onClick={() => setOrderFormOpen(true)}
              className="cyber-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
            >
              <Plus className="h-3.5 w-3.5" /> Créer une commande
            </button>
          </div>

          {loading ? (
            <LoadingState label="Chargement des commandes..." />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-[#263849] bg-[#0D1420]">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#263849] text-[11px] uppercase text-[#8FA3B8]">
                  <tr>
                    <th className="px-3 py-2">Commande</th>
                    <th className="px-3 py-2">Client</th>
                    <th className="px-3 py-2">Ville</th>
                    <th className="px-3 py-2">Statut</th>
                    <th className="px-3 py-2 text-right">Montant</th>
                    <th className="px-3 py-2">Paiement</th>
                    <th className="px-3 py-2 text-right">Détail</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1C2A3B]">
                  {orders.map((o) => (
                    <tr key={o.id_commande} className="hover:bg-[#142235]">
                      <td className="px-3 py-2 font-mono text-[#00D9FF]">#{o.id_commande}</td>
                      <td className="px-3 py-2 text-[#EAF2FA]">{o.nom_client}</td>
                      <td className="px-3 py-2 text-[#8FA3B8]">{o.ville_livraison}</td>
                      <td className="px-3 py-2">
                        <span className="rounded-full border border-[#263849] bg-[#162436] px-2 py-0.5 text-[10px] font-semibold text-[#EAF2FA]">
                          {o.statut}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right font-mono">{formatCurrency(o.montant_total)}</td>
                      <td className="px-3 py-2 text-[11px] text-[#8FA3B8]">
                        {o.mode_paiement ? `${o.mode_paiement} (${o.statut_paiement ?? ""})` : "Aucun"}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          onClick={() => void api.getOrderDetail(model, o.id_commande, dataset).then(setOrderDetail)}
                          className="rounded p-1.5 text-[#8FA3B8] hover:bg-[#1C2A3B] hover:text-[#00D9FF]"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination page={ordersPage} pageSize={10} total={ordersTotal} onChange={setOrdersPage} />
        </div>
      )}

      {/* Modales Formulaire & Detail */}
      {clientFormOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <form onSubmit={(e) => void submitClient(e)} className="cyber-panel-static w-full max-w-md space-y-3 p-5">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold">{editingClient ? "Modifier le client" : "Nouveau client"} ({MODEL_LABELS[model]})</h4>
              <button type="button" onClick={() => setClientFormOpen(false)}><X className="h-4 w-4 text-[#8FA3B8]" /></button>
            </div>
            <input required placeholder="Nom complet" value={clientForm.nom} onChange={(e) => setClientForm({ ...clientForm, nom: e.target.value })} className="cyber-input w-full px-3 py-2 text-xs" />
            <input required type="email" placeholder="Email" value={clientForm.email} onChange={(e) => setClientForm({ ...clientForm, email: e.target.value })} className="cyber-input w-full px-3 py-2 text-xs" />
            <div className="grid grid-cols-2 gap-2">
              <input required placeholder="Ville" value={clientForm.ville} onChange={(e) => setClientForm({ ...clientForm, ville: e.target.value })} className="cyber-input w-full px-3 py-2 text-xs" />
              <input required placeholder="Région" value={clientForm.region} onChange={(e) => setClientForm({ ...clientForm, region: e.target.value })} className="cyber-input w-full px-3 py-2 text-xs" />
            </div>
            <select value={clientForm.statut} onChange={(e) => setClientForm({ ...clientForm, statut: e.target.value as "ACTIF" | "INACTIF" })} className="cyber-input w-full px-3 py-2 text-xs">
              <option value="ACTIF">ACTIF</option>
              <option value="INACTIF">INACTIF</option>
            </select>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setClientFormOpen(false)} className="cyber-btn-secondary px-3 py-1.5 text-xs">Annuler</button>
              <button type="submit" className="cyber-btn-primary px-4 py-1.5 text-xs">Enregistrer</button>
            </div>
          </form>
        </div>
      )}

      {productFormOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <form onSubmit={(e) => void submitProduct(e)} className="cyber-panel-static w-full max-w-md space-y-3 p-5">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold">{editingProduct ? "Modifier le produit" : "Nouveau produit"} ({MODEL_LABELS[model]})</h4>
              <button type="button" onClick={() => setProductFormOpen(false)}><X className="h-4 w-4 text-[#8FA3B8]" /></button>
            </div>
            <input required placeholder="Nom du produit" value={productForm.nom} onChange={(e) => setProductForm({ ...productForm, nom: e.target.value })} className="cyber-input w-full px-3 py-2 text-xs" />
            <select value={productForm.id_categorie} onChange={(e) => setProductForm({ ...productForm, id_categorie: Number(e.target.value) })} className="cyber-input w-full px-3 py-2 text-xs">
              {categories.map((c) => <option key={c.id_categorie} value={c.id_categorie}>{c.libelle}</option>)}
            </select>
            <div className="grid grid-cols-3 gap-2">
              <label className="text-[10px] text-[#8FA3B8]">Prix (€)
                <input required type="number" step="0.01" min={0} value={productForm.prix} onChange={(e) => setProductForm({ ...productForm, prix: Number(e.target.value) })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs" />
              </label>
              <label className="text-[10px] text-[#8FA3B8]">Quantité
                <input required type="number" min={0} value={productForm.quantite} onChange={(e) => setProductForm({ ...productForm, quantite: Number(e.target.value) })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs" />
              </label>
              <label className="text-[10px] text-[#8FA3B8]">Seuil
                <input required type="number" min={0} value={productForm.seuil_alerte} onChange={(e) => setProductForm({ ...productForm, seuil_alerte: Number(e.target.value) })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs" />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setProductFormOpen(false)} className="cyber-btn-secondary px-3 py-1.5 text-xs">Annuler</button>
              <button type="submit" className="cyber-btn-primary px-4 py-1.5 text-xs">Enregistrer</button>
            </div>
          </form>
        </div>
      )}

      {orderFormOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <form onSubmit={(e) => void submitOrder(e)} className="cyber-panel-static w-full max-w-md space-y-3 p-5">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold">Nouvelle commande transactionnelle ({MODEL_LABELS[model]})</h4>
              <button type="button" onClick={() => setOrderFormOpen(false)}><X className="h-4 w-4 text-[#8FA3B8]" /></button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-[10px] text-[#8FA3B8]">ID Client
                <input required type="number" min={1} value={orderForm.id_client} onChange={(e) => setOrderForm({ ...orderForm, id_client: Number(e.target.value) })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs" />
              </label>
              <label className="text-[10px] text-[#8FA3B8]">Ville de livraison
                <input required value={orderForm.ville_livraison} onChange={(e) => setOrderForm({ ...orderForm, ville_livraison: e.target.value })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs" />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-[10px] text-[#8FA3B8]">ID Produit
                <input required type="number" min={1} value={orderForm.id_produit} onChange={(e) => setOrderForm({ ...orderForm, id_produit: Number(e.target.value) })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs" />
              </label>
              <label className="text-[10px] text-[#8FA3B8]">Quantité
                <input required type="number" min={1} value={orderForm.quantite} onChange={(e) => setOrderForm({ ...orderForm, quantite: Number(e.target.value) })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs" />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-[10px] text-[#8FA3B8]">Statut commande
                <select value={orderForm.statut} onChange={(e) => setOrderForm({ ...orderForm, statut: e.target.value })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs">
                  {ORDER_STATUS_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </label>
              <label className="text-[10px] text-[#8FA3B8]">Mode de paiement
                <select value={orderForm.mode_paiement} onChange={(e) => setOrderForm({ ...orderForm, mode_paiement: e.target.value })} className="cyber-input mt-1 w-full px-2 py-1.5 text-xs">
                  {PAYMENT_MODE_OPTIONS.map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setOrderFormOpen(false)} className="cyber-btn-secondary px-3 py-1.5 text-xs">Annuler</button>
              <button type="submit" className="cyber-btn-primary px-4 py-1.5 text-xs">Créer (ACID)</button>
            </div>
          </form>
        </div>
      )}

      {clientDetail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="cyber-panel-static w-full max-w-lg space-y-3 p-5 text-xs">
            <div className="flex items-center justify-between border-b border-[#263849] pb-2">
              <h4 className="text-sm font-semibold text-[#EAF2FA]">Client #{clientDetail.id_client} — {clientDetail.nom}</h4>
              <button type="button" onClick={() => setClientDetail(null)}><X className="h-4 w-4 text-[#8FA3B8]" /></button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[#B8CCE0]">
              <div>Email : <strong className="text-[#EAF2FA]">{clientDetail.email}</strong></div>
              <div>Ville : <strong className="text-[#EAF2FA]">{clientDetail.ville} ({clientDetail.region})</strong></div>
              <div>Commandes : <strong className="font-mono text-[#00D9FF]">{clientDetail.order_count}</strong></div>
              <div>Total dépensé : <strong className="font-mono text-[#22C55E]">{formatCurrency(clientDetail.total_spent)}</strong></div>
            </div>
            {clientDetail.recent_orders.length > 0 && (
              <div className="max-h-40 overflow-y-auto rounded-lg border border-[#263849] bg-[#0D1420]">
                <table className="w-full text-[11px]">
                  <tbody>
                    {clientDetail.recent_orders.map((o) => (
                      <tr key={o.id_commande} className="border-b border-[#1C2A3B]">
                        <td className="px-2.5 py-1.5 font-mono text-[#00D9FF]">#{o.id_commande}</td>
                        <td className="px-2.5 py-1.5">{o.date_commande}</td>
                        <td className="px-2.5 py-1.5">{o.statut}</td>
                        <td className="px-2.5 py-1.5 text-right font-mono">{formatCurrency(o.montant_total)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {orderDetail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="cyber-panel-static w-full max-w-xl space-y-3 p-5 text-xs">
            <div className="flex items-center justify-between border-b border-[#263849] pb-2">
              <h4 className="text-sm font-semibold text-[#EAF2FA]">Commande #{orderDetail.id_commande} ({MODEL_LABELS[orderDetail.model]})</h4>
              <button type="button" onClick={() => setOrderDetail(null)}><X className="h-4 w-4 text-[#8FA3B8]" /></button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[#B8CCE0]">
              <div>Client : <strong className="text-[#EAF2FA]">{orderDetail.client.nom}</strong></div>
              <div>Livraison : <strong className="text-[#EAF2FA]">{orderDetail.ville_livraison}</strong></div>
              <div>Statut : <strong className="text-[#00D9FF]">{orderDetail.statut}</strong></div>
              <div>Total : <strong className="font-mono text-[#22C55E]">{formatCurrency(orderDetail.montant_total)}</strong></div>
            </div>
            <div className="rounded-lg border border-[#263849] bg-[#0D1420]">
              <table className="w-full text-[11px]">
                <thead className="border-b border-[#263849] text-[#8FA3B8]">
                  <tr><th className="px-2.5 py-1.5 text-left">Produit</th><th className="px-2.5 py-1.5 text-right">Qté</th><th className="px-2.5 py-1.5 text-right">PU</th><th className="px-2.5 py-1.5 text-right">Sous-total</th></tr>
                </thead>
                <tbody>
                  {orderDetail.lignes_commande.map((l) => (
                    <tr key={l.id_ligne} className="border-b border-[#1C2A3B]">
                      <td className="px-2.5 py-1.5">{l.nom_produit}</td>
                      <td className="px-2.5 py-1.5 text-right font-mono">{l.quantite}</td>
                      <td className="px-2.5 py-1.5 text-right font-mono">{formatCurrency(l.prix_unitaire)}</td>
                      <td className="px-2.5 py-1.5 text-right font-mono text-[#00D9FF]">{formatCurrency(l.sous_total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {orderDetail.paiement && (
              <div className="rounded-lg border border-[#22C55E]/30 bg-[#22C55E]/10 px-3 py-2 text-[#BBF7D0]">
                Paiement : <strong>{orderDetail.paiement.mode_paiement}</strong> · {formatCurrency(orderDetail.paiement.montant)} · {orderDetail.paiement.statut}
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmModal
        open={deleteTarget !== null}
        title="Confirmer la suppression"
        description={
          deleteTarget
            ? `Supprimer définitivement '${deleteTarget.label}' (#${deleteTarget.id}) dans ${MODEL_LABELS[model]} ? Les contraintes d'intégrité bloqueront la suppression si des commandes y sont rattachées.`
            : ""
        }
        confirmLabel="Supprimer"
        danger
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
