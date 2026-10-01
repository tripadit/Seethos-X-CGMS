import React from 'react';
import apiClient from '../api';
import {
  ShieldCheck,
  Building2,
  FileDown,
  LogOut,
  Layers,
  Settings,
  BellRing
} from 'lucide-react';
import nepalEmblem from '../assets/nepal-emblem.svg';
import municipalLogo from '../assets/budhanilkantha-logo.png';

export default function Navbar({ user, activeTab, setActiveTab, onLogout }) {
  const isSuperAdmin = user.role === 'SUPER_ADMIN';
  const [whatsappEnabled, setWhatsappEnabled] = React.useState(false);
  const [configStatus, setConfigStatus] = React.useState(null);
  const [smsUsage, setSmsUsage] = React.useState(null);

  React.useEffect(() => {
    apiClient.get('/config-status/')
      .then(res => {
        if (res.data) {
          setConfigStatus(res.data);
        }
      })
      .catch(() => {});

    if (isSuperAdmin) {
      apiClient.get('/notifications/sms/usage/')
        .then(res => {
          if (res.data) {
            setSmsUsage(res.data);
          }
        })
        .catch(() => {});
    }
  }, [isSuperAdmin]);

  const handleExportPDF = async () => {
    try {
      const res = await apiClient.get('/reports/export/pdf/', { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `CGMS_Report_${new Date().toISOString().slice(0, 10)}.pdf`);
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (e) {
      alert('Failed to download PDF report.');
    }
  };

  const handleExportExcel = async () => {
    try {
      const res = await apiClient.get('/reports/export/excel/', { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
      }));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `CGMS_Data_${new Date().toISOString().slice(0, 10)}.xlsx`);
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (e) {
      alert('Failed to download Excel report.');
    }
  };

  return (
    <header className="bg-[#14273E] text-white border-b border-[#2C3E50] shadow-md">
      {/* Top Civic Strip */}
      <div className="bg-[#0B1726] border-b border-[#1E3A5F]/60 text-xs text-[#94A3B8]">
        <div className="max-w-7xl mx-auto px-3 sm:px-4 py-1.5 flex items-center justify-between min-w-0">
          <div className="flex items-center space-x-2 min-w-0">
            <span className="inline-block w-2 h-2 rounded-full bg-[#10B981] animate-pulse shrink-0"></span>
            <span className="font-medium tracking-wide text-[10px] sm:text-xs truncate">
              नेपाल सरकार • बागमती प्रदेश • बूढानीलकण्ठ नगर कार्यपालिका (Staff & Administrative Portal)
            </span>
          </div>
        </div>
      </div>

      {/* Main Header: Two Logos on Two Sides, Title Centered in Middle */}
      <div className="max-w-7xl mx-auto px-3 sm:px-4 py-2.5 sm:py-4">
        <div className="flex items-center justify-between gap-2 sm:gap-4 md:gap-6">
          {/* Left Logo: Government of Nepal Emblem */}
          <div className="flex items-center justify-start shrink-0 w-11 sm:w-16 md:w-24">
            <img
              src={nepalEmblem}
              alt="नेपाल सरकार निशान छाप (Government of Nepal Emblem)"
              className="h-10 sm:h-14 md:h-16 w-auto object-contain drop-shadow hover:scale-105 transition-transform"
            />
          </div>

          {/* Center: Justified & Centered Municipality & Operations Title */}
          <div className="flex-1 text-center px-1 sm:px-4 min-w-0">
            <div className="text-[10px] sm:text-xs md:text-sm font-semibold tracking-wider text-red-300 uppercase truncate">
              नगर कार्यपालिकाको कार्यालय • काठमाडौं, नेपाल
            </div>
            <h1 className="text-base sm:text-2xl md:text-3xl font-serif-civic font-bold text-white tracking-tight leading-tight mt-0.5">
              Budhanilkantha Municipality
            </h1>
            <div className="text-[11px] sm:text-sm font-medium text-amber-300/90 mt-0.5 line-clamp-1 sm:line-clamp-none">
              बूढानीलकण्ठ नगरपालिका • नागरिक गुनासो व्यवस्थापन प्रणाली (CGMS)
            </div>
            <div className="hidden sm:inline-block text-[11px] text-slate-300 bg-[#0F1D2F]/90 px-3 py-0.5 rounded-full border border-[#233549] mt-1">
              Municipal Operations & Administrative Control Panel
            </div>
          </div>

          {/* Right Logo: Budhanilkantha Municipality Logo */}
          <div className="flex items-center justify-end shrink-0 w-11 sm:w-16 md:w-24">
            <img
              src={municipalLogo}
              alt="बूढानीलकण्ठ नगरपालिका लोगो (Budhanilkantha Municipality Logo)"
              className="h-10 sm:h-14 md:h-16 w-auto object-contain drop-shadow hover:scale-105 transition-transform"
            />
          </div>
        </div>
      </div>

      {/* Staff Actions & Profile Bar */}
      <div className="bg-[#0F1D2F] border-t border-[#1E3A5F]">
        <div className="max-w-7xl mx-auto px-4 py-2 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          {/* User Info */}
          <div className="flex items-center space-x-2.5">
            <div className="flex items-center space-x-2 bg-[#14273E] px-3 py-1.5 rounded border border-[#233549] text-xs">
              {isSuperAdmin ? (
                <ShieldCheck className="w-4 h-4 text-amber-400 shrink-0" />
              ) : (
                <Building2 className="w-4 h-4 text-blue-400 shrink-0" />
              )}
              <div>
                <div className="font-semibold text-slate-200">{user.first_name} {user.last_name}</div>
                <div className="text-[10px] text-slate-400 uppercase tracking-wider font-mono">
                  {isSuperAdmin ? 'Super Administrator' : user.department?.name || 'Department Head'}
                </div>
              </div>
            </div>

            {isSuperAdmin && smsUsage && (
              <div className="hidden sm:flex items-center">
                {smsUsage.sms_mode === 'live' ? (
                  <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-950/80 text-emerald-300 border border-emerald-500/40 shadow-xs">
                    <span className="w-2 h-2 rounded-full mr-1.5 bg-emerald-400 animate-pulse"></span>
                    SMS: LIVE — all citizens
                  </span>
                ) : smsUsage.sms_mode === 'test' ? (
                  <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-950/80 text-amber-300 border border-amber-500/40 shadow-xs">
                    <span className="w-2 h-2 rounded-full mr-1.5 bg-amber-400"></span>
                    SMS: TEST — only {smsUsage.allowlist_count || 0} allowlisted numbers receive SMS
                  </span>
                ) : (
                  <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-800 text-slate-300 border border-slate-600 shadow-xs">
                    <span className="w-2 h-2 rounded-full mr-1.5 bg-slate-400"></span>
                    SMS: MOCK — no messages sent
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Action Buttons (Reports & Sign Out) */}
          <div className="flex items-center space-x-2">
            {isSuperAdmin && (
              <div className="flex items-center space-x-1.5">
                <button
                  onClick={handleExportPDF}
                  title="Download Municipal PDF Audit Report"
                  className="flex items-center space-x-1 px-2.5 py-1.5 bg-[#1E3A5F] hover:bg-[#2A4D7A] text-white text-xs font-medium rounded transition-colors border border-[#334E68]"
                >
                  <FileDown className="w-3.5 h-3.5 text-red-300" />
                  <span>PDF</span>
                </button>
                <button
                  onClick={handleExportExcel}
                  title="Download Municipal Excel Workbook"
                  className="flex items-center space-x-1 px-2.5 py-1.5 bg-[#1E3A5F] hover:bg-[#2A4D7A] text-white text-xs font-medium rounded transition-colors border border-[#334E68]"
                >
                  <FileDown className="w-3.5 h-3.5 text-emerald-300" />
                  <span>Excel</span>
                </button>
              </div>
            )}

            <button
              onClick={onLogout}
              title="Sign Out"
              className="flex items-center space-x-1.5 px-3 py-1.5 text-xs text-slate-300 hover:text-red-400 transition-colors bg-[#14273E] rounded border border-[#233549]"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </div>
      </div>

      {/* Navigation Sub-bar */}
      <div className="bg-[#0D1A2A] border-t border-[#1C2C3E]">
        <div className="max-w-7xl mx-auto px-3 sm:px-4 flex space-x-1.5 overflow-x-auto py-1.5 scrollbar-thin">
          {isSuperAdmin ? (
            <>
              <button
                onClick={() => setActiveTab('complaints')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === 'complaints'
                    ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                All Grievances
              </button>
              <button
                onClick={() => setActiveTab('departments')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === 'departments'
                    ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Departments & Contacts
              </button>
              <button
                onClick={() => setActiveTab('categories')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === 'categories'
                    ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Categories & SLA Rules
              </button>
              <button
                onClick={() => setActiveTab('notifications')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === 'notifications'
                    ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Notification Logs
              </button>
              <button
                onClick={() => setActiveTab('audit_logs')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === 'audit_logs'
                    ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                System Audit Logs
              </button>
              <button
                onClick={() => setActiveTab('partner_keys')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === 'partner_keys'
                    ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Partner API Keys
              </button>
              {whatsappEnabled && (
                <button
                  onClick={() => setActiveTab('unmatched')}
                  className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                    activeTab === 'unmatched'
                      ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  Unmatched WhatsApp Replies
                </button>
              )}
            </>
          ) : (
            <>
              <button
                onClick={() => setActiveTab('dept_complaints')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === 'dept_complaints'
                    ? 'bg-[#1E3A5F] text-white font-semibold shadow-sm border border-[#3B82F6]/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Assigned Grievances
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
