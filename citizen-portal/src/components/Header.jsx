import React from 'react';
import { useI18n } from '../i18n';
import { Landmark, User, Globe, LogOut, CheckCircle2 } from 'lucide-react';

export default function Header({ currentTab, setCurrentTab, citizen, onOpenAuth, onLogout }) {
  const { lang, toggleLang, t } = useI18n();

  return (
    <header className="bg-[#14273E] text-white border-b border-[#2C3E50]">
      {/* Top Civic Identity Strip */}
      <div className="max-w-6xl mx-auto px-4 py-2 flex items-center justify-between text-xs text-[#94A3B8] border-b border-[#1E3A5F]">
        <div className="flex items-center space-x-2">
          <span className="inline-block w-2 h-2 rounded-full bg-[#10B981]"></span>
          <span>Government of Nepal • Bagmati Province • Municipal Authority</span>
        </div>
        <div className="flex items-center space-x-4">
          <button
            onClick={toggleLang}
            className="flex items-center space-x-1.5 px-2 py-0.5 rounded border border-[#334E68] hover:bg-[#1E3A5F] text-slate-200 transition-colors"
          >
            <Globe className="w-3.5 h-3.5 text-[#38BDF8]" />
            <span className="font-semibold">{lang === 'en' ? 'नेपाली' : 'English'}</span>
          </button>
        </div>
      </div>

      {/* Main Header */}
      <div className="max-w-6xl mx-auto px-4 py-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="flex items-center space-x-3.5">
          <div className="w-12 h-12 rounded bg-[#1E3A5F] border border-[#334E68] flex items-center justify-center shrink-0">
            <Landmark className="w-7 h-7 text-[#E2E8F0]" />
          </div>
          <div>
            <h1 className="text-xl md:text-2xl font-serif-civic font-bold text-white tracking-tight">
              {t('portal_title')}
            </h1>
            <p className="text-xs md:text-sm text-[#94A3B8]">
              {t('portal_subtitle')}
            </p>
          </div>
        </div>

        {/* Action Controls & Navigation */}
        <div className="flex items-center space-x-3">
          <nav className="flex bg-[#0F1D2F] p-1 rounded-md border border-[#233549]">
            <button
              onClick={() => setCurrentTab('submit')}
              className={`px-4 py-2 text-sm font-medium rounded transition-all ${
                currentTab === 'submit'
                  ? 'bg-[#1E3A5F] text-white shadow-sm'
                  : 'text-[#94A3B8] hover:text-white'
              }`}
            >
              {t('nav_submit')}
            </button>
            <button
              onClick={() => setCurrentTab('track')}
              className={`px-4 py-2 text-sm font-medium rounded transition-all ${
                currentTab === 'track'
                  ? 'bg-[#1E3A5F] text-white shadow-sm'
                  : 'text-[#94A3B8] hover:text-white'
              }`}
            >
              {t('nav_track')}
            </button>
          </nav>

          {citizen ? (
            <div className="flex items-center space-x-2 bg-[#0F1D2F] px-3 py-1.5 rounded border border-[#233549]">
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              <div className="text-left text-xs">
                <div className="font-semibold text-slate-200">{citizen.full_name || 'Citizen'}</div>
                <div className="text-[#94A3B8]">{citizen.phone}</div>
              </div>
              <button
                onClick={onLogout}
                title={t('nav_logout')}
                className="p-1.5 text-slate-400 hover:text-red-400 transition-colors ml-1"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <button
              onClick={onOpenAuth}
              className="flex items-center space-x-1.5 px-3.5 py-2 text-sm font-medium rounded bg-[#1F5E39] hover:bg-[#184E2E] text-white shadow-sm transition-colors"
            >
              <User className="w-4 h-4" />
              <span>{t('nav_login')}</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
