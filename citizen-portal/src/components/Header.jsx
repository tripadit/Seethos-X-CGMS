import React from 'react';
import { useI18n } from '../i18n';
import { User, Globe, LogOut, CheckCircle2, FileText, Search } from 'lucide-react';
import nepalEmblem from '../assets/nepal-emblem.svg';
import municipalLogo from '../assets/budhanilkantha-logo.png';

export default function Header({ currentTab, setCurrentTab, citizen, onOpenAuth, onLogout }) {
  const { lang, toggleLang, t } = useI18n();

  return (
    <header className="bg-[#14273E] text-white border-b border-[#2C3E50] shadow-md">
      {/* Top Civic Identity Strip */}
      <div className="bg-[#0B1726] border-b border-[#1E3A5F]/60 text-xs text-[#94A3B8]">
        <div className="max-w-6xl mx-auto px-3 sm:px-4 py-1.5 flex items-center justify-between gap-2">
          <div className="flex items-center space-x-2 min-w-0 pr-2">
            <span className="inline-block w-2 h-2 rounded-full bg-[#10B981] animate-pulse shrink-0"></span>
            <span className="font-medium tracking-wide text-[10px] sm:text-xs truncate">
              {lang === 'ne'
                ? 'नेपाल सरकार • बागमती प्रदेश • बूढानीलकण्ठ नगर कार्यपालिका'
                : 'Government of Nepal • Bagmati Province • Budhanilkantha Municipality'}
            </span>
          </div>
          <div className="flex items-center space-x-2 shrink-0">
            <button
              onClick={toggleLang}
              className="flex items-center space-x-1 sm:space-x-1.5 px-2 py-0.5 rounded border border-[#334E68] hover:bg-[#1E3A5F] text-slate-200 transition-colors text-[11px] sm:text-xs"
              title="Change Language / भाषा परिवर्तन गर्नुहोस्"
            >
              <Globe className="w-3.5 h-3.5 text-[#38BDF8]" />
              <span className="font-semibold">{lang === 'en' ? 'नेपाली' : 'English'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Header: Two Logos on Two Sides, Title in Center (Justified) */}
      <div className="max-w-6xl mx-auto px-3 sm:px-4 py-3 sm:py-4 md:py-5">
        <div className="flex items-center justify-between gap-2 sm:gap-3 md:gap-6">
          {/* Left Logo: Government of Nepal Emblem */}
          <div className="flex items-center justify-start shrink-0 w-11 sm:w-16 md:w-24">
            <img
              src={nepalEmblem}
              alt="नेपाल सरकार निशान छाप (Government of Nepal Emblem)"
              className="h-10 sm:h-14 md:h-20 w-auto object-contain drop-shadow hover:scale-105 transition-transform"
            />
          </div>

          {/* Center: Justified & Centered Title Block */}
          <div className="flex-1 text-center px-1 sm:px-4 min-w-0">
            <div className="text-[9px] sm:text-xs md:text-sm font-semibold tracking-wider text-red-300 uppercase truncate">
              {lang === 'ne' ? 'नगर कार्यपालिकाको कार्यालय • काठमाडौं' : 'Office of the Municipal Executive • Kathmandu'}
            </div>
            <h1 className="text-base sm:text-2xl md:text-3xl font-serif-civic font-bold text-white tracking-tight leading-tight mt-0.5">
              {t('portal_title')}
            </h1>
            <div className="text-[11px] sm:text-sm md:text-base font-medium text-amber-300/90 mt-0.5">
              {t('portal_subtitle')}
            </div>
            <div className="hidden sm:inline-block text-[11px] text-slate-300 bg-[#0F1D2F]/90 px-3 py-0.5 rounded-full border border-[#233549] mt-1.5">
              {lang === 'ne' ? 'नागरिक गुनासो तथा सुझाव व्यवस्थापन प्रणाली' : 'Citizen Grievance Management System (CGMS)'}
            </div>
          </div>

          {/* Right Logo: Budhanilkantha Municipality Logo */}
          <div className="flex items-center justify-end shrink-0 w-11 sm:w-16 md:w-24">
            <img
              src={municipalLogo}
              alt="बूढानीलकण्ठ नगरपालिका लोगो (Budhanilkantha Municipality Logo)"
              className="h-10 sm:h-14 md:h-20 w-auto object-contain drop-shadow hover:scale-105 transition-transform"
            />
          </div>
        </div>
      </div>

      {/* Navigation Sub-bar with Action Controls */}
      <div className="bg-[#0F1D2F] border-t border-[#1E3A5F]">
        <div className="max-w-6xl mx-auto px-3 sm:px-4 py-2 flex items-center justify-between gap-1.5 sm:gap-2">
          {/* Navigation Tabs */}
          <nav className="flex space-x-1 sm:space-x-2 shrink-0">
            <button
              onClick={() => setCurrentTab('submit')}
              className={`flex items-center space-x-1 sm:space-x-1.5 px-2.5 sm:px-3.5 py-1.5 text-xs sm:text-sm font-medium rounded-md transition-all ${
                currentTab === 'submit'
                  ? 'bg-[#1E3A5F] text-white shadow-sm border border-[#3B82F6]/50'
                  : 'text-[#94A3B8] hover:text-white hover:bg-[#152538]'
              }`}
            >
              <FileText className="w-3.5 h-3.5 sm:w-4 sm:h-4 text-blue-400" />
              <span>{t('nav_submit')}</span>
            </button>
            <button
              onClick={() => setCurrentTab('track')}
              className={`flex items-center space-x-1 sm:space-x-1.5 px-2.5 sm:px-3.5 py-1.5 text-xs sm:text-sm font-medium rounded-md transition-all ${
                currentTab === 'track'
                  ? 'bg-[#1E3A5F] text-white shadow-sm border border-[#3B82F6]/50'
                  : 'text-[#94A3B8] hover:text-white hover:bg-[#152538]'
              }`}
            >
              <Search className="w-3.5 h-3.5 sm:w-4 sm:h-4 text-amber-400" />
              <span>{t('nav_track')}</span>
            </button>
          </nav>

          {/* Citizen Auth Info / Login Button */}
          <div className="flex items-center min-w-0">
            {citizen ? (
              <div className="flex items-center space-x-1.5 sm:space-x-2 bg-[#14273E] px-2 sm:px-3 py-1 rounded border border-[#233549] max-w-[150px] sm:max-w-none">
                <CheckCircle2 className="w-3.5 h-3.5 sm:w-4 sm:h-4 text-emerald-400 shrink-0" />
                <div className="text-left text-xs min-w-0">
                  <div className="font-semibold text-slate-200 truncate max-w-[85px] sm:max-w-none">
                    {citizen.full_name || 'Citizen'}
                  </div>
                  <div className="text-[10px] sm:text-[11px] text-[#94A3B8] font-mono truncate">{citizen.phone}</div>
                </div>
                <button
                  onClick={onLogout}
                  title={t('nav_logout')}
                  className="p-1 text-slate-400 hover:text-red-400 transition-colors ml-0.5 sm:ml-1 shrink-0"
                >
                  <LogOut className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
                </button>
              </div>
            ) : (
              <button
                onClick={onOpenAuth}
                className="flex items-center space-x-1 sm:space-x-1.5 px-2.5 sm:px-3.5 py-1.5 text-xs sm:text-sm font-medium rounded-md bg-[#1F5E39] hover:bg-[#184E2E] text-white shadow-sm transition-colors border border-emerald-600/50 shrink-0"
              >
                <User className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
                <span>{t('nav_login')}</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
