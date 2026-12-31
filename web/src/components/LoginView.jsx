import React, { useEffect, useState } from 'react';
import { login, signupEmployee, requestPasswordReset, submitPasswordReset } from '../services/api';
import ResolveLogo from './ResolveLogo';
import {
  Lock,
  ArrowRight,
  UserPlus,
  Eye,
  EyeOff
} from 'lucide-react';

const DEPARTMENTS = [
  'Engineering',
  'Product',
  'Design',
  'Marketing',
  'Sales',
  'Operations',
  'Finance',
  'Customer Support',
  'Human Resources',
  'Legal',
];

const JOB_TITLES = [
  'Software Engineer',
  'Senior Software Engineer',
  'Tech Lead',
  'Product Manager',
  'UX Designer',
  'Data Analyst',
  'QA Engineer',
  'Marketing Specialist',
  'Sales Executive',
  'Operations Associate',
  'Support Specialist',
  'Financial Analyst',
  'Coordinator',
];

function getPasswordStrength(pw) {
  if (!pw) return { score: 0, label: '', color: 'bg-cream-dark' };
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (/[A-Za-z]/.test(pw) && /\d/.test(pw)) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw) || pw.length >= 12) score += 1;
  if (score <= 1) return { score, label: 'Weak', color: 'bg-rose-400' };
  if (score === 2) return { score, label: 'Fair', color: 'bg-peach-accent' };
  if (score === 3) return { score, label: 'Good', color: 'bg-lavender-accent' };
  return { score, label: 'Strong', color: 'bg-sage-deep' };
}

export default function LoginView({ onLoginSuccess, initialMode = 'login', onBackHome = null }) {
  const [authMode, setAuthMode] = useState(initialMode); // 'login' | 'employee_signup'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const [empName, setEmpName] = useState('');
  const [empEmail, setEmpEmail] = useState('');
  const [empDept, setEmpDept] = useState('');
  const [empRole, setEmpRole] = useState('');
  const [empPassword, setEmpPassword] = useState('');
  const [empConfirmPassword, setEmpConfirmPassword] = useState('');
  const [showSignupPw, setShowSignupPw] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [infoMsg, setInfoMsg] = useState(null);

  // Forgot / Reset password state
  const [resetEmail, setResetEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');

  const pwStrength = getPasswordStrength(authMode === 'reset' ? newPassword : empPassword);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlToken = params.get('reset_token');
    if (urlToken) {
      setResetToken(urlToken);
      setAuthMode('reset');
    } else {
      setAuthMode(initialMode);
    }
  }, [initialMode]);

  const handleForgotSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setInfoMsg(null);
    try {
      const res = await requestPasswordReset(resetEmail.trim());
      setInfoMsg(res.message || 'If an account exists, a reset link has been sent.');
      if (res.dev_reset_token) {
        setResetToken(res.dev_reset_token);
        setAuthMode('reset');
      }
    } catch (err) {
      setError(err.message || 'Unable to process password reset request.');
    } finally {
      setLoading(false);
    }
  };

  const handleResetSubmit = async (e) => {
    e.preventDefault();
    if (newPassword !== confirmNewPassword) {
      setError('Passwords do not match.');
      return;
    }
    setLoading(true);
    setError(null);
    setInfoMsg(null);
    try {
      const res = await submitPasswordReset(resetToken.trim(), newPassword);
      setInfoMsg(res.message || 'Password updated. You can now sign in.');
      setNewPassword('');
      setConfirmNewPassword('');
      setResetToken('');
      if (window.location.search.includes('reset_token=')) {
        window.history.replaceState({}, document.title, window.location.pathname);
      }
      setAuthMode('login');
    } catch (err) {
      setError(err.message || 'Failed to reset password.');
    } finally {
      setLoading(false);
    }
  };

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
      setError(err.message || 'Employee registration failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-warm-cream flex flex-col">
      {/* Top Minimal Brand Bar */}
      <header className="max-w-5xl w-full mx-auto px-6 py-5 flex items-center justify-between">
        <button type="button" onClick={onBackHome || undefined} className="focus:outline-none">
          <ResolveLogo size={34} />
        </button>
        {onBackHome && (
          <button
            type="button"
            onClick={onBackHome}
            className="px-4 py-1.5 rounded-full bg-cream-light hover:bg-peach-light border border-cream-dark text-xs text-espresso font-bold transition-colors"
          >
            ← Back to Home
          </button>
        )}
      </header>

      {/* Centered Auth Card */}
      <main className="flex-1 flex items-center justify-center px-4 sm:px-6 pb-12">
        <div className="max-w-md w-full soft-card rounded-3xl p-7 sm:p-8 shadow-soft-lg">
          <div className="inline-flex w-full bg-cream-dark/50 p-1 rounded-2xl mb-6">
            <button
              type="button"
              onClick={() => { setAuthMode('login'); setError(null); }}
              className={`flex-1 py-2 rounded-xl text-xs font-bold transition-all ${
                authMode === 'login'
                  ? 'bg-cream-light text-espresso shadow-soft-card'
                  : 'text-espresso-soft hover:text-espresso'
              }`}
            >
              Login
            </button>
            <button
              type="button"
              onClick={() => { setAuthMode('employee_signup'); setError(null); }}
              className={`flex-1 py-2 rounded-xl text-xs font-bold transition-all ${
                authMode === 'employee_signup'
                  ? 'bg-cream-light text-espresso shadow-soft-card'
                  : 'text-espresso-soft hover:text-espresso'
              }`}
            >
              Register
            </button>
          </div>

          {authMode === 'login' && (
            <>
              <h2 className="text-2xl font-extrabold text-espresso">Welcome back</h2>
              <p className="text-xs text-espresso-soft mt-1 mb-6">
                Sign in with your work email and password.
              </p>

              {infoMsg && (
                <div className="mb-4 p-3 rounded-2xl bg-sage-light border border-muted-sage text-xs text-sage-deep font-medium">
                  {infoMsg}
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-espresso mb-1.5">
                    Work Email
                  </label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@company.org"
                    autoComplete="email"
                    className="w-full px-4 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-sm text-espresso placeholder:text-espresso-soft/50 focus:outline-none focus:ring-2 focus:ring-soft-plum/40 focus:border-soft-plum"
                    required
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="block text-xs font-semibold text-espresso">
                      Password
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setResetEmail(email);
                        setError(null);
                        setInfoMsg(null);
                        setAuthMode('forgot');
                      }}
                      className="text-[11px] font-bold text-[#7C53D1] hover:underline"
                    >
                      Forgot password?
                    </button>
                  </div>
                  <div className="relative">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      autoComplete="current-password"
                      className="w-full px-4 pr-11 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-sm text-espresso placeholder:text-espresso-soft/50 focus:outline-none focus:ring-2 focus:ring-soft-plum/40 focus:border-soft-plum"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-3 top-2.5 text-espresso-soft hover:text-espresso"
                      aria-label="Toggle password visibility"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                {error && (
                  <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 font-medium">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-2xl bg-gradient-to-r from-[#8A63E2] to-[#7448D6] hover:from-[#7A53D6] hover:to-[#663BC9] text-white font-bold text-sm transition-all shadow-soft flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  <Lock className="w-4 h-4" />
                  <span>{loading ? 'Signing in...' : 'Sign In'}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </form>
            </>
          )}

          {authMode === 'forgot' && (
            <>
              <h2 className="text-2xl font-extrabold text-espresso">Reset password</h2>
              <p className="text-xs text-espresso-soft mt-1 mb-5">
                Enter your work email and we&apos;ll send you a password reset link.
              </p>

              <form onSubmit={handleForgotSubmit} className="space-y-4">
                <input
                  type="email"
                  value={resetEmail}
                  onChange={(e) => setResetEmail(e.target.value)}
                  placeholder="name@company.org"
                  className="w-full px-4 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-sm text-espresso focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                  required
                />
                {error && (
                  <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 font-medium">
                    {error}
                  </div>
                )}
                {infoMsg && (
                  <div className="p-3 rounded-2xl bg-sage-light border border-muted-sage text-xs text-sage-deep font-medium">
                    {infoMsg}
                  </div>
                )}
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-2xl bg-gradient-to-r from-[#8A63E2] to-[#7448D6] text-white font-bold text-sm shadow-soft disabled:opacity-50"
                >
                  {loading ? 'Sending...' : 'Send Reset Link'}
                </button>
                <button
                  type="button"
                  onClick={() => { setAuthMode('login'); setError(null); }}
                  className="w-full text-xs font-semibold text-espresso-soft hover:text-espresso"
                >
                  ← Back to Login
                </button>
              </form>
            </>
          )}

          {authMode === 'reset' && (
            <>
              <h2 className="text-2xl font-extrabold text-espresso">Set new password</h2>
              <p className="text-xs text-espresso-soft mt-1 mb-4">
                Choose a strong password for your account.
              </p>
              {infoMsg && (
                <div className="mb-3 p-3 rounded-2xl bg-sage-light border border-muted-sage text-xs text-sage-deep font-medium">
                  {infoMsg}
                </div>
              )}
              <form onSubmit={handleResetSubmit} className="space-y-3.5">
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="New Password (8+ chars, letter & number)"
                  minLength={8}
                  className="w-full px-4 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-sm text-espresso focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                  required
                />
                <input
                  type="password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  placeholder="Confirm New Password"
                  minLength={8}
                  className="w-full px-4 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-sm text-espresso focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                  required
                />
                {newPassword && (
                  <div className="space-y-1">
                    <div className="flex gap-1 h-1.5">
                      {[1, 2, 3, 4].map((idx) => (
                        <div
                          key={idx}
                          className={`flex-1 rounded-full transition-all ${
                            idx <= pwStrength.score ? pwStrength.color : 'bg-cream-dark'
                          }`}
                        />
                      ))}
                    </div>
                    <div className="text-[10px] font-semibold text-espresso-soft">
                      Password strength: <span className="text-espresso">{pwStrength.label}</span>
                    </div>
                  </div>
                )}
                {error && (
                  <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 font-medium">
                    {error}
                  </div>
                )}
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-2xl bg-gradient-to-r from-[#8A63E2] to-[#7448D6] text-white font-bold text-sm shadow-soft disabled:opacity-50"
                >
                  {loading ? 'Updating...' : 'Update Password'}
                </button>
              </form>
            </>
          )}

          {authMode === 'employee_signup' && (
            <>
              <h2 className="text-2xl font-extrabold text-espresso">Create account</h2>
              <p className="text-xs text-espresso-soft mt-1 mb-5">
                Register with your company work email.
              </p>

              <form onSubmit={handleEmployeeSignup} className="space-y-3.5">
                <input
                  type="text"
                  value={empName}
                  onChange={(e) => setEmpName(e.target.value)}
                  placeholder="Full Name"
                  className="w-full px-4 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-sm text-espresso placeholder:text-espresso-soft/50 focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                  required
                />
                <input
                  type="email"
                  value={empEmail}
                  onChange={(e) => setEmpEmail(e.target.value)}
                  placeholder="Work Email (e.g. you@company.org)"
                  className="w-full px-4 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-sm text-espresso placeholder:text-espresso-soft/50 focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                  required
                />
                <div className="grid grid-cols-2 gap-2.5">
                  <select
                    value={empDept}
                    onChange={(e) => setEmpDept(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-xs text-espresso focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                    required
                  >
                    <option value="">Select Department</option>
                    {DEPARTMENTS.map((dept) => (
                      <option key={dept} value={dept}>
                        {dept}
                      </option>
                    ))}
                  </select>
                  <select
                    value={empRole}
                    onChange={(e) => setEmpRole(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-xs text-espresso focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                    required
                  >
                    <option value="">Select Job Title</option>
                    {JOB_TITLES.map((title) => (
                      <option key={title} value={title}>
                        {title}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="relative">
                    <input
                      type={showSignupPw ? 'text' : 'password'}
                      value={empPassword}
                      onChange={(e) => setEmpPassword(e.target.value)}
                      placeholder="Password"
                      minLength={8}
                      className="w-full px-3.5 pr-9 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-xs text-espresso focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowSignupPw((v) => !v)}
                      className="absolute right-2.5 top-2.5 text-espresso-soft hover:text-espresso"
                      aria-label="Toggle password visibility"
                    >
                      {showSignupPw ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                  <input
                    type={showSignupPw ? 'text' : 'password'}
                    value={empConfirmPassword}
                    onChange={(e) => setEmpConfirmPassword(e.target.value)}
                    placeholder="Confirm Password"
                    minLength={8}
                    className="w-full px-3.5 py-2.5 rounded-2xl bg-warm-cream/70 border border-cream-dark text-xs text-espresso focus:outline-none focus:ring-2 focus:ring-soft-plum/40"
                    required
                  />
                </div>

                {empPassword && (
                  <div className="space-y-1">
                    <div className="flex gap-1 h-1.5">
                      {[1, 2, 3, 4].map((idx) => (
                        <div
                          key={idx}
                          className={`flex-1 rounded-full transition-all ${
                            idx <= pwStrength.score ? pwStrength.color : 'bg-cream-dark'
                          }`}
                        />
                      ))}
                    </div>
                    <div className="text-[10px] font-semibold text-espresso-soft">
                      Password strength: <span className="text-espresso">{pwStrength.label}</span>
                    </div>
                  </div>
                )}

                {error && (
                  <div className="p-2.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-2xl bg-gradient-to-r from-[#8A63E2] to-[#7448D6] hover:from-[#7A53D6] hover:to-[#663BC9] text-white font-bold text-sm transition-all shadow-soft flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  <UserPlus className="w-4 h-4" />
                  <span>{loading ? 'Creating account...' : 'Sign Up'}</span>
                </button>
              </form>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
