import React from 'react';
import StatusPill from './StatusPill';
import ResolveLogo from './ResolveLogo';
import {
  BookOpen,
  MessageSquareText,
  ClipboardCheck,
  BarChart3,
  FileText,
  LogOut,
  Users,
  LayoutDashboard
} from 'lucide-react';

const ROLE_LABELS = {
  employee: { label: 'Employee', className: 'bg-sage-light text-sage-deep border-muted-sage' },
  hr_reviewer: { label: 'HR Reviewer', className: 'bg-soft-peach text-espresso border-peach-accent/60' },
  hr_leadership: { label: 'Leadership', className: 'bg-pastel-lavender text-soft-plum border-lavender-accent/60' },
  admin: { label: 'Admin', className: 'bg-espresso text-cream-light border-espresso' }
};

export default function Header({ activeTab, setActiveTab, currentUser, onLogout }) {
  const role = currentUser?.auth_role || 'employee';
  const roleBadge = ROLE_LABELS[role] || ROLE_LABELS.employee;

  const navItems = [];
  if (role === 'admin') {
    navItems.push({ id: 'admin_panel', label: 'Admin Portal', icon: LayoutDashboard });
  } else if (role === 'employee') {
    navItems.push({ id: 'employee_home', label: 'Dashboard', icon: LayoutDashboard });
    navItems.push({ id: 'chat', label: 'AI Assistant', icon: MessageSquareText });
    navItems.push({ id: 'my_tickets', label: 'My Tickets', icon: FileText });
    navItems.push({ id: 'policy', label: 'Policies', icon: BookOpen });
  } else if (role === 'hr_reviewer') {
    navItems.push({ id: 'hr_queue', label: 'Review Queue', icon: ClipboardCheck });
    navItems.push({ id: 'chat', label: 'AI Assistant', icon: MessageSquareText });
    navItems.push({ id: 'analytics', label: 'Analytics', icon: BarChart3 });
    navItems.push({ id: 'team', label: 'Team', icon: Users });
    navItems.push({ id: 'policy', label: 'Policies', icon: BookOpen });
  } else if (role === 'hr_leadership') {
    navItems.push({ id: 'analytics', label: 'Analytics', icon: BarChart3 });
    navItems.push({ id: 'policy', label: 'Policies', icon: BookOpen });
  }

  return (
    <header className="sticky top-0 z-50 bg-cream-light/90 backdrop-blur-md border-b border-cream-dark/80 shadow-soft-card">
      <div className="max-w-screen-2xl mx-auto px-4 sm:px-6">
        <div className="flex items-center justify-between h-16 gap-3">
          {/* Logo & Tenant */}
          <div className="shrink-0">
            <ResolveLogo
              size={32}
              subtitle={currentUser?.company_name || 'Workspace'}
            />
          </div>

          {/* Warm Pill Navigation */}
          <nav className="flex items-center gap-1 bg-warm-cream/80 p-1 rounded-full border border-cream-dark/70 overflow-x-auto">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold transition-all whitespace-nowrap ${
                    isActive
                      ? 'bg-espresso text-cream-light shadow-soft-card'
                      : 'text-espresso-soft hover:text-espresso hover:bg-cream-light'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Profile, Role Pill, Logout, Health */}
          <div className="flex items-center gap-2 shrink-0">
            <div className="hidden lg:flex items-center gap-2 bg-warm-cream/80 rounded-full px-3 py-1 border border-cream-dark/70">
              <div className="w-6 h-6 rounded-full bg-pastel-lavender text-soft-plum font-bold text-[11px] flex items-center justify-center">
                {currentUser?.name?.charAt(0) || 'U'}
              </div>
              <span className="text-xs font-semibold text-espresso">{currentUser?.name}</span>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${roleBadge.className}`}>
                {roleBadge.label}
              </span>
            </div>

            <button
              onClick={onLogout}
              title="Sign out"
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-cream-light hover:bg-peach-light border border-cream-dark text-xs font-semibold text-espresso transition-colors"
            >
              <LogOut className="w-3.5 h-3.5 text-soft-plum" />
              <span className="hidden xl:inline">Sign Out</span>
            </button>

            <StatusPill />
          </div>
        </div>
      </div>
    </header>
  );
}
