import React, { useEffect, useState } from 'react';
import {
  createCompanyEmployee,
  deleteCompanyEmployee,
  fetchCompanyEmployees
} from '../services/api';
import { Users, UserPlus, Trash2, Shield, AlertCircle, Building2 } from 'lucide-react';

export default function CompanyTeamView({ currentUser }) {
  const [employees, setEmployees] = useState([]);
  const [allowedDomain, setAllowedDomain] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [department, setDepartment] = useState('Engineering');
  const [roleTitle, setRoleTitle] = useState('Software Engineer');
  const [authRole, setAuthRole] = useState('employee');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadEmployees = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchCompanyEmployees();
      setEmployees(data.employees || []);
      setAllowedDomain(data.allowed_domain || null);
    } catch (err) {
      setError(err.message || 'Unable to load company team.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadEmployees();
  }, []);

  const handleAdd = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setActionError(null);
    try {
      await createCompanyEmployee({
        name,
        email,
        department,
        role: roleTitle,
        auth_role: authRole,
        password
      });
      setName('');
      setEmail('');
      setPassword('');
      await loadEmployees();
    } catch (err) {
      setActionError(err.message || 'Failed to add team member.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (empId) => {
    setActionError(null);
    try {
      await deleteCompanyEmployee(empId);
      await loadEmployees();
    } catch (err) {
      setActionError(err.message || 'Failed to remove team member.');
    }
  };

  return (
    <div className="max-w-6xl mx-auto p-4 sm:p-6 space-y-6">
      <div className="bg-white rounded-2xl p-6 border border-ice-silver-dark/40 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2 text-deep-aubergine font-bold text-lg">
            <Building2 className="w-5 h-5 text-marigold" />
            <h2>{currentUser?.company_name || 'Company'} Team Directory</h2>
          </div>
          <p className="text-xs text-deep-aubergine/70 mt-1">
            Add or remove Employee and HR accounts strictly inside your company workspace.
          </p>
        </div>
        <span className="text-xs font-mono bg-ice-silver-light px-3 py-1.5 rounded-xl border border-ice-silver-dark/40 text-deep-aubergine">
          Workspace: <strong>{currentUser?.company_name || currentUser?.company_id}</strong>
        </span>
      </div>

      {/* Add Member Form */}
      <div className="bg-white rounded-2xl p-6 border border-ice-silver-dark/40 shadow-sm">
        <h3 className="text-sm font-bold text-deep-aubergine mb-4 flex items-center">
          <UserPlus className="w-4 h-4 text-marigold mr-2" />
          Add Team Member
        </h3>

        <form onSubmit={handleAdd} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <input
            type="text"
            placeholder="Full Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
          />
          <input
            type="email"
            placeholder={allowedDomain ? `Work Email (@${allowedDomain})` : 'Work Email'}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
          />
          <input
            type="text"
            placeholder="Department"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            required
            className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
          />
          <input
            type="text"
            placeholder="Job Title"
            value={roleTitle}
            onChange={(e) => setRoleTitle(e.target.value)}
            required
            className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
          />
          <select
            value={authRole}
            onChange={(e) => setAuthRole(e.target.value)}
            className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-white font-semibold"
          >
            <option value="employee">Role: Employee</option>
            <option value="hr_reviewer">Role: HR</option>
          </select>
          <input
            type="password"
            placeholder="Password (8+ chars, letter & number)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={8}
            required
            className="px-3 py-2 text-xs rounded-xl border border-ice-silver-dark bg-ice-silver-light/40 focus:outline-none focus:ring-2 focus:ring-marigold"
          />
          <div className="sm:col-span-2 lg:col-span-3 flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2 rounded-xl bg-deep-aubergine text-white hover:bg-aubergine-light text-xs font-bold shadow-sm disabled:opacity-50"
            >
              {submitting ? 'Adding...' : 'Create Account'}
            </button>
          </div>
        </form>

        {actionError && (
          <div className="mt-3 p-3 rounded-xl bg-rose-50 border border-rose-300 text-xs text-rose-900 flex items-center space-x-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-700" />
            <span>{actionError}</span>
          </div>
        )}
      </div>

      {/* Employee List */}
      <div className="bg-white rounded-2xl border border-ice-silver-dark/40 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-ice-silver-dark/30 flex items-center justify-between">
          <div className="flex items-center space-x-2 text-sm font-bold text-deep-aubergine">
            <Users className="w-4 h-4 text-marigold" />
            <span>Company Accounts ({employees.length})</span>
          </div>
        </div>

        {loading && (
          <div className="p-6 text-xs text-deep-aubergine/70 animate-pulse">
            Loading company directory...
          </div>
        )}

        {error && (
          <div className="p-6 text-xs text-rose-800">{error}</div>
        )}

        {!loading && !error && (
          <div className="divide-y divide-ice-silver-dark/20">
            {employees.map((emp) => (
              <div key={emp.id} className="px-6 py-3 flex items-center justify-between gap-4 text-xs">
                <div>
                  <div className="flex items-center space-x-2">
                    <span className="font-bold text-deep-aubergine">{emp.name}</span>
                    <span className="font-mono text-[10px] text-deep-aubergine/60">({emp.id})</span>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                        emp.auth_role === 'hr_reviewer'
                          ? 'bg-marigold text-deep-aubergine border-marigold-hover'
                          : 'bg-ice-silver text-deep-aubergine border-ice-silver-dark'
                      }`}
                    >
                      {emp.auth_role === 'hr_reviewer' ? (
                        <span className="inline-flex items-center space-x-1">
                          <Shield className="w-2.5 h-2.5 mr-1" />
                          HR
                        </span>
                      ) : (
                        'Employee'
                      )}
                    </span>
                  </div>
                  <div className="text-deep-aubergine/70 mt-0.5">
                    {emp.email} · {emp.role} ({emp.department})
                  </div>
                </div>

                {emp.id !== currentUser?.id && (
                  <button
                    type="button"
                    onClick={() => handleDelete(emp.id)}
                    title="Remove account"
                    className="p-2 rounded-lg text-rose-700 hover:bg-rose-50 transition-colors"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
