import React, { useEffect, useState } from 'react';
import {
  adminCreateCompany,
  adminCreateUser,
  adminDeleteUser,
  adminFetchCompanies,
  adminFetchUsers
} from '../services/api';
import {
  Building2,
  Users,
  UserPlus,
  Trash2,
  Shield,
  AlertCircle,
  PlusCircle
} from 'lucide-react';

const PAGE_SIZE = 10;

export default function AdminPanelView({ currentUser }) {
  const [companies, setCompanies] = useState([]);
  const [users, setUsers] = useState([]);
  const [filterCompanyId, setFilterCompanyId] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Create Company form
  const [companyName, setCompanyName] = useState('');
  const [companyDomain, setCompanyDomain] = useState('');
  const [creatingCompany, setCreatingCompany] = useState(false);

  // Create User (Employee or HR) form
  const [targetCompanyId, setTargetCompanyId] = useState('');
  const [userName, setUserName] = useState('');
  const [userEmail, setUserEmail] = useState('');
  const [userDept, setUserDept] = useState('Human Resources');
  const [userRoleTitle, setUserRoleTitle] = useState('HR Manager');
  const [userAuthRole, setUserAuthRole] = useState('hr_reviewer');
  const [userPassword, setUserPassword] = useState('');
  const [creatingUser, setCreatingUser] = useState(false);

  const loadAll = async (selectedCompany = filterCompanyId) => {
    setLoading(true);
    setError(null);
    try {
      const [compRes, userRes] = await Promise.all([
        adminFetchCompanies(),
        adminFetchUsers(selectedCompany)
      ]);
      const comps = compRes.companies || [];
      setCompanies(comps);
      setUsers(userRes.users || []);
      if (!targetCompanyId && comps.length > 0) {
        setTargetCompanyId(comps[0].id);
      }
    } catch (err) {
      setError(err.message || 'Failed to load admin data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleCreateCompany = async (e) => {
    e.preventDefault();
    setCreatingCompany(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const created = await adminCreateCompany({
        name: companyName.trim(),
        allowed_domain: companyDomain.trim()
      });
      setCompanyName('');
      setCompanyDomain('');
      setTargetCompanyId(created.id);
      setSuccessMsg(`Created company "${created.name}" (@${created.allowed_domain}).`);
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to create company.');
    } finally {
      setCreatingCompany(false);
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setCreatingUser(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const created = await adminCreateUser({
        company_id: targetCompanyId,
        name: userName.trim(),
        email: userEmail.trim(),
        department: userDept.trim(),
        role: userRoleTitle.trim(),
        auth_role: userAuthRole,
        password: userPassword
      });
      setUserName('');
      setUserEmail('');
      setUserPassword('');
      setSuccessMsg(
        `Created ${
          created.auth_role === 'hr_leadership'
            ? 'Senior Management'
            : created.auth_role === 'hr_reviewer'
            ? 'HR'
            : 'Employee'
        } account "${created.email}" in ${created.company_name}.`
      );
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to create user.');
    } finally {
      setCreatingUser(false);
    }
  };

  const handleDeleteUser = async (uid) => {
    setError(null);
    try {
      await adminDeleteUser(uid);
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to delete user.');
    }
  };

  const selectedCompObj = companies.find((c) => c.id === targetCompanyId);
  const totalPages = Math.max(1, Math.ceil(users.length / PAGE_SIZE));
  const safePage = Math.min(currentPage, totalPages);
  const startIndex = (safePage - 1) * PAGE_SIZE;
  const paginatedUsers = users.slice(startIndex, startIndex + PAGE_SIZE);

  return (
    <div className="max-w-7xl mx-auto p-4 sm:p-6 space-y-6">
      {/* Header */}
      <div className="bg-white rounded-2xl p-6 border border-ice-silver-dark/40 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2 text-deep-aubergine font-bold text-lg">
            <Shield className="w-5 h-5 text-marigold" />
            <h2>Platform Admin Panel</h2>
          </div>
          <p className="text-xs text-deep-aubergine/70 mt-1">
            Manage companies and provision or remove Employee and HR accounts directly in PostgreSQL.
          </p>
        </div>
        <span className="text-xs font-mono bg-deep-aubergine text-marigold px-3 py-1.5 rounded-xl font-bold">
          Signed in as: {currentUser?.email}
        </span>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-300 text-xs text-rose-900 flex items-center space-x-2">
          <AlertCircle className="w-4 h-4 shrink-0 text-rose-700" />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-300 text-xs text-emerald-900 font-semibold">
          {successMsg}
        </div>
      )}

      {/* Top Grid: Create Company + Create Employee/HR */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Create Company */}
        <div className="bg-white rounded-2xl p-6 border border-ice-silver-dark/40 shadow-sm">
          <h3 className="text-sm font-bold text-deep-aubergine mb-3 flex items-center">
            <PlusCircle className="w-4 h-4 text-marigold mr-2" />
            Create Company Workspace
          </h3>
          <form onSubmit={handleCreateCompany} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                type="text"
                placeholder="Company Name (e.g. TechNova Inc)"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                required
                className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
              />
              <input
                type="text"
                placeholder="Allowed Email Domain (e.g. technova.com)"
                value={companyDomain}
                onChange={(e) => setCompanyDomain(e.target.value)}
                required
                className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
              />
            </div>
            <button
              type="submit"
              disabled={creatingCompany}
              className="px-4 py-2 rounded-xl bg-deep-aubergine text-white hover:bg-aubergine-light text-xs font-bold shadow-sm disabled:opacity-50"
            >
              {creatingCompany ? 'Creating...' : 'Create Company'}
            </button>
          </form>

          <div className="mt-4 pt-4 border-t border-ice-silver-dark/20 space-y-2">
            <div className="text-xs font-bold text-deep-aubergine flex items-center">
              <Building2 className="w-3.5 h-3.5 text-marigold mr-1.5" />
              Registered Companies ({companies.length})
            </div>
            <div className="flex flex-wrap gap-2">
              {companies.map((c) => (
                <span
                  key={c.id}
                  className="text-[11px] px-2.5 py-1 rounded-lg bg-ice-silver-light border border-ice-silver-dark/40 text-deep-aubergine"
                >
                  <strong>{c.name}</strong> (@{c.allowed_domain || 'any'}) · {c.user_count} users
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Add Employee or HR */}
        <div className="bg-white rounded-2xl p-6 border border-ice-silver-dark/40 shadow-sm">
          <h3 className="text-sm font-bold text-deep-aubergine mb-3 flex items-center">
            <UserPlus className="w-4 h-4 text-marigold mr-2" />
            Create Employee or HR Account
          </h3>
          <form onSubmit={handleCreateUser} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <select
              value={targetCompanyId}
              onChange={(e) => setTargetCompanyId(e.target.value)}
              required
              className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-white font-semibold"
            >
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} (@{c.allowed_domain || 'any'})
                </option>
              ))}
            </select>
            <select
              value={userAuthRole}
              onChange={(e) => setUserAuthRole(e.target.value)}
              className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-white font-semibold"
            >
              <option value="hr_reviewer">Role: HR Reviewer</option>
              <option value="hr_leadership">Role: Senior Management (Director / VP / CTO / COO)</option>
              <option value="employee">Role: Employee</option>
            </select>
            <input
              type="text"
              placeholder="Full Name"
              value={userName}
              onChange={(e) => setUserName(e.target.value)}
              required
              className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
            />
            <input
              type="email"
              placeholder={
                selectedCompObj?.allowed_domain
                  ? `Work Email (@${selectedCompObj.allowed_domain})`
                  : 'Work Email'
              }
              value={userEmail}
              onChange={(e) => setUserEmail(e.target.value)}
              required
              className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
            />
            <input
              type="text"
              placeholder="Department"
              value={userDept}
              onChange={(e) => setUserDept(e.target.value)}
              required
              className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
            />
            <input
              type="text"
              placeholder="Job Title (e.g. Director, VP, CTO, COO, HR Manager)"
              value={userRoleTitle}
              onChange={(e) => setUserRoleTitle(e.target.value)}
              required
              className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
            />
            <input
              type="password"
              placeholder="Password (8+ chars, letter & number)"
              value={userPassword}
              onChange={(e) => setUserPassword(e.target.value)}
              minLength={8}
              required
              className="sm:col-span-2 px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
            />
            <div className="sm:col-span-2 flex justify-end">
              <button
                type="submit"
                disabled={creatingUser}
                className="px-5 py-2 rounded-xl bg-marigold text-deep-aubergine hover:bg-marigold-hover text-xs font-bold shadow-sm disabled:opacity-50"
              >
                {creatingUser ? 'Creating...' : 'Create User'}
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* Users Table */}
      <div className="bg-white rounded-2xl border border-ice-silver-dark/40 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-ice-silver-dark/30 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-2 text-sm font-bold text-deep-aubergine">
            <Users className="w-4 h-4 text-marigold" />
            <span>Users ({users.length})</span>
          </div>
          <select
            value={filterCompanyId}
            onChange={(e) => {
              const val = e.target.value;
              setFilterCompanyId(val);
              setCurrentPage(1);
              loadAll(val);
            }}
            className="px-3 py-1.5 text-xs rounded-xl border border-ice-silver-dark bg-white font-medium"
          >
            <option value="">All Companies</option>
            {companies.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <div className="p-6 text-xs text-deep-aubergine/70 animate-pulse">Loading users...</div>
        ) : (
          <>
            <div className="divide-y divide-ice-silver-dark/20">
              {paginatedUsers.map((u) => (
                <div key={u.id} className="px-6 py-3 flex items-center justify-between gap-4 text-xs">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-deep-aubergine">{u.name}</span>
                      <span className="font-mono text-[10px] text-deep-aubergine/60">({u.id})</span>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                          u.auth_role === 'admin'
                            ? 'bg-deep-aubergine text-cream-light border-deep-aubergine'
                            : u.auth_role === 'hr_leadership'
                            ? 'bg-pastel-lavender text-soft-plum border-lavender-accent/60'
                            : u.auth_role === 'hr_reviewer'
                            ? 'bg-soft-peach text-espresso border-peach-accent/60'
                            : 'bg-sage-light text-sage-deep border-muted-sage'
                        }`}
                      >
                        {u.auth_role === 'admin'
                          ? 'Admin'
                          : u.auth_role === 'hr_leadership'
                          ? 'Leadership'
                          : u.auth_role === 'hr_reviewer'
                          ? 'HR'
                          : 'Employee'}
                      </span>
                      <span className="text-[10px] font-semibold text-deep-aubergine/70 bg-ice-silver-light px-2 py-0.5 rounded">
                        {u.company_name}
                      </span>
                    </div>
                    <div className="text-deep-aubergine/70 mt-0.5">
                      {u.email} · {u.role} ({u.department})
                    </div>
                  </div>

                  {u.auth_role !== 'admin' && (
                    <button
                      type="button"
                      onClick={() => handleDeleteUser(u.id)}
                      title="Remove user"
                      className="p-2 rounded-lg text-rose-700 hover:bg-rose-50 transition-colors"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              ))}
            </div>

            {users.length > 0 && (
              <div className="px-6 py-3 border-t border-ice-silver-dark/20 bg-ice-silver-light/40 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-deep-aubergine/70">
                  Showing {startIndex + 1}–{Math.min(startIndex + PAGE_SIZE, users.length)} of {users.length} users
                </span>
                <div className="flex items-center space-x-2">
                  <button
                    type="button"
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                    disabled={safePage <= 1}
                    className="px-3 py-1 rounded-lg border border-ice-silver-dark bg-white font-semibold text-deep-aubergine hover:bg-ice-silver disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <span className="font-semibold text-deep-aubergine">
                    Page {safePage} of {totalPages}
                  </span>
                  <button
                    type="button"
                    onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                    disabled={safePage >= totalPages}
                    className="px-3 py-1 rounded-lg border border-ice-silver-dark bg-white font-semibold text-deep-aubergine hover:bg-ice-silver disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
