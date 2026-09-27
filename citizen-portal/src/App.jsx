import React, { useState, useEffect } from 'react';
import { I18nProvider } from './i18n';
import Header from './components/Header';
import SubmitGrievance from './components/SubmitGrievance';
import TrackGrievance from './components/TrackGrievance';
import AuthModal from './components/AuthModal';

function CitizenApp() {
  const [currentTab, setCurrentTab] = useState('submit'); // 'submit' | 'track'
  const [trackedToken, setTrackedToken] = useState('');
  const [citizen, setCitizen] = useState(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);

  useEffect(() => {
    // 1. Restore citizen session if present
    const storedCitizen = localStorage.getItem('cgms_citizen_profile');
    if (storedCitizen) {
      try {
        setCitizen(JSON.parse(storedCitizen));
      } catch (e) {
        localStorage.removeItem('cgms_citizen_profile');
      }
    }

    // 2. Direct deep-link routing: /t/<token> or /track/<token>
    const path = window.location.pathname;
    const match = path.match(/^\/(?:t|track)\/([^/]+)/);
    if (match && match[1]) {
      setTrackedToken(match[1]);
      setCurrentTab('track');
    }
  }, []);

  const handleAuthSuccess = (citizenData) => {
    setCitizen(citizenData);
  };

  const handleLogout = () => {
    localStorage.removeItem('cgms_citizen_access_token');
    localStorage.removeItem('cgms_citizen_refresh_token');
    localStorage.removeItem('cgms_citizen_profile');
    setCitizen(null);
  };

  const handleNavigateToTrack = (token) => {
    setTrackedToken(token);
    setCurrentTab('track');
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F8F7F4]">
      <Header
        currentTab={currentTab}
        setCurrentTab={setCurrentTab}
        citizen={citizen}
        onOpenAuth={() => setAuthModalOpen(true)}
        onLogout={handleLogout}
      />

      <main className="grow">
        {currentTab === 'submit' ? (
          <SubmitGrievance
            onNavigateToTrack={handleNavigateToTrack}
            citizen={citizen}
            onOpenAuth={() => setAuthModalOpen(true)}
          />
        ) : (
          <TrackGrievance initialToken={trackedToken} />
        )}
      </main>

      <footer className="bg-white border-t border-[#D5D0C7] py-6 text-center text-xs text-slate-500">
        <div className="max-w-6xl mx-auto px-4">
          <p className="font-semibold text-slate-700 mb-1">
            Budhanilkantha Municipality • Citizen Grievance Management System
          </p>
          <p>
            Official Public Service Delivery Platform under Nepal Municipal Governance Standards.
          </p>
        </div>
      </footer>

      <AuthModal
        isOpen={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onAuthSuccess={handleAuthSuccess}
      />
    </div>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <CitizenApp />
    </I18nProvider>
  );
}
