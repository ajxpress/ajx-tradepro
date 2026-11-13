import { useAuthStore } from "@/lib/auth";
import {
  AlertCircle,
  BarChart3,
  Calculator,
  Folder,
  LayoutDashboard,
  LogOut,
  Package,
  Receipt,
  Settings,
  ShoppingCart,
  Truck,
  User as UserIcon,
  Users,
  Wrench
} from "lucide-react";
import { Link, Outlet, useLocation } from "react-router-dom";

export default function Layout() {
  const { user, logout } = useAuthStore();
  const location = useLocation();

  const navigation = [
    { name: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
    { name: "POS", href: "/pos", icon: ShoppingCart },
    { name: "Products", href: "/products", icon: Package },
    { name: "Categories", href: "/categories", icon: Folder },
    { name: "Wastage", href: "/wastage", icon: AlertCircle },
    { name: "Purchases", href: "/purchases", icon: Truck },
    { name: "Suppliers", href: "/suppliers", icon: Truck }, // <-- ADDED
    { name: "Expenses", href: "/expenses", icon: Receipt },
    { name: "Repairs", href: "/repairs", icon: Wrench },
    { name: "Reports", href: "/reports", icon: BarChart3 },
    { name: "Staff", href: "/staff", icon: Users },
    { name: "Daily Sessions", href: "/daily-sessions", icon: Calculator },
    { name: "Customers", href: "/customers", icon: Users },
    { name: "Settings", href: "/settings", icon: Settings },
  ];

  return (
    <div className="flex h-screen bg-slate-50">
      {/* Sidebar */}
      <aside className="w-64 bg-slate-900 text-slate-300 flex flex-col">
        <div className="h-16 flex items-center px-6 border-b border-slate-800">
          <h1 className="text-xl font-bold text-white tracking-tight">
            AJX <span className="text-blue-500">TRADEPRO</span>
          </h1>
        </div>

        <nav className="flex-1 overflow-y-auto py-4 px-3 space-y-1">
          {navigation.map((item) => {
            const isActive = location.pathname.startsWith(item.href);
            return (
              <Link
                key={item.name}
                to={item.href}
                className={`flex items-center px-3 py-2.5 rounded-md text-sm font-medium transition-colors ${isActive
                  ? "bg-blue-600 text-white"
                  : "hover:bg-slate-800 hover:text-white"
                  }`}
              >
                <item.icon className={`mr-3 h-5 w-5 ${isActive ? "text-white" : "text-slate-400"}`} />
                {item.name}
              </Link>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800">
          <button
            onClick={logout}
            className="flex w-full items-center px-3 py-2.5 rounded-md text-sm font-medium text-slate-400 hover:bg-slate-800 hover:text-white transition-colors"
          >
            <LogOut className="mr-3 h-5 w-5" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top Bar */}
        <header className="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-8 shadow-sm">
          <div className="text-sm font-medium text-slate-500">
            {navigation.find(n => location.pathname.startsWith(n.href))?.name || "Dashboard"}
          </div>

          <div className="flex items-center space-x-3">
            <div className="text-right hidden sm:block">
              <p className="text-sm font-medium text-slate-900">{user?.full_name}</p>
              <p className="text-xs text-slate-500 capitalize">{user?.role.toLowerCase()}</p>
            </div>
            <div className="h-9 w-9 rounded-full bg-blue-100 flex items-center justify-center text-blue-600">
              <UserIcon className="h-5 w-5" />
            </div>
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 overflow-y-auto p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}