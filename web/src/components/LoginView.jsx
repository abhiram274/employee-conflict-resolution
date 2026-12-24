import React, { useEffect, useState } from 'react';
import { fetchDemoUsers, login, signupEmployee } from '../services/api';
import { Scale, Lock, UserCheck, Shield, Users, ArrowRight, UserPlus } from 'lucide-react';

const ROLE_META = {
  employee: {
    label: 'Employee',
    badge: 'bg-ice-silver text-deep-aubergine border-ice-silver-dark',
    icon: Users,
    desc: 'Report workplace conflicts and view only your own tickets'
  },
  hr_reviewer: {
    label: 'HR',
    badge: 'bg-marigold text-deep-aubergine border-marigold-hover',
    icon: Shield,
    desc: 'Review queue, manage company policies & team, and view redacted analytics'
  }
};

export default function LoginView({ onLoginSuccess }) {
  const [authMode, setAuthMode] = useState('login'); // 'login' | 'employee_signup'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [empName, setEmpName] = useState('');
  const [empEmail, setEmpEmail] = useState('');
  const [empDept, setEmpDept] = useState('');
  const [empRole, setEmpRole] = useState('');
  const [empPassword, setEmpPassword] = useState('');
  const [empConfirmPassword, setEmpConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [demoUsers, setDemoUsers] = useState([]);
  const [loadingUsers, setLoadingUsers] = useState(true);
  const [usersError, setUsersError] = useState(null);
  const [demoHint, setDemoHint] = useState('resolvai2026');

  const loadDemoUsers = () => {
    setLoadingUsers(true);
    setUsersError(null);
    fetchDemoUsers()
      .then((res) => {
        setDemoUsers(res.users || []);
        if (res.demo_password_hint) {
          setDemoHint(res.demo_password_hint);
        }
      })
      .catch((err) => {
        setUsersError(err.message || 'Unable to load demo accounts from backend.');
      })
      .finally(() => setLoadingUsers(false));
  };

  useEffect(() => {
    loadDemoUsers();
  }, []);

  const performLogin = async (loginEmail, pw) => {
    setLoading(true);
    setError(null);
    try {
      const res = await login(loginEmail.trim(), pw);
      onLoginSuccess(res.user);
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError('Please enter your work email and password.');
      return;
    }
    performLogin(email, password);
  };

  const handleEmployeeSignup = async (e) => {
    e.preventDefault();
    if (empPassword !== empConfirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    if (empPassword.length < 8 || !/[A-Za-z]/.test(empPassword) || !/\d/.test(empPassword)) {
      setError('Password must be at least 8 characters and include at least 1 letter and 1 number.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await signupEmployee({
        name: empName.trim(),
        email: empEmail.trim(),
        department: empDept.trim(),
        role: empRole.trim() || 'Employee',
        password: empPassword
      });
      onLoginSuccess(res.user);
    } catch (err) {
      setError(err.message || 'Employee signup failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-ice-silver flex items-center justify-center p-4">
      <div className="max-w-4xl w-full grid grid-cols-1 md:grid-cols-2 gap-6 bg-white rounded-2xl shadow-xl border border-ice-silver-dark/50 overflow-hidden">
        {/* Left: Brand & Sign-In Form */}
        <div className="p-8 flex flex-col justify-between bg-deep-aubergine text-white">
          <div>
            <div className="flex items-center space-x-3 mb-6">
              <div className="w-11 h-11 rounded-xl bg-marigold flex items-center justify-center shadow">
                <Scale className="w-6 h-6 text-deep-aubergine" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-tight">ResolvAI</h1>
                <p className="text-xs text-ice-silver/80">Employee Conflict Resolution &amp; Review Portal</p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-1 mb-4 bg-white/10 p-1 rounded-xl">
              <button
                type="button"
                onClick={() => { setAuthMode('login'); setError(null); }}
                className={`py-1.5 px-2 rounded-lg text-xs font-bold transition-colors ${
                  authMode === 'login' ? 'bg-marigold text-deep-aubergine' : 'text-ice-silver hover:text-white'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => { setAuthMode('employee_signup'); setError(null); }}
                className={`py-1.5 px-2 rounded-lg text-xs font-bold transition-colors ${
                  authMode === 'employee_signup' ? 'bg-marigold text-deep-aubergine' : 'text-ice-silver hover:text-white'
                }`}
              >
                Employee Sign Up
              </button>
            </div>

            {authMode === 'login' && (
              <>
                <h2 className="text-lg font-semibold mb-1">Company Workspace Sign In</h2>
                <p className="text-xs text-ice-silver/75 mb-5">
                  Strict tenant-isolated RBAC across Employee and HR accounts.
                </p>

                <form onSubmit={handleSubmit} className="space-y-4">
                  <div>
                    <label className="block text-xs font-semibold text-ice-silver mb-1">
                      Work Email (Company Domain)
                    </label>
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="name@yourcompany.com"
                      autoComplete="email"
                      className="w-full px-3.5 py-2.5 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                      required
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-ice-silver mb-1">
                      Password
                    </label>
                    <input
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      autoComplete="current-password"
                      className="w-full px-3.5 py-2.5 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                      required
                    />
                  </div>

                  {error && (
                    <div className="p-2.5 rounded-lg bg-rose-900/60 border border-rose-400/50 text-xs text-rose-100">
                      {error}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full py-2.5 rounded-xl bg-marigold text-deep-aubergine font-bold text-sm hover:bg-marigold-hover transition-colors flex items-center justify-center space-x-2 disabled:opacity-50"
                  >
                    <Lock className="w-4 h-4" />
                    <span>{loading ? 'Signing In...' : 'Sign In'}</span>
                  </button>
                </form>
              </>
            )}

            {authMode === 'employee_signup' && (
              <>
                <h2 className="text-lg font-semibold mb-1">Employee Sign Up</h2>
                <p className="text-xs text-ice-silver/75 mb-4">
                  Use your company work email to join your company&apos;s confidential conflict resolution portal.
                </p>

                <form onSubmit={handleEmployeeSignup} className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-ice-silver mb-1">Full Name</label>
                    <input
                      type="text"
                      value={empName}
                      onChange={(e) => setEmpName(e.target.value)}
                      placeholder="Your Full Name"
                      className="w-full px-3.5 py-2 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-ice-silver mb-1">Company Work Email</label>
                    <input
                      type="email"
                      value={empEmail}
                      onChange={(e) => setEmpEmail(e.target.value)}
                      placeholder="you@yourcompany.com"
                      className="w-full px-3.5 py-2 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                      required
                    />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-xs font-semibold text-ice-silver mb-1">Department</label>
                      <input
                        type="text"
                        value={empDept}
                        onChange={(e) => setEmpDept(e.target.value)}
                        placeholder="e.g. Engineering"
                        className="w-full px-3.5 py-2 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                        required
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-ice-silver mb-1">Job Title</label>
                      <input
                        type="text"
                        value={empRole}
                        onChange={(e) => setEmpRole(e.target.value)}
                        placeholder="e.g. Analyst"
                        className="w-full px-3.5 py-2 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                        required
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-xs font-semibold text-ice-silver mb-1">Password</label>
                      <input
                        type="password"
                        value={empPassword}
                        onChange={(e) => setEmpPassword(e.target.value)}
                        placeholder="8+ chars, letter & number"
                        minLength={8}
                        className="w-full px-3.5 py-2 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                        required
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-ice-silver mb-1">Confirm Password</label>
                      <input
                        type="password"
                        value={empConfirmPassword}
                        onChange={(e) => setEmpConfirmPassword(e.target.value)}
                        placeholder="Re-enter password"
                        minLength={8}
                        className="w-full px-3.5 py-2 rounded-xl bg-white/10 border border-white/20 text-sm text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-marigold"
                        required
                      />
                    </div>
                  </div>

                  {error && (
                    <div className="p-2.5 rounded-lg bg-rose-900/60 border border-rose-400/50 text-xs text-rose-100">
                      {error}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full py-2.5 rounded-xl bg-marigold text-deep-aubergine font-bold text-sm hover:bg-marigold-hover transition-colors flex items-center justify-center space-x-2 disabled:opacity-50"
                  >
                    <UserPlus className="w-4 h-4" />
                    <span>{loading ? 'Creating Account...' : 'Create Employee Account'}</span>
                  </button>
                </form>
              </>
            )}
          </div>

          <div className="mt-6 pt-4 border-t border-white/10 text-[11px] text-ice-silver/70">
            Human Gate invariant: No ticket can reach <code className="text-marigold">resolved</code> without a recorded row in <code className="text-marigold">hr_decisions</code>.
          </div>
        </div>

        {/* Right: Quick Role Persona Sign-In */}
        <div className="p-8 bg-ice-silver-light flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-bold text-deep-aubergine flex items-center">
                <UserCheck className="w-4 h-4 text-marigold mr-1.5" />
                Quick Demo Accounts (Real JWT)
              </h3>
              {demoHint && (
                <span className="text-[10px] font-mono bg-white px-2 py-0.5 rounded border border-ice-silver-dark/50 text-deep-aubergine/80">
                  pw: {demoHint}
                </span>
              )}
            </div>
            <p className="text-xs text-deep-aubergine/70 mb-4">
              Click any persona to authenticate via <code className="font-mono">/auth/login</code> and test server-enforced access rules:
            </p>

            <div className="space-y-2.5 max-h-[340px] overflow-y-auto pr-1">
              {demoUsers.map((u) => {
                const meta = ROLE_META[u.auth_role] || ROLE_META.employee;
                const Icon = meta.icon;
                return (
                  <button
                    key={u.id}
                    type="button"
                    disabled={loading}
                    onClick={() => {
                      setEmail(u.email);
                      setPassword(demoHint || 'resolvai2026');
                      performLogin(u.email, demoHint || 'resolvai2026');
                    }}
                    className="w-full text-left p-3 rounded-xl bg-white border border-ice-silver-dark/50 hover:border-marigold shadow-sm transition-all flex items-center justify-between group"
                  >
                    <div className="flex items-start space-x-3">
                      <div className="p-2 rounded-lg bg-ice-silver-light text-deep-aubergine group-hover:bg-marigold/20">
                        <Icon className="w-4 h-4" />
                      </div>
                      <div>
                        <div className="flex items-center space-x-2">
                          <span className="text-xs font-bold text-deep-aubergine">{u.name}</span>
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${meta.badge}`}>
                            {meta.label}
                          </span>
                        </div>
                        <div className="text-[11px] text-deep-aubergine/70">{u.role} · {u.department} · {u.company_name || 'ACME Corp'}</div>
                        <div className="text-[10px] text-deep-aubergine/50">{meta.desc}</div>
                      </div>
                    </div>
                    <ArrowRight className="w-4 h-4 text-deep-aubergine/40 group-hover:text-deep-aubergine shrink-0" />
                  </button>
                );
              })}

              {loadingUsers && (
                <div className="text-xs text-deep-aubergine/70 p-4 bg-white rounded-xl border border-ice-silver-dark/40 animate-pulse">
                  Loading demo personas from backend...
                </div>
              )}

              {!loadingUsers && usersError && (
                <div className="text-xs text-rose-900 p-4 bg-rose-50 rounded-xl border border-rose-300 flex items-center justify-between gap-2">
                  <span>{usersError}</span>
                  <button
                    type="button"
                    onClick={loadDemoUsers}
                    className="px-2.5 py-1 rounded-lg bg-rose-700 text-white font-semibold shrink-0"
                  >
                    Retry
                  </button>
                </div>
              )}

              {!loadingUsers && !usersError && demoUsers.length === 0 && (
                <div className="text-xs text-deep-aubergine/70 p-4 bg-white rounded-xl border border-ice-silver-dark/40">
                  No preset demo personas returned. Use the Employee ID / Email form on the left to sign in.
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
