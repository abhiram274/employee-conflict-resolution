import React, { useEffect, useState } from 'react';
import Header from './components/Header';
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
  return 'chat';
}

export default function App() {
  const [currentUser, setCurrentUser] = useState(() => getStoredUser());
  const [authChecking, setAuthChecking] = useState(() => Boolean(getStoredToken()));
  const [activeTab, setActiveTab] = useState(() =>
    defaultTabForRole(getStoredUser()?.auth_role)
  );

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
    setCurrentUser(user);
    setActiveTab(defaultTabForRole(user.auth_role));
  };

  const handleLogout = () => {
    clearAuthSession();
    setCurrentUser(null);
  };

  if (authChecking) {
    return (
      <div className="min-h-screen bg-ice-silver flex items-center justify-center text-sm font-semibold text-deep-aubergine">
        Verifying session...
      </div>
    );
  }

  if (!currentUser) {
    return <LoginView onLoginSuccess={handleLoginSuccess} />;
  }

  return (
    <div className="min-h-screen bg-ice-silver text-deep-aubergine font-sans flex flex-col selection:bg-marigold selection:text-deep-aubergine">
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

        {activeTab === 'hr_queue' && currentUser.auth_role === 'hr_reviewer' && (
          <HRReviewQueue />
        )}

        {currentUser.auth_role !== 'hr_leadership' && currentUser.auth_role !== 'admin' && (
          <div className={activeTab === 'chat' ? '' : 'hidden'}>
            <ChatWindow key={currentUser.id} currentEmployee={currentUser} />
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
