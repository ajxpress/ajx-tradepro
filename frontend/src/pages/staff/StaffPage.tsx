import { api } from "@/lib/api";
import { format } from "date-fns";
import { Calendar, DollarSign, Key, Plus, Settings2, ShieldAlert, User as UserIcon, Users } from "lucide-react";
import { useEffect, useState } from "react";
import PayrollDetailsDrawer from "./PayrollDetailsDrawer";
import SalaryRateModal from "./SalaryRateModal";
import StaffFormModal from "./StaffFormModal";

type Staff = { id: string; email: string; full_name: string; role: string; branch_id: string | null; is_active: boolean; };
type PayrollRun = { id: string; period_start: string; period_end: string; status: string; total_net_pay: string; };
type EmployeeProfile = { id: string; user_id: string; employee_number: string; job_title: string; base_salary: string; };

const ROLE_LABELS: Record<string, string> = { OWNER: "Owner", MANAGER: "Manager", CASHIER: "Cashier", SALES_REP: "Sales Rep", WAREHOUSE: "Warehouse", ACCOUNTANT: "Accountant" };
const ROLE_COLORS: Record<string, string> = { OWNER: "bg-purple-100 text-purple-700", MANAGER: "bg-blue-100 text-blue-700", CASHIER: "bg-green-100 text-green-700", SALES_REP: "bg-orange-100 text-orange-700", WAREHOUSE: "bg-yellow-100 text-yellow-700", ACCOUNTANT: "bg-slate-100 text-slate-700" };

export default function StaffPage() {
    const [activeTab, setActiveTab] = useState<"team" | "payroll">("team");
    const [staff, setStaff] = useState<Staff[]>([]);
    const [employees, setEmployees] = useState<EmployeeProfile[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [isModalOpen, setIsModalOpen] = useState(false);

    const [payrollRuns, setPayrollRuns] = useState<PayrollRun[]>([]);
    const [isPayrollLoading, setIsPayrollLoading] = useState(false);

    // Drawers/Modals
    const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
    const [salaryEmployee, setSalaryEmployee] = useState<EmployeeProfile | null>(null);

    const fetchStaff = async () => {
        try {
            setIsLoading(true);
            const [staffRes, empRes] = await Promise.all([
                api.get("/users"),
                api.get("/payroll/employees"),
            ]);
            setStaff(staffRes.data);
            setEmployees(empRes.data);
        } catch (err) { console.error(err); }
        finally { setIsLoading(false); }
    };

    const fetchPayroll = async () => {
        try {
            setIsPayrollLoading(true);
            const res = await api.get("/payroll/runs");
            setPayrollRuns(res.data);
        } catch (err) { console.error(err); }
        finally { setIsPayrollLoading(false); }
    };

    useEffect(() => {
        if (activeTab === "team") fetchStaff();
        if (activeTab === "payroll") fetchPayroll();
    }, [activeTab]);

    const handleDeactivate = async (user: Staff) => {
        if (!confirm(`Deactivate ${user.full_name}?`)) return;
        try { await api.delete(`/users/${user.id}`); await fetchStaff(); }
        catch (err: any) { alert(err.response?.data?.detail || "Failed"); }
    };
    const handleReactivate = async (user: Staff) => {
        try { await api.post(`/users/${user.id}/reactivate`); await fetchStaff(); }
        catch (err: any) { alert(err.response?.data?.detail || "Failed"); }
    };
    const handleResetPassword = async (user: Staff) => {
        if (!confirm(`Reset password for ${user.full_name}?`)) return;
        try {
            const res = await api.post(`/users/${user.id}/reset-password`);
            alert(`Temporary PIN for ${user.full_name}: ${res.data.temporary_pin}\n\nShare this PIN. They will be forced to change it on login.`);
            await fetchStaff();
        } catch (err: any) { alert(err.response?.data?.detail || "Failed"); }
    };
    const handleGeneratePayroll = async () => {
        const today = new Date();
        const start = new Date(today.getFullYear(), today.getMonth(), 1);
        const end = new Date(today.getFullYear(), today.getMonth() + 1, 0);
        if (!confirm(`Generate payroll for ${format(start, "MMM d")} - ${format(end, "MMM d, yyyy")}?`)) return;
        try {
            await api.post("/payroll/run", { period_start: format(start, "yyyy-MM-dd"), period_end: format(end, "yyyy-MM-dd") });
            fetchPayroll();
        } catch (err: any) { alert(err.response?.data?.detail || "Failed"); }
    };

    const getEmpProfile = (userId: string) => employees.find(e => e.user_id === userId);

    return (
        <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Staff & HR</h1>
                    <p className="text-sm text-slate-500">Manage team, salaries, and payroll.</p>
                </div>
                {activeTab === "team" ? (
                    <button onClick={() => setIsModalOpen(true)} className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700">
                        <Plus className="h-4 w-4 mr-2" /> Add Staff
                    </button>
                ) : (
                    <button onClick={handleGeneratePayroll} className="flex items-center justify-center px-4 py-2 bg-emerald-600 text-white rounded-md text-sm font-medium hover:bg-emerald-700">
                        <DollarSign className="h-4 w-4 mr-2" /> Run Payroll
                    </button>
                )}
            </div>

            <div className="flex border-b border-slate-200">
                <button onClick={() => setActiveTab("team")} className={`px-6 py-3 text-sm font-medium border-b-2 transition-colors ${activeTab === "team" ? "border-blue-600 text-blue-600" : "border-transparent text-slate-500 hover:text-slate-700"}`}>
                    <Users className="h-4 w-4 inline mr-2" /> Team
                </button>
                <button onClick={() => setActiveTab("payroll")} className={`px-6 py-3 text-sm font-medium border-b-2 transition-colors ${activeTab === "payroll" ? "border-blue-600 text-blue-600" : "border-transparent text-slate-500 hover:text-slate-700"}`}>
                    <Calendar className="h-4 w-4 inline mr-2" /> Payroll
                </button>
            </div>

            {/* TEAM TAB */}
            {activeTab === "team" && (
                <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                    <table className="w-full text-sm text-left">
                        <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
                            <tr>
                                <th className="px-6 py-4">Name</th>
                                <th className="px-6 py-4">Role</th>
                                <th className="px-6 py-4">Status</th>
                                <th className="px-6 py-4 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                            {isLoading ? (
                                <tr><td colSpan={4} className="px-6 py-12 text-center text-slate-500">Loading...</td></tr>
                            ) : staff.map((s) => {
                                const emp = getEmpProfile(s.id);
                                return (
                                    <tr key={s.id} className="hover:bg-slate-50">
                                        <td className="px-6 py-4">
                                            <div className="flex items-center">
                                                <div className="h-8 w-8 rounded-full bg-slate-100 flex items-center justify-center mr-3"><UserIcon className="h-4 w-4 text-slate-500" /></div>
                                                <div>
                                                    <div className="font-medium text-slate-900">{s.full_name}</div>
                                                    <div className="text-xs text-slate-500">{s.email} {emp && `· ${emp.job_title}`}</div>
                                                </div>
                                            </div>
                                        </td>
                                        <td className="px-6 py-4">
                                            <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${ROLE_COLORS[s.role] || "bg-slate-100 text-slate-700"}`}>{ROLE_LABELS[s.role] || s.role}</span>
                                        </td>
                                        <td className="px-6 py-4">
                                            {s.is_active ? <span className="inline-flex items-center px-2 py-1 rounded bg-green-100 text-green-700 text-xs font-medium">Active</span> : <span className="inline-flex items-center px-2 py-1 rounded bg-red-100 text-red-700 text-xs font-medium">Inactive</span>}
                                        </td>
                                        <td className="px-6 py-4 text-right space-x-3">
                                            {s.role === "OWNER" ? (
                                                <span className="text-xs text-slate-400 inline-flex items-center"><ShieldAlert className="h-3 w-3 mr-1" />Protected</span>
                                            ) : (
                                                <>
                                                    {emp && (
                                                        <button onClick={() => setSalaryEmployee(emp)} className="text-indigo-600 hover:text-indigo-800 text-sm font-medium inline-flex items-center">
                                                            <Settings2 className="h-3 w-3 mr-1" /> Salary
                                                        </button>
                                                    )}
                                                    {s.is_active ? (
                                                        <button onClick={() => handleDeactivate(s)} className="text-red-600 hover:text-red-800 text-sm font-medium">Deactivate</button>
                                                    ) : (
                                                        <button onClick={() => handleReactivate(s)} className="text-green-600 hover:text-green-800 text-sm font-medium">Reactivate</button>
                                                    )}
                                                    <button onClick={() => handleResetPassword(s)} className="text-blue-600 hover:text-blue-800 text-sm font-medium inline-flex items-center">
                                                        <Key className="h-3 w-3 mr-1" /> Reset
                                                    </button>
                                                </>
                                            )}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
            )}

            {/* PAYROLL TAB */}
            {activeTab === "payroll" && (
                <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                    <table className="w-full text-sm text-left">
                        <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
                            <tr>
                                <th className="px-6 py-4">Period</th>
                                <th className="px-6 py-4">Status</th>
                                <th className="px-6 py-4">Total Payout</th>
                                <th className="px-6 py-4 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                            {isPayrollLoading ? (
                                <tr><td colSpan={4} className="px-6 py-12 text-center text-slate-500">Loading...</td></tr>
                            ) : payrollRuns.length === 0 ? (
                                <tr><td colSpan={4} className="px-6 py-12 text-center text-slate-500"><DollarSign className="h-12 w-12 mx-auto text-slate-300 mb-3" />No payroll runs yet. Click "Run Payroll" to start.</td></tr>
                            ) : payrollRuns.map((run) => (
                                <tr key={run.id} className="hover:bg-slate-50 cursor-pointer" onClick={() => setSelectedRunId(run.id)}>
                                    <td className="px-6 py-4 font-medium text-slate-900">
                                        {format(new Date(run.period_start), "MMM d")} - {format(new Date(run.period_end), "MMM d, yyyy")}
                                    </td>
                                    <td className="px-6 py-4">
                                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${run.status === "PAID" ? "bg-green-100 text-green-700" :
                                                run.status === "APPROVED" ? "bg-emerald-100 text-emerald-700" :
                                                    run.status === "REVIEWED" ? "bg-blue-100 text-blue-700" :
                                                        run.status === "PARTIALLY_PAID" ? "bg-yellow-100 text-yellow-700" :
                                                            "bg-slate-100 text-slate-700"
                                            }`}>{run.status}</span>
                                    </td>
                                    <td className="px-6 py-4 font-semibold text-slate-900">KES {Number(run.total_net_pay).toLocaleString()}</td>
                                    <td className="px-6 py-4 text-right">
                                        <button className="text-blue-600 hover:text-blue-800 text-sm font-medium">View →</button>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}

            <StaffFormModal isOpen={isModalOpen} onClose={() => setIsModalOpen(false)} onSuccess={fetchStaff} />
            <PayrollDetailsDrawer isOpen={!!selectedRunId} runId={selectedRunId} onClose={() => setSelectedRunId(null)} onUpdate={fetchPayroll} />
            <SalaryRateModal isOpen={!!salaryEmployee} employee={salaryEmployee} onClose={() => setSalaryEmployee(null)} onSuccess={fetchStaff} />
        </div>
    );
}