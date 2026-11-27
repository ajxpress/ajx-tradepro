import { useAuthStore } from "@/lib/auth";
import OrdersPage from "@/pages/orders/OrdersPage";
import { useEffect } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Login from "./pages/auth/Login";
import BillingPage from "./pages/billing/BillingPage";
import BranchesPage from "./pages/branches/BranchesPage";
import CategoriesPage from "./pages/categories/CategoriesPage";
import CustomersPage from "./pages/customers/CustomersPage";
import Dashboard from "./pages/dashboard/Dashboard";
import ExpensesPage from "./pages/expenses/ExpensesPage";
import ActiveImpersonationPage from "./pages/platform/ActiveImpersonationPage"; // <--- NEW IMPORT
import OrganizationsPage from "./pages/platform/OrganizationsPage";
import PlansPage from "./pages/platform/PlansPage";
import PlatformAuditPage from "./pages/platform/PlatformAuditPage";
import PlatformDashboard from "./pages/platform/PlatformDashboard";
import PlatformHealthPage from "./pages/platform/PlatformHealthPage";
import PlatformLayout from "./pages/platform/PlatformLayout";
import PlatformSettingsPage from "./pages/platform/PlatformSettingsPage";
import PlatformUsersPage from "./pages/platform/PlatformUsersPage";
import SubscriptionsPage from "./pages/platform/SubscriptionsPage";
import POSPage from "./pages/pos/POSPage";
import ProductList from "./pages/products/ProductList";
import PurchasesPage from "./pages/purchases/PurchasesPage";
import RepairsPage from "./pages/repairs/RepairsPage";
import DailyReportPage from "./pages/reports/DailyReportPage";
import ReportsPage from "./pages/reports/ReportsPage";
import OrgAuditPage from "./pages/settings/OrgAuditPage";
import PermissionsPage from "./pages/settings/PermissionsPage";
import SettingsPage from "./pages/settings/SettingsPage";
import MyPayslipsPage from "./pages/staff/MyPayslipsPage";
import StaffPage from "./pages/staff/StaffPage";
import SuppliersPage from "./pages/suppliers/SuppliersPage";
import TransfersPage from "./pages/transfers/TransfersPage";
import WastagePage from "./pages/wastage/WastagePage";



function ProtectedRoute() {
  const { isAuthenticated, user, fetchMe } = useAuthStore();

  useEffect(() => {
    if (isAuthenticated && !user) {
      fetchMe();
    }
  }, [isAuthenticated, user, fetchMe]);

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  return <Outlet />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />

        <Route element={<ProtectedRoute />}>
          {/* ============================================ */}
          {/* Platform Admin Console — own shell           */}
          {/* ============================================ */}
          <Route element={<PlatformLayout />}>
            <Route path="/platform/dashboard" element={<PlatformDashboard />} />
            <Route path="/platform/organizations" element={<OrganizationsPage />} />
            <Route path="/platform/subscriptions" element={<SubscriptionsPage />} />
            <Route path="/platform/plans" element={<PlansPage />} />
            <Route path="/platform/settings" element={<PlatformSettingsPage />} />
            <Route path="/platform/users" element={<PlatformUsersPage />} />
            <Route path="/platform/audit-log" element={<PlatformAuditPage />} />
            <Route path="/platform/system-health" element={<PlatformHealthPage />} />
            <Route path="/platform/impersonation" element={<ActiveImpersonationPage />} /> {/* <--- NEW ROUTE */}
          </Route>

          {/* ============================================ */}
          {/* Tenant Shell — the normal business app       */}
          {/* ============================================ */}
          <Route element={<Layout />}>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/pos" element={<POSPage />} />
            <Route path="/products" element={<ProductList />} />
            <Route path="/categories" element={<CategoriesPage />} />
            <Route path="/wastage" element={<WastagePage />} />
            <Route path="/purchases" element={<PurchasesPage />} />
            <Route path="/expenses" element={<ExpensesPage />} />
            <Route path="/repairs" element={<RepairsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/staff" element={<StaffPage />} />
            <Route path="/my-payslips" element={<MyPayslipsPage />} />
            <Route path="/customers" element={<CustomersPage />} />
            <Route path="/suppliers" element={<SuppliersPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/daily-sessions" element={<DailyReportPage />} />
            <Route path="/settings/permissions" element={<PermissionsPage />} />
            <Route path="/billing" element={<BillingPage />} />
            <Route path="/audit" element={<OrgAuditPage />} />
            <Route path="/branches" element={<BranchesPage />} />
            <Route path="/transfers" element={<TransfersPage />} />

            <Route path="/orders" element={<OrdersPage />} />

          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </BrowserRouter>
  );
}