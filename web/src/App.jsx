import React, { useEffect, useState } from 'react';
import Header from './components/Header';
import LandingPage from './components/LandingPage';
import EmployeeDashboardView from './components/EmployeeDashboardView';
import ChatWindow from './components/ChatWindow';
import PolicySearch from './components/PolicySearch';
import LoginView from './components/LoginView';
import HRReviewQueue from './components/HRReviewQueue';
import MyTicketsView from './components/MyTicketsView';
import LeadershipAnalyticsView from './components/LeadershipAnalyticsView';
import CompanyTeamView from './components/CompanyTeamView';
import AdminPanelView from './components/AdminPanelView';
import {
  clearAuthSession,
  fetchMe,
  getStoredToken,
  getStoredUser,
  setAuthSession
} from './services/api';

function defaultTabForRole(role) {
  if (role === 'admin') return 'admin_panel';
  if (role === 'hr_reviewer') return 'hr_queue';
  if (role === 'hr_leadership') return 'analytics';
  return 'employee_home';
}

export default function App() {
  const [currentUser, setCurrentUser] = useState(() => getStoredUser());
  const [authChecking, setAuthChecking] = useState(() => Boolean(getStoredToken()));
  const [publicView, setPublicView] = useState('home'); // 'home' | 'login' | 'register'
  const [activeTab, setActiveTab] = useState(() =>
    defaultTabForRole(getStoredUser()?.auth_role)
  );
  const [selectedConversationId, setSelectedConversationId] = useState(null);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    fetchMe()
      .then((user) => {
        setAuthSession(token, user);
        setCurrentUser(user);
        setActiveTab(defaultTabForRole(user.auth_role));
      })
      .catch(() => {
        clearAuthSession();
        setCurrentUser(null);
      })
      .finally(() => setAuthChecking(false));
  }, []);

  const handleLoginSuccess = (user) => {
    setSelectedConversationId(null);
    setCurrentUser(user);
    setActiveTab(defaultTabForRole(user.auth_role));
  };

  const handleLogout = () => {
    clearAuthSession();
    setSelectedConversationId(null);
    setCurrentUser(null);
    setPublicView('home');
  };

  const handleOpenChat = (conversationId = null) => {
    setSelectedConversationId(conversationId);
    setActiveTab('chat');
  };

  if (authChecking) {
    return (
      <div className="min-h-screen bg-warm-cream flex items-center justify-center text-sm font-semibold text-soft-plum">
        Verifying session...
      </div>
    );
  }

  if (!currentUser) {
    if (publicView === 'login' || publicView === 'register') {
      return (
        <LoginView
          initialMode={publicView === 'register' ? 'employee_signup' : 'login'}
          onLoginSuccess={handleLoginSuccess}
          onBackHome={() => setPublicView('home')}
        />
      );
    }
    return (
      <LandingPage
        currentUser={null}
        onLogin={() => setPublicView('login')}
        onRegister={() => setPublicView('register')}
        onOpenDashboard={() => setPublicView('login')}
      />
    );
  }

  return (
    <div className="min-h-screen bg-warm-cream text-espresso font-sans flex flex-col">
      <Header
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        currentUser={currentUser}
        onLogout={handleLogout}
      />

      <main className="flex-1 w-full">
        {activeTab === 'admin_panel' && currentUser.auth_role === 'admin' && (
          <AdminPanelView currentUser={currentUser} />
        )}

        {activeTab === 'employee_home' && currentUser.auth_role === 'employee' && (
          <EmployeeDashboardView
            currentUser={currentUser}
            onOpenChat={handleOpenChat}
            onOpenTickets={() => setActiveTab('my_tickets')}
            onOpenPolicies={() => setActiveTab('policy')}
          />
        )}

        {activeTab === 'hr_queue' && currentUser.auth_role === 'hr_reviewer' && (
          <HRReviewQueue />
        )}

        {currentUser.auth_role !== 'hr_leadership' && currentUser.auth_role !== 'admin' && (
          <div className={activeTab === 'chat' ? '' : 'hidden'}>
            <ChatWindow
              key={currentUser.id}
              currentEmployee={currentUser}
              initialConversationId={selectedConversationId}
            />
          </div>
        )}

        {activeTab === 'my_tickets' && currentUser.auth_role === 'employee' && (
          <MyTicketsView currentUser={currentUser} />
        )}

        {activeTab === 'analytics' &&
          (currentUser.auth_role === 'hr_leadership' ||
            currentUser.auth_role === 'hr_reviewer') && <LeadershipAnalyticsView />}

        {activeTab === 'team' && currentUser.auth_role === 'hr_reviewer' && (
          <CompanyTeamView currentUser={currentUser} />
        )}

        {activeTab === 'policy' && <PolicySearch currentUser={currentUser} />}
      </main>
    </div>
  );
}
