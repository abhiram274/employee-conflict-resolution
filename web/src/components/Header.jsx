import React from 'react';
import StatusPill from './StatusPill';
import {
  Scale,
  BookOpen,
  MessageSquareText,
  ClipboardCheck,
  BarChart3,
  FileText,
  LogOut,
  Users
} from 'lucide-react';

const ROLE_LABELS = {
  employee: 'Employee',
  hr_reviewer: 'HR',
  admin: 'Admin'
};

export default function Header({ activeTab, setActiveTab, currentUser, onLogout }) {
  const role = currentUser?.auth_role || 'employee';

  const navItems = [];
  if (role === 'admin') {
    navItems.push({ id: 'admin_panel', label: 'Admin Panel', icon: ClipboardCheck });
  } else {
    if (role === 'hr_reviewer') {
      navItems.push({ id: 'hr_queue', label: 'Review Queue', icon: ClipboardCheck });
    }
    navItems.push({ id: 'chat', label: 'Conflict Help Chat', icon: MessageSquareText });
    if (role === 'employee') {
      navItems.push({ id: 'my_tickets', label: 'My Tickets', icon: FileText });
    }
    if (role === 'hr_reviewer') {
      navItems.push({ id: 'analytics', label: 'Analytics', icon: BarChart3 });
      navItems.push({ id: 'team', label: 'Team', icon: Users });
    }
    navItems.push({ id: 'policy', label: 'Policy Search', icon: BookOpen });
  }

  return (
    <header className="bg-deep-aubergine text-white shadow-md sticky top-0 z-50">
      <div className="max-w-screen-2xl mx-auto px-3 sm:px-5">
        <div className="flex items-center justify-between h-16 gap-2">
          {/* Company Branding */}
          <div className="flex items-center space-x-2.5 shrink-0">
            <div className="w-8 h-8 rounded-lg bg-marigold flex items-center justify-center shadow-inner">
              <Scale className="w-4 h-4 text-deep-aubergine" />
            </div>
            <div className="hidden sm:block leading-tight">
              <div className="font-bold tracking-tight text-sm text-white">
                {currentUser?.company_name || 'Company Workspace'}
              </div>
              <p className="text-[10px] text-ice-silver/80">
                Employee Conflict Resolution
              </p>
            </div>
          </div>

          {/* Single-Row Navigation Tabs (No Horizontal Scrollbar) */}
          <nav className="flex flex-wrap items-center gap-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`flex items-center space-x-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap ${
                    activeTab === item.id
                      ? 'bg-marigold text-deep-aubergine shadow-sm'
                      : 'text-ice-silver hover:bg-white/10 hover:text-white'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Authenticated User Pill & Status */}
          <div className="flex items-center space-x-2 shrink-0">
            <div className="hidden lg:flex items-center bg-white/10 rounded-lg px-2 py-1 text-xs border border-white/15 space-x-1.5">
              <span className="font-semibold text-white">{currentUser?.name}</span>
              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-marigold text-deep-aubergine">
                {ROLE_LABELS[role] || role}
              </span>
            </div>

            <button
              onClick={onLogout}
              title="Sign out / switch account"
              className="flex items-center space-x-1 px-2 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-medium text-ice-silver hover:text-white transition-colors"
            >
              <LogOut className="w-3.5 h-3.5 text-marigold" />
              <span className="hidden xl:inline">Switch User</span>
            </button>

            <StatusPill />
          </div>
        </div>
      </div>
    </header>
  );
}
