import React from 'react';
import apiClient from '../api';
import {
  Landmark,
  ShieldCheck,
  Building2,
  FileDown,
  LogOut,
  Layers,
  Settings,
  BellRing
} from 'lucide-react';

export default function Navbar({ user, activeTab, setActiveTab, onLogout }) {
  const isSuperAdmin = user.role === 'SUPER_ADMIN';
  const [whatsappEnabled, setWhatsappEnabled] = React.useState(false);

  React.useEffect(() => {
    apiClient.get('/config-status/')
      .then(res => {
        if (res.data && res.data.whatsapp_enabled) {
          setWhatsappEnabled(true);
        }
      })
      .catch(() => {});
  }, []);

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
    <header className="bg-[#14273E] text-white border-b border-[#2C3E50]">
      {/* Top Banner */}
      <div className="max-w-7xl mx-auto px-4 py-3 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
        {/* Brand */}
        <div className="flex items-center space-x-3">
          <div className="w-10 h-10 rounded bg-[#1E3A5F] border border-[#334E68] flex items-center justify-center shrink-0">
            <Landmark className="w-6 h-6 text-slate-100" />
          </div>
          <div>
            <div className="text-base font-serif-civic font-bold leading-tight">
              Budhanilkantha Municipality
            </div>
            <div className="text-xs text-slate-400">
              Citizen Grievance Management System (CGMS) Operations
            </div>
          </div>
        </div>

        {/* User Info & Actions */}
        <div className="flex items-center space-x-3">
          <div className="flex items-center space-x-2 bg-[#0F1D2F] px-3 py-1.5 rounded border border-[#233549] text-xs">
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

          {/* Export Dropdown / Buttons (Super Admin) */}
          {isSuperAdmin && (
            <div className="flex items-center space-x-1.5">
              <button
                onClick={handleExportPDF}
                title="Download Municipal PDF Audit Report"
                className="flex items-center space-x-1 px-2.5 py-1.5 bg-[#1E3A5F] hover:bg-[#2A4D7A] text-white text-xs font-medium rounded transition-colors"
              >
                <FileDown className="w-3.5 h-3.5 text-red-300" />
                <span>PDF</span>
              </button>
              <button
                onClick={handleExportExcel}
                title="Download Municipal Excel Workbook"
                className="flex items-center space-x-1 px-2.5 py-1.5 bg-[#1E3A5F] hover:bg-[#2A4D7A] text-white text-xs font-medium rounded transition-colors"
              >
                <FileDown className="w-3.5 h-3.5 text-emerald-300" />
                <span>Excel</span>
              </button>
            </div>
          )}

          <button
            onClick={onLogout}
            title="Sign Out"
            className="p-2 text-slate-400 hover:text-red-400 transition-colors bg-[#0F1D2F] rounded border border-[#233549]"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Navigation Sub-bar */}
      <div className="bg-[#0D1A2A] border-t border-[#1C2C3E]">
        <div className="max-w-7xl mx-auto px-4 flex space-x-1 overflow-x-auto py-1">
          {isSuperAdmin ? (
            <>
              <button
                onClick={() => setActiveTab('complaints')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  activeTab === 'complaints'
                    ? 'bg-[#1E3A5F] text-white font-semibold'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                All Grievances
              </button>
              <button
                onClick={() => setActiveTab('departments')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  activeTab === 'departments'
                    ? 'bg-[#1E3A5F] text-white font-semibold'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Departments & Contacts
              </button>
              <button
                onClick={() => setActiveTab('categories')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  activeTab === 'categories'
                    ? 'bg-[#1E3A5F] text-white font-semibold'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Categories & SLA Rules
              </button>
              <button
                onClick={() => setActiveTab('notifications')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  activeTab === 'notifications'
                    ? 'bg-[#1E3A5F] text-white font-semibold'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Notification Logs
              </button>
              <button
                onClick={() => setActiveTab('audit_logs')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  activeTab === 'audit_logs'
                    ? 'bg-[#1E3A5F] text-white font-semibold'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                System Audit Logs
              </button>
              <button
                onClick={() => setActiveTab('partner_keys')}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                  activeTab === 'partner_keys'
                    ? 'bg-[#1E3A5F] text-white font-semibold'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Partner API Keys
              </button>
              {whatsappEnabled && (
                <button
                  onClick={() => setActiveTab('unmatched')}
                  className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap ${
                    activeTab === 'unmatched'
                      ? 'bg-[#1E3A5F] text-white font-semibold'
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
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors ${
                  activeTab === 'dept_complaints'
                    ? 'bg-[#1E3A5F] text-white font-semibold'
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
