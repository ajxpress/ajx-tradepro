
import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import ChangePasswordModal from "@/pages/auth/ChangePasswordModal";
import ImpersonationBanner from "@/pages/auth/ImpersonationBanner";
import type { LucideIcon } from "lucide-react";
import {
  AlertCircle,
  ArrowLeftRight,
  BarChart3,
  Building2,
  Calculator,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  CreditCard,
  Folder,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  Package,
  Receipt,
  RefreshCw,
  Settings,
  ShieldCheck,
  ShoppingCart,
  Store,
  Truck,
  User as UserIcon,
  Users,
  Wallet,
  Wrench,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  Link,
  Outlet,
  useLocation,
} from "react-router-dom";
import "./Layout.css";
import OwnerNotifications from "./OwnerNotifications";
import SubscriptionBanner from "./SubscriptionBanner";

type NavigationItem = {
  name: string;
  href: string;
  icon: LucideIcon;
  permission?: string;
};

type GlobalLock = {
  message: string;
  state: string;
};

type Branch = {
  id: string;
  name: string;
  code?: string;
  is_active: boolean;
};

const LOCKED_STATES = ["LOCKED", "CANCELLED", "TRIAL_EXPIRED"];

export default function Layout() {
  const { user, permissions, logout, switchBranch } = useAuthStore();
  const location = useLocation();

  const [globalLock, setGlobalLock] = useState<GlobalLock | null>(null);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branchPanelOpen, setBranchPanelOpen] = useState(false);
  const [switching, setSwitching] = useState<string | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [loadingBranches, setLoadingBranches] = useState(false);

  // Topbar scroll behavior
  const [topbarHidden, setTopbarHidden] = useState(false);
  const pageContentRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const scrollContainer = pageContentRef.current;
    if (!scrollContainer) return;

    let previousScrollTop = scrollContainer.scrollTop;

    setTopbarHidden(false);

    const handleScroll = () => {
      const currentScrollTop = scrollContainer.scrollTop;
      const difference = currentScrollTop - previousScrollTop;

      if (currentScrollTop <= 12) {
        setTopbarHidden(false);
      } else if (difference > 4) {
        setTopbarHidden(true);
      } else if (difference < -4) {
        setTopbarHidden(false);
      }

      previousScrollTop = currentScrollTop;
    };

    scrollContainer.addEventListener("scroll", handleScroll, {
      passive: true,
    });

    return () => {
      scrollContainer.removeEventListener("scroll", handleScroll);
    };
  }, [location.pathname]);

  const isOwner = Boolean(user?.role?.toUpperCase().includes("OWNER"));

  // Subscription access status
  useEffect(() => {
    if (!user || user.is_platform_admin) {
      setGlobalLock(null);
      return;
    }

    let cancelled = false;

    api
      .get("/subscriptions/status")
      .then((response) => {
        if (cancelled) return;

        const state = response.data?.state;

        if (state && LOCKED_STATES.includes(state)) {
          setGlobalLock({
            state,
            message:
              state === "TRIAL_EXPIRED"
                ? "Read-only mode — your trial has expired. Renew to restore full access."
                : state === "CANCELLED"
                  ? "Read-only mode — subscription cancelled. Contact support."
                  : "Read-only mode — subscription locked. Renew to restore full access.",
          });
        } else {
          setGlobalLock(null);
        }
      })
      .catch(() => {
        // Preserve the current screen if the status request fails.
      });

    return () => {
      cancelled = true;
    };
  }, [user]);

  // Listen for subscription lock events
  useEffect(() => {
    const handler = (event: Event) => {
      const customEvent = event as CustomEvent;

      setGlobalLock({
        state: customEvent.detail?.code || "LOCKED",
        message:
          customEvent.detail?.message ||
          "Read-only mode — subscription locked.",
      });
    };

    window.addEventListener("ajx:subscription-locked", handler);

    return () => {
      window.removeEventListener("ajx:subscription-locked", handler);
    };
  }, []);

  // Load branches when the branch switcher is opened
  useEffect(() => {
    if (!branchPanelOpen || !isOwner) return;

    let cancelled = false;

    const loadBranches = async () => {
      setLoadingBranches(true);

      try {
        const response = await api.get("/branches");

        if (!cancelled) {
          setBranches(
            Array.isArray(response.data) ? response.data : []
          );
        }
      } catch {
        if (!cancelled) {
          setBranches([]);
        }
      } finally {
        if (!cancelled) {
          setLoadingBranches(false);
        }
      }
    };

    loadBranches();

    return () => {
      cancelled = true;
    };
  }, [branchPanelOpen, isOwner]);

  const currentBranchName =
    branches.find((branch) => branch.id === user?.branch_id)?.name ||
    (user as any)?.branch_name ||
    "My Branch";

  const handleSwitchBranch = async (branchId: string) => {
    if (branchId === user?.branch_id || switching) return;

    setSwitching(branchId);

    try {
      await switchBranch(branchId);
      setBranchPanelOpen(false);
    } finally {
      setSwitching(null);
    }
  };

  const navigation: {
    section: string;
    items: NavigationItem[];
  }[] = [
      {
        section: "OVERVIEW",
        items: [
          {
            name: "Dashboard",
            href: "/dashboard",
            icon: LayoutDashboard,
            permission: "view_dashboard",
          },
        ],
      },
      {
        section: "SALES & OPERATIONS",
        items: [
          {
            name: "POS",
            href: "/pos",
            icon: ShoppingCart,
            permission: "create_order",
          },
          {
            name: "Orders",
            href: "/orders",
            icon: ClipboardList,
          },
          {
            name: "Products",
            href: "/products",
            icon: Package,
            permission: "view_inventory",
          },
          {
            name: "Categories",
            href: "/categories",
            icon: Folder,
            permission: "view_inventory",
          },
          {
            name: "Wastage",
            href: "/wastage",
            icon: AlertCircle,
            permission: "view_wastage",
          },
          {
            name: "Purchases",
            href: "/purchases",
            icon: Truck,
            permission: "manage_purchases",
          },
          {
            name: "Suppliers",
            href: "/suppliers",
            icon: Truck,
            permission: "manage_suppliers",
          },
          {
            name: "Expenses",
            href: "/expenses",
            icon: Receipt,
            permission: "manage_expenses",
          },
          {
            name: "Repairs",
            href: "/repairs",
            icon: Wrench,
            permission: "view_repairs",
          },
        ],
      },
      {
        section: "PEOPLE & FINANCE",
        items: [
          {
            name: "Customers",
            href: "/customers",
            icon: Users,
            permission: "manage_customers",
          },
          {
            name: "Staff",
            href: "/staff",
            icon: Users,
            permission: "manage_staff",
          },
          {
            name: "My Payslips",
            href: "/my-payslips",
            icon: Wallet,
          },
          {
            name: "Daily Sessions",
            href: "/daily-sessions",
            icon: Calculator,
            permission: "view_dashboard",
          },
          {
            name: "Billing",
            href: "/billing",
            icon: CreditCard,
            permission: "view_dashboard",
          },
          {
            name: "Reports",
            href: "/reports",
            icon: BarChart3,
            permission: "view_reports",
          },
        ],
      },
      {
        section: "BUSINESS SETTINGS",
        items: [
          {
            name: "Settings",
            href: "/settings",
            icon: Settings,
            permission: "manage_settings",
          },
          {
            name: "Permissions",
            href: "/settings/permissions",
            icon: ShieldCheck,
            permission: "manage_settings",
          },
          {
            name: "Audit Log",
            href: "/audit",
            icon: ShieldCheck,
            permission: "view_audit_logs",
          },
          {
            name: "Branches",
            href: "/branches",
            icon: Building2,
            permission: "manage_branches",
          },
          {
            name: "Transfers",
            href: "/transfers",
            icon: ArrowLeftRight,
            permission: "manage_transfers",
          },
        ],
      },
    ];

  const visibleNavigation = navigation
    .map((group) => ({
      ...group,
      items: group.items.filter(
        (item) =>
          !item.permission || permissions.includes(item.permission)
      ),
    }))
    .filter((group) => group.items.length > 0);

  const activePage =
    navigation
      .flatMap((group) => group.items)
      .filter((item) => location.pathname.startsWith(item.href))
      .sort((a, b) => b.href.length - a.href.length)[0]?.name ||
    "Dashboard";

  const closeMobileNav = () => setMobileNavOpen(false);

  return (
    <>
      <ChangePasswordModal
        isOpen={!!user?.requires_password_change}
        onSuccess={() => window.location.reload()}
      />

      <div className="ajx-app-shell">
        <ImpersonationBanner />

        {globalLock && (
          <div className="ajx-lock-banner">
            <div className="ajx-lock-message">
              <Lock size={17} />
              <span>{globalLock.message}</span>
            </div>

            {globalLock.state !== "CANCELLED" && (
              <button
                onClick={() => (window.location.href = "/billing")}
                className="ajx-lock-action"
              >
                Renew Subscription
              </button>
            )}
          </div>
        )}

        <SubscriptionBanner />

        <div className="ajx-workspace">
          {mobileNavOpen && (
            <button
              type="button"
              aria-label="Close navigation"
              className="ajx-mobile-overlay"
              onClick={closeMobileNav}
            />
          )}

          <aside
            className={`ajx-sidebar ${mobileNavOpen ? "ajx-sidebar-open" : ""
              }`}
          >
            <div className="ajx-sidebar-brand">
              <img
                src="/logo.png"
                alt="AJX TradePro"
                className="ajx-brand-logo"
              />

              <div className="ajx-brand-copy">
                <h1>
                  AJX <span>TRADEPRO</span>
                </h1>
                <p>BUSINESS MANAGEMENT</p>
              </div>

              <button
                type="button"
                className="ajx-mobile-close"
                onClick={closeMobileNav}
                aria-label="Close menu"
              >
                <X size={20} />
              </button>
            </div>

            {isOwner && (
              <button
                type="button"
                onClick={() => setBranchPanelOpen(true)}
                className="ajx-workspace-switcher"
              >
                <div className="ajx-workspace-icon">
                  <Store size={19} />
                </div>

                <div className="ajx-workspace-details">
                  <span className="ajx-workspace-label">
                    ACTIVE WORKSPACE
                  </span>
                  <strong>{currentBranchName}</strong>
                </div>

                <ChevronDown
                  size={17}
                  className="ajx-workspace-chevron"
                />
              </button>
            )}

            <nav className="ajx-sidebar-navigation">
              {visibleNavigation.map((group) => (
                <div className="ajx-nav-group" key={group.section}>
                  <p className="ajx-nav-heading">{group.section}</p>

                  {group.items.map((item) => {
                    const isActive =
                      location.pathname === item.href ||
                      (item.href !== "/dashboard" &&
                        location.pathname.startsWith(`${item.href}/`));

                    const Icon = item.icon;

                    return (
                      <Link
                        key={item.name}
                        to={item.href}
                        onClick={closeMobileNav}
                        className={`ajx-nav-link ${isActive ? "ajx-nav-link-active" : ""
                          }`}
                      >
                        <Icon size={19} />
                        <span>{item.name}</span>
                        {isActive && (
                          <span className="ajx-nav-active-indicator" />
                        )}
                      </Link>
                    );
                  })}
                </div>
              ))}
            </nav>

            <div className="ajx-sidebar-footer">
              <div className="ajx-sidebar-footer-brand">
                <span className="ajx-footer-dot" />
                <span>Powered by AJX XPRESS</span>
              </div>

              <button
                type="button"
                onClick={logout}
                className="ajx-signout-button"
              >
                <LogOut size={18} />
                <span>Sign out</span>
              </button>
            </div>
          </aside>

          <div className="ajx-main-area">
            <header
              className={`ajx-topbar ${topbarHidden ? "ajx-topbar-hidden" : ""
                }`}
              aria-hidden={topbarHidden}
            >
              <div className="ajx-topbar-left">
                <button
                  type="button"
                  className="ajx-mobile-menu-button"
                  onClick={() => setMobileNavOpen(true)}
                  aria-label="Open navigation"
                >
                  <Menu size={22} />
                </button>

                <div className="ajx-page-heading">
                  <span className="ajx-page-heading-label">
                    WORKSPACE
                  </span>
                  <h2>{activePage}</h2>
                </div>
              </div>

              <div className="ajx-topbar-right">
                <OwnerNotifications />

                <div className="ajx-user-profile">
                  <div className="ajx-user-avatar">
                    <UserIcon size={19} />
                  </div>

                  <div className="ajx-user-details">
                    <strong>{user?.full_name || "Account User"}</strong>
                    <span>{user?.role?.replace(/_/g, " ")}</span>
                  </div>
                </div>
              </div>
            </header>

            <main
              ref={pageContentRef}
              className="ajx-page-content"
            >
              <Outlet
                context={{
                  currentBranchName,
                  branches,
                  isOwner,
                }}
              />
            </main>
          </div>
        </div>
      </div>

      {/* Branch switcher drawer */}
      {branchPanelOpen && (
        <div className="ajx-branch-drawer-layer">
          <button
            type="button"
            className="ajx-drawer-backdrop"
            aria-label="Close branch selector"
            onClick={() => setBranchPanelOpen(false)}
          />

          <section
            className="ajx-branch-drawer"
            role="dialog"
            aria-modal="true"
            aria-labelledby="ajx-branch-drawer-title"
          >
            <div className="ajx-drawer-header">
              <div>
                <span className="ajx-drawer-eyebrow">
                  BUSINESS WORKSPACES
                </span>
                <h2 id="ajx-branch-drawer-title">Switch Branch</h2>
                <p>Choose which branch you want to manage.</p>
              </div>

              <button
                type="button"
                className="ajx-drawer-close"
                onClick={() => setBranchPanelOpen(false)}
                aria-label="Close"
              >
                <X size={19} />
              </button>
            </div>

            <div className="ajx-drawer-current">
              <div className="ajx-current-branch-icon">
                <Building2 size={21} />
              </div>

              <div>
                <span>CURRENTLY ACTIVE</span>
                <strong>{currentBranchName}</strong>
              </div>

              <span className="ajx-current-status">Active</span>
            </div>

            <div className="ajx-branch-list-heading">
              <span>AVAILABLE BRANCHES</span>
              <span>{branches.length} branches</span>
            </div>

            <div className="ajx-branch-list">
              {loadingBranches ? (
                <div className="ajx-branch-loading">
                  <RefreshCw size={19} className="ajx-spin" />
                  <span>Loading your branches...</span>
                </div>
              ) : branches.length === 0 ? (
                <div className="ajx-branch-empty">
                  <Building2 size={28} />
                  <strong>No branches found</strong>
                  <span>Your available branches will appear here.</span>
                </div>
              ) : (
                branches.map((branch) => {
                  const isActive = branch.id === user?.branch_id;
                  const isSwitching = switching === branch.id;

                  return (
                    <button
                      type="button"
                      key={branch.id}
                      onClick={() => handleSwitchBranch(branch.id)}
                      disabled={
                        isActive ||
                        switching !== null ||
                        !branch.is_active
                      }
                      className={`ajx-branch-option ${isActive ? "ajx-branch-option-active" : ""
                        } ${!branch.is_active
                          ? "ajx-branch-option-disabled"
                          : ""
                        }`}
                    >
                      <div className="ajx-branch-avatar">
                        {branch.name?.charAt(0)?.toUpperCase() || "B"}
                      </div>

                      <div className="ajx-branch-info">
                        <strong>{branch.name}</strong>
                        <span>
                          {branch.code
                            ? `Branch code: ${branch.code}`
                            : "Business branch"}
                        </span>
                      </div>

                      {isSwitching ? (
                        <span className="ajx-branch-switching">
                          <RefreshCw size={14} className="ajx-spin" />
                          Switching
                        </span>
                      ) : isActive ? (
                        <span className="ajx-branch-active-tag">
                          Active
                        </span>
                      ) : !branch.is_active ? (
                        <span className="ajx-branch-inactive-tag">
                          Inactive
                        </span>
                      ) : (
                        <ChevronRight
                          size={18}
                          className="ajx-branch-arrow"
                        />
                      )}
                    </button>
                  );
                })
              )}
            </div>

            <div className="ajx-drawer-footer">
              <span>AJX TRADEPRO</span>
              <button
                type="button"
                onClick={() => setBranchPanelOpen(false)}
              >
                Close
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
