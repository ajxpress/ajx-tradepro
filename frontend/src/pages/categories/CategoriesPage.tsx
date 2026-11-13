import { api } from "@/lib/api";
import { CornerDownRight, Edit2, Folder, Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

type Category = {
  id: string;
  name: string;
  parent_id: string | null;
  is_active: boolean;
  sort_order: number;
};

export default function CategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editing, setEditing] = useState<Category | null>(null);

  // Form state
  const [name, setName] = useState("");
  const [parentId, setParentId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const fetchCategories = async () => {
    try {
      setIsLoading(true);
      const res = await api.get("/categories");
      setCategories(res.data);
    } catch (err) {
      console.error("Failed to fetch categories", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchCategories();
  }, []);

  const openNew = () => {
    setName("");
    setParentId("");
    setEditing(null);
    setError(null);
    setIsFormOpen(true);
  };

  const openEdit = (cat: Category) => {
    setName(cat.name);
    setParentId(cat.parent_id || "");
    setEditing(cat);
    setError(null);
    setIsFormOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Category name cannot be empty.");
      return;
    }

    setError(null);
    setIsSubmitting(true);

    try {
      const payload = {
        name: name.trim(),
        parent_id: parentId || null,
        is_active: true,
      };

      if (editing) {
        await api.patch(`/categories/${editing.id}`, payload);
      } else {
        await api.post("/categories", payload);
      }

      await fetchCategories();
      setIsFormOpen(false);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to save category");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this category? Products in it will become uncategorized.")) return;
    try {
      await api.delete(`/categories/${id}`);
      await fetchCategories();
    } catch (err: any) {
      alert(err.response?.data?.detail || "Failed to delete");
    }
  };

  // Build a tree
  const rootCategories = categories.filter((c) => !c.parent_id);
  const childrenOf = (parentId: string) => categories.filter((c) => c.parent_id === parentId);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Categories</h1>
          <p className="text-sm text-slate-500">Group your products into a logical tree.</p>
        </div>
        <button
          onClick={openNew}
          className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700"
        >
          <Plus className="h-4 w-4 mr-2" />
          New Category
        </button>
      </div>

      {/* Category Tree */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        {isLoading ? (
          <div className="p-12 text-center text-slate-500">Loading...</div>
        ) : categories.length === 0 ? (
          <div className="p-12 text-center">
            <Folder className="h-12 w-12 mx-auto text-slate-300 mb-3" />
            <p className="text-slate-500">No categories yet. Create your first one!</p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {rootCategories.map((cat) => {
              const children = childrenOf(cat.id);
              return (
                <li key={cat.id}>
                  {/* Parent Row */}
                  <div className="flex items-center justify-between px-6 py-4 hover:bg-slate-50 bg-white">
                    <div className="flex items-center">
                      <Folder className="h-5 w-5 mr-3 text-blue-500" />
                      <span className="font-semibold text-slate-900">{cat.name}</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <button onClick={() => openEdit(cat)} className="p-1.5 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded">
                        <Edit2 className="h-4 w-4" />
                      </button>
                      <button onClick={() => handleDelete(cat.id)} className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>

                  {/* Children Rows */}
                  {children.length > 0 && (
                    <ul className="bg-slate-50/50">
                      {children.map((child) => (
                        <li key={child.id} className="flex items-center justify-between px-6 py-3 hover:bg-slate-100 border-t border-slate-100">
                          <div className="flex items-center pl-8">
                            <CornerDownRight className="h-4 w-4 mr-2 text-slate-400" />
                            <span className="text-sm font-medium text-slate-700">{child.name}</span>
                          </div>
                          <div className="flex items-center space-x-2">
                            <button onClick={() => openEdit(child)} className="p-1.5 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded">
                              <Edit2 className="h-4 w-4" />
                            </button>
                            <button onClick={() => handleDelete(child.id)} className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded">
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Modal */}
      {isFormOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
            <div className="px-6 py-4 border-b border-slate-200">
              <h2 className="text-lg font-bold text-slate-900">
                {editing ? "Edit Category" : "New Category"}
              </h2>
            </div>
            <form onSubmit={handleSubmit} className="p-6 space-y-4">
              {error && (
                <div className="bg-red-50 text-red-600 p-3 rounded-md text-sm border border-red-100">
                  {error}
                </div>
              )}
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Name</label>
                <input
                  required
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                  placeholder="e.g. Cables, Bulbs"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Parent Category</label>
                <select
                  value={parentId}
                  onChange={(e) => setParentId(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  <option value="">None (Top-level category)</option>
                  {rootCategories
                    .filter((c) => c.id !== editing?.id)
                    .map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                </select>
              </div>
              <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
                <button type="button" onClick={() => setIsFormOpen(false)} className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50">
                  Cancel
                </button>
                <button type="submit" disabled={isSubmitting} className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50">
                  {isSubmitting ? "Saving..." : editing ? "Save Changes" : "Create Category"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}