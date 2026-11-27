import { api } from "@/lib/api";
import { Loader2, Search, ShieldCheck, User as UserIcon } from "lucide-react";
import { useEffect, useState } from "react";
import "./PermissionsPage.css";

type PermissionItem = {
    key: string;
    default: boolean;
    effective: boolean;
    isOverride: boolean;
};

type UserRow = {
    id: string;
    full_name: string;
    email: string;
    role: string;
};

type Catalog = {
    permissions: string[];
    roles: string[];
    defaults: Record<string, string[]>;
};

const GROUP_MAP: Record<string, string> = {
    // POS / Sales
    create_order: "Orders",
    edit_order: "Orders",
    cancel_order: "Orders",
    apply_discount: "Orders",
    approve_discount: "Orders",
    take_payment: "Payments",
    refund_payment: "Payments",
    view_sales: "Sales",
    view_dashboard: "Sales",
    view_reports: "Reports",
    view_financial_reports: "Reports",
    // Inventory
    view_inventory: "Inventory",
    manage_inventory: "Inventory",
    adjust_stock: "Inventory",
    view_wastage: "Inventory",
    manage_wastage: "Inventory",
    manage_transfers: "Inventory",
    approve_transfers: "Inventory",
    // Purchases
    manage_purchases: "Purchases",
    manage_suppliers: "Purchases",
    view_supplier_payables: "Purchases",
    // Customers
    manage_customers: "Customers",
    issue_credit: "Customers",
    view_credit_balances: "Customers",
    // Repairs
    view_repairs: "Repairs",
    manage_repairs: "Repairs",
    // Financial
    manage_expenses: "Financial",
    view_audit_logs: "Financial",
    // Staff
    manage_staff: "Staff",
    view_staff_attendance: "Staff",
    manage_attendance: "Staff",
    view_staff_payroll: "Staff",
    manage_staff_payroll: "Staff",
    // Settings
    manage_settings: "Settings",
    manage_branches: "Settings",
    manage_subscription: "Settings",
    manage_mpesa_settings: "Settings",
    view_mpesa_transactions: "Settings",
};

const GROUP_ORDER = [
    "Orders", "Payments", "Sales", "Inventory",
    "Purchases", "Customers", "Repairs", "Reports",
    "Financial", "Staff", "Settings",
];

export default function PermissionsPage() {
    const [tab, setTab] = useState<"role" | "user">("role");
    const [catalog, setCatalog] = useState<Catalog | null>(null);
    const [users, setUsers] = useState<UserRow[]>([]);
    const [search, setSearch] = useState("");
    const [selectedRole, setSelectedRole] = useState<string>("CASHIER");
    const [selectedUser, setSelectedUser] = useState<UserRow | null>(null);
    const [items, setItems] = useState<PermissionItem[]>([]);
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState<string | null>(null);

    // Load catalog + users
    useEffect(() => {
        Promise.all([
            api.get("/permissions/catalog"),
            api.get("/users"),
        ]).then(([catRes, usersRes]) => {
            setCatalog(catRes.data);
            setUsers(usersRes.data);
            setLoading(false);
        });
    }, []);

    // Load role permissions when role changes
    useEffect(() => {
        if (tab === "role" && catalog) {
            loadRolePermissions(selectedRole);
        }
    }, [selectedRole, tab, catalog]);

    // Load user permissions when user changes
    useEffect(() => {
        if (tab === "user" && selectedUser && catalog) {
            loadUserPermissions(selectedUser.id);
        }
    }, [selectedUser, tab, catalog]);

    const loadRolePermissions = async (role: string) => {
        if (!catalog) return;
        try {
            const res = await api.get(`/permissions/roles/${role}`);
            const overrides: Record<string, boolean> = {};
            res.data.forEach((o: any) => { overrides[o.permission] = o.allowed; });

            const defaults = catalog.defaults[role] || [];
            const items: PermissionItem[] = catalog.permissions.map((key) => {
                const isDefault = defaults.includes(key);
                const isOverride = overrides[key] !== undefined;
                return {
                    key,
                    default: isDefault,
                    effective: isOverride ? overrides[key] : isDefault,
                    isOverride,
                };
            });
            setItems(items);
        } catch (err) {
            console.error(err);
        }
    };

    const loadUserPermissions = async (userId: string) => {
        if (!catalog || !selectedUser) return;
        try {
            const [overridesRes, roleRes] = await Promise.all([
                api.get(`/permissions/users/${userId}`),
                api.get(`/permissions/roles/${selectedUser.role}`),
            ]);
            const userOverrides: Record<string, boolean> = {};
            overridesRes.data.forEach((o: any) => { userOverrides[o.permission] = o.allowed; });

            const roleOverrides: Record<string, boolean> = {};
            roleRes.data.forEach((o: any) => { roleOverrides[o.permission] = o.allowed; });

            const defaults = catalog.defaults[selectedUser.role] || [];
            const items: PermissionItem[] = catalog.permissions.map((key) => {
                const isDefault = defaults.includes(key);
                const roleEffective = roleOverrides[key] !== undefined ? roleOverrides[key] : isDefault;
                const isOverride = userOverrides[key] !== undefined;
                return {
                    key,
                    default: roleEffective,
                    effective: isOverride ? userOverrides[key] : roleEffective,
                    isOverride,
                };
            });
            setItems(items);
        } catch (err) {
            console.error(err);
        }
    };

    const toggleRolePermission = async (key: string) => {
        const item = items.find(i => i.key === key);
        if (!item) return;
        setSaving(key);
        try {
            await api.post(`/permissions/roles/${selectedRole}`, {
                permission: key,
                allowed: !item.effective,
            });
            await loadRolePermissions(selectedRole);
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to save");
        } finally {
            setSaving(null);
        }
    };

    const toggleUserPermission = async (key: string) => {
        if (!selectedUser) return;
        const item = items.find(i => i.key === key);
        if (!item) return;
        setSaving(key);
        try {
            await api.post(`/permissions/users/${selectedUser.id}`, {
                permission: key,
                allowed: !item.effective,
            });
            await loadUserPermissions(selectedUser.id);
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to save");
        } finally {
            setSaving(null);
        }
    };

    const resetRoleOverrides = async () => {
        if (!confirm(`Reset all overrides for ${selectedRole}?`)) return;
        const overridden = items.filter(i => i.isOverride);
        for (const item of overridden) {
            await api.delete(`/permissions/roles/${selectedRole}/${item.key}`);
        }
        loadRolePermissions(selectedRole);
    };

    const resetUserOverrides = async () => {
        if (!selectedUser) return;
        if (!confirm(`Reset all overrides for ${selectedUser.full_name}?`)) return;
        const overridden = items.filter(i => i.isOverride);
        for (const item of overridden) {
            await api.delete(`/permissions/users/${selectedUser.id}/${item.key}`);
        }
        loadUserPermissions(selectedUser.id);
    };

    if (loading || !catalog) {
        return <div className="perms-loading"><Loader2 className="animate-spin mx-auto" /></div>;
    }

    const filteredUsers = users.filter(u =>
        u.full_name.toLowerCase().includes(search.toLowerCase()) ||
        u.email.toLowerCase().includes(search.toLowerCase())
    );

    // Group items
    const grouped: Record<string, PermissionItem[]> = {};
    for (const item of items) {
        const group = GROUP_MAP[item.key] || "Other";
        if (!grouped[group]) grouped[group] = [];
        grouped[group].push(item);
    }

    const overrideCount = items.filter(i => i.isOverride).length;

    return (
        <div className="perms-page">
            <div className="perms-header">
                <div className="perms-eyebrow">
                    <ShieldCheck size={14} /> Access Control
                </div>
                <h1>Permissions</h1>
                <p>Control what each role can do, and fine-tune per-user access when needed.</p>
            </div>

            <div className="perms-tabs">
                <button
                    className={`perms-tab ${tab === "user" ? "active" : ""}`}
                    onClick={() => setTab("user")}
                >
                    <UserIcon size={16} /> Per User
                </button>
                <button
                    className={`perms-tab ${tab === "role" ? "active" : ""}`}
                    onClick={() => setTab("role")}
                >
                    <ShieldCheck size={16} /> Role Defaults
                </button>
            </div>

            {tab === "user" ? (
                <div className="perms-layout">
                    {/* Left: user list */}
                    <div className="perms-sidebar">
                        <div className="perms-sidebar-header">
                            <h3>Select a Team Member</h3>
                            <p>Choose a user to view and customize their permissions.</p>
                        </div>
                        <div className="perms-search">
                            <div style={{ position: "relative" }}>
                                <Search size={14} style={{ position: "absolute", left: 10, top: 12, color: "#94a3b8" }} />
                                <input
                                    placeholder="Search staff..."
                                    value={search}
                                    onChange={(e) => setSearch(e.target.value)}
                                    style={{ paddingLeft: 30 }}
                                />
                            </div>
                        </div>
                        <div className="perms-list">
                            {filteredUsers.map((u) => (
                                <div
                                    key={u.id}
                                    className={`perms-list-item ${selectedUser?.id === u.id ? "active" : ""}`}
                                    onClick={() => setSelectedUser(u)}
                                >
                                    <div className="perms-avatar">{u.full_name.charAt(0)}</div>
                                    <div className="perms-user-info">
                                        <div className="perms-user-name">{u.full_name}</div>
                                        <div className="perms-user-meta">@{u.email} · {u.role}</div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>

                    {/* Right: user perms */}
                    <div className="perms-content">
                        {!selectedUser ? (
                            <div className="perms-loading">Select a team member to view their permissions.</div>
                        ) : (
                            <>
                                <div className="perms-content-header">
                                    <div>
                                        <h2>
                                            {selectedUser.full_name}
                                            {overrideCount > 0 && (
                                                <span className="perms-override-badge">
                                                    {overrideCount} override{overrideCount !== 1 ? "s" : ""}
                                                </span>
                                            )}
                                        </h2>
                                        <div className="meta">
                                            Effective permissions combine role defaults + role overrides + individual overrides.
                                        </div>
                                    </div>
                                    {overrideCount > 0 && (
                                        <button className="perms-reset-btn" onClick={resetUserOverrides}>
                                            Reset to Role
                                        </button>
                                    )}
                                </div>

                                <div className="perms-groups">
                                    {GROUP_ORDER.filter(g => grouped[g]).map((groupName) => (
                                        <div key={groupName} className="perms-group">
                                            <div className="perms-group-title">{groupName}</div>
                                            {grouped[groupName].map((item) => (
                                                <div key={item.key} className="perms-item">
                                                    <div className="perms-item-info">
                                                        <div className="perms-item-name">{formatKey(item.key)}</div>
                                                        <div className={`perms-item-default ${item.isOverride ? "overridden" : ""}`}>
                                                            {item.isOverride
                                                                ? `Individual override (role default: ${item.default ? "granted" : "not granted"})`
                                                                : `Role default: ${item.default ? "granted" : "not granted"}`}
                                                        </div>
                                                    </div>
                                                    <label className="perms-toggle">
                                                        <input
                                                            type="checkbox"
                                                            checked={item.effective}
                                                            disabled={saving === item.key}
                                                            onChange={() => toggleUserPermission(item.key)}
                                                        />
                                                        <span className="perms-toggle-slider" />
                                                    </label>
                                                </div>
                                            ))}
                                        </div>
                                    ))}
                                </div>
                            </>
                        )}
                    </div>
                </div>
            ) : (
                <div className="perms-layout" style={{ gridTemplateColumns: "1fr" }}>
                    <div className="perms-content">
                        <div className="perms-role-chips">
                            {catalog.roles.filter(r => r !== "SUPER_ADMIN").map((role) => (
                                <button
                                    key={role}
                                    className={`perms-role-chip ${selectedRole === role ? "active" : ""}`}
                                    onClick={() => setSelectedRole(role)}
                                >
                                    {role}
                                </button>
                            ))}
                        </div>

                        <div className="perms-content-header" style={{ paddingTop: "1rem" }}>
                            <div>
                                <h2>
                                    {selectedRole}
                                    {overrideCount > 0 && (
                                        <span className="perms-override-badge">
                                            {overrideCount} override{overrideCount !== 1 ? "s" : ""}
                                        </span>
                                    )}
                                </h2>
                                <div className="meta">
                                    {items.filter(i => i.effective).length} permissions granted · {overrideCount} role-level overrides.
                                </div>
                            </div>
                            {overrideCount > 0 && (
                                <button className="perms-reset-btn" onClick={resetRoleOverrides}>
                                    Reset to Default
                                </button>
                            )}
                        </div>

                        <div className="perms-groups">
                            {GROUP_ORDER.filter(g => grouped[g]).map((groupName) => (
                                <div key={groupName} className="perms-group">
                                    <div className="perms-group-title">{groupName}</div>
                                    {grouped[groupName].map((item) => (
                                        <div key={item.key} className="perms-item">
                                            <div className="perms-item-info">
                                                <div className="perms-item-name">{formatKey(item.key)}</div>
                                                <div className={`perms-item-default ${item.isOverride ? "overridden" : ""}`}>
                                                    {item.isOverride
                                                        ? `Role override (system default: ${item.default ? "granted" : "not granted"})`
                                                        : `System default: ${item.default ? "granted" : "not granted"}`}
                                                </div>
                                            </div>
                                            <label className="perms-toggle">
                                                <input
                                                    type="checkbox"
                                                    checked={item.effective}
                                                    disabled={saving === item.key}
                                                    onChange={() => toggleRolePermission(item.key)}
                                                />
                                                <span className="perms-toggle-slider" />
                                            </label>
                                        </div>
                                    ))}
                                </div>
                            ))}
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}

function formatKey(key: string): string {
    return key
        .split("_")
        .map(w => w.charAt(0).toUpperCase() + w.slice(1))
        .join(" ");
}