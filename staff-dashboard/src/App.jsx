import React, { useState, useEffect } from 'react';
import Login from './components/Login';
import ChangePasswordModal from './components/ChangePasswordModal';
import Navbar from './components/Navbar';
import DepartmentHeadDashboard from './components/DepartmentHeadDashboard';
import SuperAdminDashboard from './components/SuperAdminDashboard';

export default function App() {
  const [user, setUser] = useState(null);
  const [activeTab, setActiveTab] = useState('complaints');

  useEffect(() => {
    const savedUser = localStorage.getItem('cgms_staff_user');
    if (savedUser) {
      try {
        const parsed = JSON.parse(savedUser);
        setUser(parsed);
        if (parsed.role === 'DEPT_HEAD') {
          setActiveTab('dept_complaints');
        } else {
          setActiveTab('complaints');
        }
      } catch (e) {
        localStorage.removeItem('cgms_staff_user');
      }
    }
  }, []);

  const handleLoginSuccess = (userData) => {
    setUser(userData);
    if (userData.role === 'DEPT_HEAD') {
      setActiveTab('dept_complaints');
    } else {
      setActiveTab('complaints');
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('cgms_staff_access_token');
    localStorage.removeItem('cgms_staff_refresh_token');
    localStorage.removeItem('cgms_staff_user');
    setUser(null);
  };

  if (!user) {
    return <Login onLoginSuccess={handleLoginSuccess} />;
  }

  if (user.must_change_password) {
    return (
      <ChangePasswordModal
        user={user}
        onPasswordChanged={(updatedUser) => {
          setUser(updatedUser);
          localStorage.setItem('cgms_staff_user', JSON.stringify(updatedUser));
        }}
        onLogout={handleLogout}
      />
    );
  }

  const isSuperAdmin = user.role === 'SUPER_ADMIN';

  return (
    <div className="min-h-screen flex flex-col bg-[#F4F3EF]">
      <Navbar
        user={user}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onLogout={handleLogout}
      />

      <main className="grow">
        {isSuperAdmin ? (
          <SuperAdminDashboard activeSubTab={activeTab} />
        ) : (
          <DepartmentHeadDashboard user={user} />
        )}
      </main>

      <footer className="bg-white border-t border-[#D5D0C7] py-5 text-center text-xs text-slate-500">
        <div className="max-w-7xl mx-auto px-4">
          <p className="font-semibold text-slate-700 mb-1">
            Budhanilkantha Municipality • Internal Grievance Management Infrastructure
          </p>
          <p>
            Complies with Nepal Public Service Operations and National IT Guidelines.
          </p>
        </div>
      </footer>
    </div>
  );
}
