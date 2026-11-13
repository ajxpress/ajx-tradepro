import { useAuthStore } from "@/lib/auth";
import { useEffect } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Login from "./pages/auth/Login";
import CategoriesPage from "./pages/categories/CategoriesPage";
import CustomersPage from "./pages/customers/CustomersPage";
import Dashboard from "./pages/dashboard/Dashboard";
import ExpensesPage from "./pages/expenses/ExpensesPage";
import POSPage from "./pages/pos/POSPage";
import ProductList from "./pages/products/ProductList";
import PurchasesPage from "./pages/purchases/PurchasesPage";
import RepairsPage from "./pages/repairs/RepairsPage";
import DailyReportPage from "./pages/reports/DailyReportPage"; // <-- ADD THIS
import ReportsPage from "./pages/reports/ReportsPage";
import SettingsPage from "./pages/settings/SettingsPage";
import StaffPage from "./pages/staff/StaffPage";
import SuppliersPage from "./pages/suppliers/SuppliersPage";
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
            <Route path="/customers" element={<CustomersPage />} />
            <Route path="/suppliers" element={<SuppliersPage />} />
            <Route path="/settings" element={<SettingsPage />} />


            {/* 👇 ADD THIS LINE 👇 */}
            <Route path="/daily-sessions" element={<DailyReportPage />} />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </BrowserRouter>
  );
}