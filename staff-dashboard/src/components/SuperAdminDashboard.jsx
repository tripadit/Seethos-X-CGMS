import React, { useState, useEffect } from 'react';
import apiClient from '../api';
import {
  ShieldAlert,
  Search,
  Filter,
  RefreshCw,
  Building2,
  PhoneCall,
  History,
  CheckCircle2,
  Clock,
  ArrowRightLeft,
  X,
  FileCheck2,
  AlertTriangle,
  Send,
  Layers,
  Key,
  Copy,
  Lock,
  KeyRound,
  UserCheck,
  UserX
} from 'lucide-react';

export default function SuperAdminDashboard({ activeSubTab }) {
  // Master Lists
  const [complaints, setComplaints] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [categories, setCategories] = useState([]);
  const [wards, setWards] = useState([]);
  const [notificationLogs, setNotificationLogs] = useState([]);
  const [smsCreditInfo, setSmsCreditInfo] = useState(null);
  const [whatsappHealth, setWhatsappHealth] = useState(null);
  const [whatsappEnabled, setWhatsappEnabled] = useState(false);
  const [refreshingHealth, setRefreshingHealth] = useState(false);
  const [loading, setLoading] = useState(false);
  const [wardsArePlaceholder, setWardsArePlaceholder] = useState(false);

  // Unmatched WhatsApp Replies State
  const [unmatchedReplies, setUnmatchedReplies] = useState([]);
  const [unmatchedStatusFilter, setUnmatchedStatusFilter] = useState('PENDING');
  const [unmatchedLoading, setUnmatchedLoading] = useState(false);
  const [assignModalOpen, setAssignModalOpen] = useState(false);
  const [selectedUnmatched, setSelectedUnmatched] = useState(null);
  const [assignComplaintId, setAssignComplaintId] = useState('');
  const [assigning, setAssigning] = useState(false);

  // Audit Logs State
  const [auditLogs, setAuditLogs] = useState([]);
  const [auditLoading, setAuditLoading] = useState(false);

  // Partner API Keys State
  const [partnerKeys, setPartnerKeys] = useState([]);
  const [partnerLoading, setPartnerLoading] = useState(false);
  const [newKeyModalOpen, setNewKeyModalOpen] = useState(false);
  const [newKeyName, setNewKeyName] = useState('');
  const [createdKeyResult, setCreatedKeyResult] = useState(null);
  const [creatingKey, setCreatingKey] = useState(false);

  // Department Actions State (Override, Reset Password)
  const [overrideModalOpen, setOverrideModalOpen] = useState(false);
  const [overrideDept, setOverrideDept] = useState(null);
  const [overrideHeadName, setOverrideHeadName] = useState('');
  const [overrideHeadNameEn, setOverrideHeadNameEn] = useState('');
  const [overrideDesignation, setOverrideDesignation] = useState('');
  const [overrideDesignationEn, setOverrideDesignationEn] = useState('');
  const [overridePhone, setOverridePhone] = useState('');
  const [overrideEmail, setOverrideEmail] = useState('');
  const [overrideReason, setOverrideReason] = useState('');
  const [overrideResetPassword, setOverrideResetPassword] = useState(true);
  const [overrideLoading, setOverrideLoading] = useState(false);

  const [tempPasswordModalOpen, setTempPasswordModalOpen] = useState(false);
  const [tempPasswordInfo, setTempPasswordInfo] = useState(null);

  const fetchWhatsAppHealth = async () => {
    try {
      const res = await apiClient.get('/notifications/whatsapp/health/');
      setWhatsappHealth(res.data);
    } catch (err) {
      console.error('WhatsApp health check unavailable:', err);
    }
  };

  const handleRefreshHealth = async () => {
    setRefreshingHealth(true);
    try {
      const res = await apiClient.post('/notifications/whatsapp/health/');
      setWhatsappHealth(res.data.health || res.data);
      alert('WhatsApp Business API health status refreshed.');
    } catch (err) {
      alert('Failed to refresh WhatsApp health: ' + (err.response?.data?.error || err.message));
    } finally {
      setRefreshingHealth(false);
    }
  };

  const [configStatus, setConfigStatus] = useState(null);
  const [smsUsage, setSmsUsage] = useState(null);

  const fetchConfigStatus = async () => {
    try {
      const res = await apiClient.get('/config-status/');
      if (res.data) {
        setConfigStatus(res.data);
        if (res.data.wards_are_placeholder) {
          setWardsArePlaceholder(true);
        }
        if (res.data.whatsapp_enabled) {
          setWhatsappEnabled(true);
          fetchWhatsAppHealth();
        }
      }
    } catch (err) {
      console.error('Failed to load config status:', err);
    }
  };

  const fetchSmsUsage = async () => {
    try {
      const res = await apiClient.get('/notifications/sms/usage/');
      if (res.data) {
        setSmsUsage(res.data);
      }
    } catch (err) {
      console.error('Failed to load SMS usage metrics:', err);
    }
  };

  useEffect(() => {
    fetchNotificationLogs();
    fetchConfigStatus();
    fetchSmsUsage();
  }, []);

  // Filters for Complaints
  const [statusFilter, setStatusFilter] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [needsAssignmentFilter, setNeedsAssignmentFilter] = useState('');
  const [overdueFilter, setOverdueFilter] = useState('');
  const [wardFilter, setWardFilter] = useState('');
  const [manualReviewFilter, setManualReviewFilter] = useState('');
  const [breachedFilter, setBreachedFilter] = useState('');
  const [searchTerm, setSearchTerm] = useState('');

  // Reassignment Modal State
  const [reassignModalOpen, setReassignModalOpen] = useState(false);
  const [targetComplaint, setTargetComplaint] = useState(null);
  const [toDeptId, setToDeptId] = useState('');
  const [reassignReason, setReassignReason] = useState('');
  const [reassigning, setReassigning] = useState(false);

  // Department Phone Change Modal State
  const [phoneChangeModalOpen, setPhoneChangeModalOpen] = useState(false);
  const [selectedDept, setSelectedDept] = useState(null);
  const [newPhoneNumber, setNewPhoneNumber] = useState('');
  const [confirmationCode, setConfirmationCode] = useState('');
  const [phoneStep, setPhoneStep] = useState('request'); // 'request' | 'confirm'
  const [phoneActionLoading, setPhoneActionLoading] = useState(false);

  // Contact History Modal State
  const [historyModalOpen, setHistoryModalOpen] = useState(false);
  const [deptHistory, setDeptHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  // Category Edit Modal State
  const [editCategoryModalOpen, setEditCategoryModalOpen] = useState(false);
  const [editingCategory, setEditingCategory] = useState(null);
  const [catSlaHours, setCatSlaHours] = useState(48);
  const [catReplySlaHours, setCatReplySlaHours] = useState(24);
  const [catPriority, setCatPriority] = useState('MEDIUM');
  const [catDefaultDept, setCatDefaultDept] = useState('');

  const fetchAllData = async () => {
    setLoading(true);
    try {
      const [compRes, deptRes, catRes, wardRes] = await Promise.all([
        apiClient.get('/grievances/', {
          params: {
            status: statusFilter,
            department: deptFilter,
            category: categoryFilter,
            needs_assignment: needsAssignmentFilter,
            overdue: overdueFilter,
            ward: wardFilter,
            manual_review: manualReviewFilter,
            breached: breachedFilter,
            search: searchTerm,
          }
        }),
        apiClient.get('/departments/'),
        apiClient.get('/categories/'),
        apiClient.get('/wards/'),
      ]);
      setComplaints(compRes.data.results || compRes.data);
      setDepartments(deptRes.data.results || deptRes.data);
      setCategories(catRes.data.results || catRes.data);
      setWards(wardRes.data.results || wardRes.data);
      fetchConfigStatus();
      fetchSmsUsage();
    } catch (e) {
      console.error('Error fetching admin data:', e);
    } finally {
      setLoading(false);
    }
  };

  const fetchNotificationLogs = async () => {
    try {
      const [logsRes, creditRes] = await Promise.all([
        apiClient.get('/notifications/logs/'),
        apiClient.get('/notifications/sms/credits/').catch(err => ({ data: { credits_available: null, mock: true, display_text: 'Mock mode' } }))
      ]);
      setNotificationLogs(logsRes.data.results || logsRes.data);
      if (creditRes && creditRes.data) {
        setSmsCreditInfo(creditRes.data);
      }
    } catch (e) {
      console.error('Failed to load notification logs or SMS credits:', e);
    }
  };

  const fetchAuditLogs = async () => {
    setAuditLoading(true);
    try {
      const res = await apiClient.get('/audit-logs/');
      setAuditLogs(res.data.results || res.data);
    } catch (e) {
      console.error('Failed to fetch audit logs:', e);
    } finally {
      setAuditLoading(false);
    }
  };

  const fetchPartnerKeys = async () => {
    setPartnerLoading(true);
    try {
      const res = await apiClient.get('/partner-keys/');
      setPartnerKeys(res.data.results || res.data);
    } catch (e) {
      console.error('Failed to fetch partner keys:', e);
    } finally {
      setPartnerLoading(false);
    }
  };

  const handleCreatePartnerKey = async (e) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    setCreatingKey(true);
    try {
      const res = await apiClient.post('/partner-keys/', { name: newKeyName.trim() });
      setCreatedKeyResult(res.data);
      setNewKeyName('');
      fetchPartnerKeys();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to create partner API key.');
    } finally {
      setCreatingKey(false);
    }
  };

  const handleRevokePartnerKey = async (keyId) => {
    if (!confirm('Are you sure you want to revoke and delete this Partner API Key? All mobile app calls using this key will immediately fail.')) return;
    try {
      await apiClient.delete(`/partner-keys/${keyId}/`);
      alert('Partner API Key revoked.');
      fetchPartnerKeys();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to revoke API key.');
    }
  };

  const handleToggleDepartmentActive = async (dept) => {
    const actionText = dept.is_active ? 'deactivate' : 'activate';
    if (!confirm(`Are you sure you want to ${actionText} ${dept.name}?`)) return;
    try {
      await apiClient.post(`/departments/${dept.id}/toggle_active/`);
      alert(`Department successfully ${dept.is_active ? 'deactivated' : 'activated'}.`);
      fetchAllData();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to toggle department status.');
    }
  };

  const handleResetDepartmentPassword = async (dept) => {
    if (!confirm(`Reset password for ${dept.name} department head? This will invalidate their current password.`)) return;
    try {
      const res = await apiClient.post(`/departments/${dept.id}/reset_password/`);
      setTempPasswordInfo(res.data);
      setTempPasswordModalOpen(true);
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to reset password.');
    }
  };

  const handleOverrideContactSubmit = async (e) => {
    e.preventDefault();
    if (!overrideDept || !overridePhone.trim() || !overrideReason.trim()) return;
    setOverrideLoading(true);
    try {
      const res = await apiClient.post(`/departments/${overrideDept.id}/override_contact/`, {
        head_name: overrideHeadName.trim(),
        head_name_en: overrideHeadNameEn.trim(),
        designation: overrideDesignation.trim(),
        designation_en: overrideDesignationEn.trim(),
        phone: overridePhone.trim(),
        email: overrideEmail.trim(),
        reason: overrideReason.trim(),
        reset_password: overrideResetPassword,
      });
      alert(`Contact details for ${overrideDept.name} updated successfully.`);
      setOverrideModalOpen(false);
      if (res.data?.temp_password) {
        setTempPasswordInfo({
          username: overrideDept.code.toLowerCase().replace('_', '-'),
          temp_password: res.data.temp_password,
          temporary_password: res.data.temp_password,
          department_name: overrideDept.name,
        });
        setTempPasswordModalOpen(true);
      }
      setOverrideDept(null);
      fetchAllData();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to override contact details.');
    } finally {
      setOverrideLoading(false);
    }
  };

  const fetchUnmatchedReplies = async () => {
    setUnmatchedLoading(true);
    try {
      const res = await apiClient.get('/notifications/unmatched-replies/', {
        params: { status: unmatchedStatusFilter }
      });
      setUnmatchedReplies(res.data);
    } catch (e) {
      console.error('Failed to load unmatched WhatsApp replies:', e);
    } finally {
      setUnmatchedLoading(false);
    }
  };

  const handleAssignUnmatched = async (e) => {
    e.preventDefault();
    if (!selectedUnmatched || !assignComplaintId) return;
    setAssigning(true);
    try {
      await apiClient.post(`/notifications/unmatched-replies/${selectedUnmatched.id}/assign/`, {
        complaint_id: Number(assignComplaintId)
      });
      alert('Unmatched reply successfully assigned to complaint and dispatched to citizen.');
      setAssignModalOpen(false);
      setSelectedUnmatched(null);
      setAssignComplaintId('');
      fetchUnmatchedReplies();
      fetchAllData();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to assign unmatched reply.');
    } finally {
      setAssigning(false);
    }
  };

  useEffect(() => {
    if (activeSubTab === 'notifications') {
      fetchNotificationLogs();
    } else if (activeSubTab === 'unmatched') {
      fetchUnmatchedReplies();
      fetchAllData();
    } else if (activeSubTab === 'audit_logs') {
      fetchAuditLogs();
    } else if (activeSubTab === 'partner_keys') {
      fetchPartnerKeys();
    } else {
      fetchAllData();
    }
  }, [
    activeSubTab, statusFilter, deptFilter, categoryFilter, needsAssignmentFilter, overdueFilter,
    wardFilter, manualReviewFilter, breachedFilter, unmatchedStatusFilter
  ]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    fetchAllData();
  };

  // Reassignment handler
  const handleReassign = async (e) => {
    e.preventDefault();
    if (!targetComplaint || !toDeptId || !reassignReason.trim()) return;
    setReassigning(true);

    try {
      await apiClient.post(`/grievances/${targetComplaint.id}/reassign/`, {
        to_department_id: toDeptId,
        reason: reassignReason.trim(),
      });
      alert(`Grievance ${targetComplaint.token} successfully reassigned with fresh SLA clock.`);
      setReassignModalOpen(false);
      setTargetComplaint(null);
      setReassignReason('');
      fetchAllData();
    } catch (err) {
      alert(err.response?.data?.error || 'Reassignment failed.');
    } finally {
      setReassigning(false);
    }
  };

  // Phone Change Request handler
  const handleRequestPhoneChange = async (e) => {
    e.preventDefault();
    if (!selectedDept || !newPhoneNumber.trim()) return;
    setPhoneActionLoading(true);

    try {
      await apiClient.post(`/departments/${selectedDept.id}/request-phone-change/`, {
        new_phone: newPhoneNumber.trim(),
      });
      setPhoneStep('confirm');
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to initiate phone change.');
    } finally {
      setPhoneActionLoading(false);
    }
  };

  // Phone Change Confirm handler
  const handleConfirmPhoneChange = async (e) => {
    e.preventDefault();
    if (!selectedDept || !confirmationCode.trim()) return;
    setPhoneActionLoading(true);

    try {
      await apiClient.post(`/departments/${selectedDept.id}/confirm-phone-change/`, {
        code: confirmationCode.trim(),
      });
      alert(`Department contact phone confirmed and updated to ${newPhoneNumber}.`);
      setPhoneChangeModalOpen(false);
      setSelectedDept(null);
      setNewPhoneNumber('');
      setConfirmationCode('');
      setPhoneStep('request');
      fetchAllData();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to verify confirmation code.');
    } finally {
      setPhoneActionLoading(false);
    }
  };

  // View Audit History handler
  const handleViewHistory = async (dept) => {
    setSelectedDept(dept);
    setHistoryLoading(true);
    setHistoryModalOpen(true);
    try {
      const res = await apiClient.get(`/departments/${dept.id}/contact-history/`);
      setDeptHistory(res.data);
    } catch (err) {
      alert('Failed to load contact history.');
    } finally {
      setHistoryLoading(false);
    }
  };

  // Category Edit handler
  const handleSaveCategory = async (e) => {
    e.preventDefault();
    if (!editingCategory) return;

    try {
      await apiClient.patch(`/categories/${editingCategory.id}/`, {
        default_department: catDefaultDept || null,
        default_priority: catPriority,
        default_sla_hours: catSlaHours,
        default_reply_sla_hours: catReplySlaHours,
      });
      alert('Category SLA configuration saved.');
      setEditCategoryModalOpen(false);
      fetchAllData();
    } catch (err) {
      alert('Failed to update category.');
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-3 sm:px-4 py-4 sm:py-8">
      {/* Placeholder Ward Boundaries Notice Banner */}
      {wardsArePlaceholder && (
        <div className="mb-6 p-4 bg-amber-50 border border-amber-300 rounded-lg flex items-start space-x-3 text-amber-900 shadow-xs">
          <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
          <div className="text-xs space-y-1">
            <div className="font-bold flex items-center gap-2">
              <span>NOTICE: Placeholder Ward Boundaries Active</span>
              <span className="bg-amber-200 text-amber-900 text-[10px] px-2 py-0.5 rounded font-mono font-bold">WARDS_ARE_PLACEHOLDER = TRUE</span>
            </div>
            <p className="text-amber-800">
              The currently active ward boundaries in the database are placeholder bounding boxes, not official Budhanilkantha Municipality survey boundaries. GPS point-in-polygon routing operates deterministically, but accuracy is illustrative until official survey boundaries are imported.
            </p>
            <p className="text-amber-700 font-mono text-[11px]">
              To import official survey boundaries: <span className="bg-white px-1.5 py-0.5 rounded border border-amber-200 text-slate-800">python manage.py import_ward_boundaries &lt;path_to_boundaries.geojson&gt;</span>
            </p>
          </div>
        </div>
      )}

      {/* Sparrow SMS Low Balance Alert Banner (< 500 credits) */}
      {smsCreditInfo && !smsCreditInfo.mock && typeof smsCreditInfo.credits_available === 'number' && smsCreditInfo.credits_available < 500 && (
        <div className="mb-6 p-4 bg-amber-50 border border-amber-300 rounded-lg flex items-start space-x-3 text-amber-900 shadow-xs">
          <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
          <div className="flex-1">
            <div className="font-bold text-sm text-amber-950 flex items-center justify-between">
              <span>Sparrow SMS Gateway Alert: Low Credit Balance</span>
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 bg-amber-200 text-amber-900 rounded font-bold">
                Credits: {smsCreditInfo.credits_available}
              </span>
            </div>
            <p className="mt-1 text-xs text-amber-800">
              Sparrow SMS credit balance is below 500 credits. Please recharge your SMS balance immediately to ensure citizen OTPs, status updates, and department SMS alerts continue uninterrupted.
            </p>
          </div>
        </div>
      )}

      {/* WhatsApp Health Alerts Banner (only active when WhatsApp is enabled) */}
      {whatsappEnabled && whatsappHealth && (!whatsappHealth.is_token_valid || (whatsappHealth.alerts && whatsappHealth.alerts.length > 0)) && (
        <div className="mb-6 p-4 bg-red-50 border border-red-300 rounded-lg flex items-start space-x-3 text-red-900 shadow-xs">
          <AlertTriangle className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
          <div className="flex-1">
            <div className="font-bold text-sm text-red-950 flex items-center justify-between">
              <span>WhatsApp Business Cloud API Alert</span>
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 bg-red-200 text-red-900 rounded font-bold">
                Quality: {whatsappHealth.quality_rating || 'UNKNOWN'}
              </span>
            </div>
            <div className="mt-1 text-xs space-y-1 text-red-800">
              {!whatsappHealth.is_token_valid && (
                <p>• Meta Access Token is invalid or expired (HTTP 401 / Code 190). Messages are currently falling back to SMS.</p>
              )}
              {whatsappHealth.alerts && whatsappHealth.alerts.map((alt, idx) => (
                <p key={idx}>• {alt.message || alt}</p>
              ))}
            </div>
            <div className="mt-2 text-[11px] text-red-700">
              Operator: <span className="font-semibold">{whatsappHealth.operator_name}</span> ({whatsappHealth.service_description_en})
            </div>
          </div>
          <button
            onClick={handleRefreshHealth}
            disabled={refreshingHealth}
            className="px-2.5 py-1 bg-white border border-red-300 text-red-800 text-xs font-semibold rounded hover:bg-red-50 shrink-0"
          >
            {refreshingHealth ? 'Checking...' : 'Check Status'}
          </button>
        </div>
      )}

      {/* Top Operations Header Bar: Badge & Overview */}
      <div className="mb-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 bg-white p-4 rounded-lg border border-[#D5D0C7] shadow-xs">
        <div>
          <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            Budhanilkantha Municipality CGMS Gateway
          </div>
          <h1 className="text-xl font-bold font-serif-civic text-[#14273E]">
            Super Administration & System Controls
          </h1>
        </div>
        {/* SMS Status Badge */}
        {smsUsage && (
          <div className="flex items-center">
            {smsUsage.sms_mode === 'live' ? (
              <span className="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 border border-emerald-300 shadow-xs">
                <span className="w-2.5 h-2.5 rounded-full mr-2 bg-emerald-500 animate-pulse"></span>
                SMS: LIVE — all citizens
              </span>
            ) : smsUsage.sms_mode === 'test' ? (
              <span className="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-900 border border-amber-300 shadow-xs">
                <span className="w-2.5 h-2.5 rounded-full mr-2 bg-amber-500"></span>
                SMS: TEST — only {smsUsage.allowlist_count ?? 0} allowlisted numbers receive SMS
              </span>
            ) : (
              <span className="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-semibold bg-slate-200 text-slate-800 border border-slate-300 shadow-xs">
                <span className="w-2.5 h-2.5 rounded-full mr-2 bg-slate-500"></span>
                SMS: MOCK — no messages sent
              </span>
            )}
          </div>
        )}
      </div>

      {/* SMS Usage Today Panel */}
      {smsUsage && (
        <div className="mb-6 bg-white p-4 rounded-lg border border-[#D5D0C7] shadow-xs">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 mb-4 border-b border-slate-100 gap-1">
            <div className="flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-[#14273E]"></span>
              <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wide">
                SMS Usage Today
              </h3>
            </div>
            <span className="text-[11px] text-slate-500 italic">
              Read-only. Caps are changed in .env only.
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-4">
            {/* OTPs This Hour */}
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
              <div className="flex justify-between items-center text-xs mb-1.5">
                <span className="font-medium text-slate-600">OTPs This Hour</span>
                <span className="font-bold text-slate-800 font-mono">
                  {smsUsage.otp_hourly_count || 0} / {smsUsage.otp_hourly_cap || 200}
                </span>
              </div>
              <div className="w-full bg-slate-200 rounded-full h-2 overflow-hidden">
                <div
                  className={`h-2 rounded-full transition-all duration-300 ${
                    ((smsUsage.otp_hourly_count || 0) / (smsUsage.otp_hourly_cap || 200)) >= 1
                      ? 'bg-red-600'
                      : ((smsUsage.otp_hourly_count || 0) / (smsUsage.otp_hourly_cap || 200)) >= 0.8
                      ? 'bg-amber-500'
                      : 'bg-emerald-500'
                  }`}
                  style={{
                    width: `${Math.min(100, Math.round(((smsUsage.otp_hourly_count || 0) / (smsUsage.otp_hourly_cap || 200)) * 100))}%`
                  }}
                />
              </div>
              <div className="text-[10px] text-slate-500 text-right mt-1">
                {Math.min(100, Math.round(((smsUsage.otp_hourly_count || 0) / (smsUsage.otp_hourly_cap || 200)) * 100))}% used
              </div>
            </div>

            {/* OTPs Today */}
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
              <div className="flex justify-between items-center text-xs mb-1.5">
                <span className="font-medium text-slate-600">OTPs Today</span>
                <span className="font-bold text-slate-800 font-mono">
                  {smsUsage.otp_daily_count || 0} / {smsUsage.otp_daily_cap || 1000}
                </span>
              </div>
              <div className="w-full bg-slate-200 rounded-full h-2 overflow-hidden">
                <div
                  className={`h-2 rounded-full transition-all duration-300 ${
                    ((smsUsage.otp_daily_count || 0) / (smsUsage.otp_daily_cap || 1000)) >= 1
                      ? 'bg-red-600'
                      : ((smsUsage.otp_daily_count || 0) / (smsUsage.otp_daily_cap || 1000)) >= 0.8
                      ? 'bg-amber-500'
                      : 'bg-emerald-500'
                  }`}
                  style={{
                    width: `${Math.min(100, Math.round(((smsUsage.otp_daily_count || 0) / (smsUsage.otp_daily_cap || 1000)) * 100))}%`
                  }}
                />
              </div>
              <div className="text-[10px] text-slate-500 text-right mt-1">
                {Math.min(100, Math.round(((smsUsage.otp_daily_count || 0) / (smsUsage.otp_daily_cap || 1000)) * 100))}% used
              </div>
            </div>

            {/* SMS Today */}
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200">
              <div className="flex justify-between items-center text-xs mb-1.5">
                <span className="font-medium text-slate-600">SMS Today</span>
                <span className="font-bold text-slate-800 font-mono">
                  {smsUsage.sms_daily_count || 0} / {smsUsage.sms_daily_cap || 2000}
                </span>
              </div>
              <div className="w-full bg-slate-200 rounded-full h-2 overflow-hidden">
                <div
                  className={`h-2 rounded-full transition-all duration-300 ${
                    ((smsUsage.sms_daily_count || 0) / (smsUsage.sms_daily_cap || 2000)) >= 1
                      ? 'bg-red-600'
                      : ((smsUsage.sms_daily_count || 0) / (smsUsage.sms_daily_cap || 2000)) >= 0.8
                      ? 'bg-amber-500'
                      : 'bg-emerald-500'
                  }`}
                  style={{
                    width: `${Math.min(100, Math.round(((smsUsage.sms_daily_count || 0) / (smsUsage.sms_daily_cap || 2000)) * 100))}%`
                  }}
                />
              </div>
              <div className="text-[10px] text-slate-500 text-right mt-1">
                {Math.min(100, Math.round(((smsUsage.sms_daily_count || 0) / (smsUsage.sms_daily_cap || 2000)) * 100))}% used
              </div>
            </div>

            {/* Sparrow Credit Balance */}
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200 flex flex-col justify-between">
              <div className="text-xs font-medium text-slate-600">Sparrow Credit Balance</div>
              <div className="mt-1">
                <div className="text-lg font-bold text-slate-900 font-mono">
                  {smsUsage.sparrow_credits != null
                    ? Number(smsUsage.sparrow_credits).toLocaleString()
                    : (smsUsage.sms_mode === 'mock' ? 'Mock Active' : 'N/A')}
                </div>
                <div className="text-[10px] text-slate-500 mt-0.5">
                  {smsUsage.sms_mode === 'mock'
                    ? 'Offline simulation mode'
                    : (smsUsage.sparrow_credits != null && smsUsage.sparrow_credits < 500
                        ? 'Low credit alert (< 500)'
                        : 'Live gateway credit balance')}
                </div>
              </div>
            </div>

            {/* Estimated Complaints Covered */}
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200 flex flex-col justify-between">
              <div className="text-xs font-medium text-slate-600">Complaints Covered</div>
              <div className="mt-1">
                <div className="text-lg font-bold text-slate-900 font-mono">
                  {smsUsage.estimated_complaints_remaining != null
                    ? `~${Number(smsUsage.estimated_complaints_remaining).toLocaleString()}`
                    : (smsUsage.sms_mode === 'mock' ? 'Unlimited' : 'N/A')}
                </div>
                <div className="text-[10px] text-slate-500 mt-0.5">
                  {`Avg ${(smsUsage.avg_credits_per_complaint || 5.0).toFixed(1)} credits/complaint (7d)`}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 1: All Grievances */}
      {activeSubTab === 'complaints' && (

        <div className="space-y-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-4 border-b border-slate-200">
            <div>
              <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
                Municipality Grievance Oversight
              </h2>
              <p className="text-xs text-slate-500">
                Centralized registry for all wards, departments, and SLA audits.
              </p>
            </div>
            <button
              onClick={fetchAllData}
              className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh Records</span>
            </button>
          </div>

          {/* Filter Bar */}
          <div className="bg-white p-4 rounded-lg border border-[#D5D0C7] shadow-xs space-y-3">
            <form onSubmit={handleSearchSubmit} className="flex gap-2">
              <div className="relative grow">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Search by token, subject, keyword, or citizen phone..."
                  className="w-full pl-9 pr-3 py-1.5 text-xs border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] outline-hidden"
                />
              </div>
              <button
                type="submit"
                className="px-4 py-1.5 bg-[#14273E] text-white text-xs font-semibold rounded hover:bg-[#0E1E31] transition-colors"
              >
                Search
              </button>
            </form>

            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-xs">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">All Statuses</option>
                <option value="SUBMITTED">Submitted</option>
                <option value="UNDER_REVIEW">Under Review</option>
                <option value="ASSIGNED">Assigned</option>
                <option value="IN_PROGRESS">In Progress</option>
                <option value="RESOLVED">Resolved</option>
                <option value="CLOSED">Closed</option>
              </select>

              <select
                value={deptFilter}
                onChange={(e) => setDeptFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">All Departments</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>

              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">All Categories</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>

              <select
                value={needsAssignmentFilter}
                onChange={(e) => setNeedsAssignmentFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">All Assignments</option>
                <option value="true">Needs Assignment (Unassigned)</option>
              </select>

              <select
                value={overdueFilter}
                onChange={(e) => setOverdueFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">All Deadlines</option>
                <option value="true">Overdue / SLA Breached</option>
              </select>

              <select
                value={wardFilter}
                onChange={(e) => setWardFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">All Wards</option>
                {wards.map((w) => (
                  <option key={w.id} value={w.number}>Ward {w.number}</option>
                ))}
              </select>

              <select
                value={manualReviewFilter}
                onChange={(e) => setManualReviewFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">Review Flag (Any)</option>
                <option value="true">Manual Review Required</option>
                <option value="false">Standard Auto-Routed</option>
              </select>
            </div>
          </div>

          {/* Grievance Table */}
          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                    <th className="py-3 px-4">Token</th>
                    <th className="py-3 px-4">Subject</th>
                    <th className="py-3 px-4">Category</th>
                    <th className="py-3 px-4">Assigned Dept</th>
                    <th className="py-3 px-4">Ward</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Flags</th>
                    <th className="py-3 px-4">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {complaints.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50 transition-colors">
                      <td className="py-3 px-4 font-mono font-bold text-slate-900">{c.token}</td>
                      <td className="py-3 px-4">
                        <div className="font-semibold text-slate-800 line-clamp-1">{c.title}</div>
                        <div className="text-[11px] text-slate-500">{c.citizen_name} ({c.citizen_phone})</div>
                      </td>
                      <td className="py-3 px-4">{c.category_name}</td>
                      <td className="py-3 px-4 font-medium">
                        {c.department_name ? (
                          <span className="text-slate-800">{c.department_name}</span>
                        ) : (
                          <span className="text-amber-800 font-bold bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                            Super Admin Queue
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4">Ward {c.ward_number || 'N/A'}</td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          c.status === 'RESOLVED' ? 'bg-emerald-100 text-emerald-800' :
                          c.status === 'IN_PROGRESS' ? 'bg-blue-100 text-blue-800' :
                          'bg-slate-100 text-slate-700'
                        }`}>
                          {c.status}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex flex-col gap-1 text-[10px]">
                          {c.requires_manual_review && (
                            <span className="text-amber-700 font-bold bg-amber-50 px-1.5 py-0.5 rounded border border-amber-200">
                              Review Required
                            </span>
                          )}
                          {c.is_resolution_breached && (
                            <span className="text-red-700 font-bold bg-red-50 px-1.5 py-0.5 rounded border border-red-200">
                              SLA Breached
                            </span>
                          )}
                          {c.is_duplicate && (
                            <span className="text-purple-700 font-bold bg-purple-50 px-1.5 py-0.5 rounded border border-purple-200">
                              Duplicate Link
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <button
                          onClick={() => {
                            setTargetComplaint(c);
                            setToDeptId(c.department || '');
                            setReassignModalOpen(true);
                          }}
                          className="flex items-center space-x-1 px-2.5 py-1 bg-white border border-slate-300 hover:bg-slate-100 text-slate-800 rounded font-medium text-[11px] transition-colors"
                        >
                          <ArrowRightLeft className="w-3 h-3 text-slate-600" />
                          <span>Reassign</span>
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Departments & Contact Confirmation */}
      {activeSubTab === 'departments' && (
        <div className="space-y-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between pb-4 border-b border-slate-200">
            <div>
              <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
                Department Contact & Routing Administration
              </h2>
              <p className="text-xs text-slate-500">
                Hard rule: All phone number modifications require mandatory OTP verification before changes take effect.
              </p>
            </div>
          </div>

          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[750px] text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                  <th className="py-3 px-4">Department Name</th>
                  <th className="py-3 px-4">Code</th>
                  <th className="py-3 px-4">Department Head</th>
                  <th className="py-3 px-4">Confirmed Phone</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {departments.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">{d.name}</div>
                      {d.name_ne && <div className="text-[11px] text-slate-500 font-serif-civic">{d.name_ne}</div>}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-500">{d.code}</td>
                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{d.head_name || 'N/A'}</div>
                      {d.designation && <div className="text-[11px] text-slate-500">{d.designation}</div>}
                    </td>
                    <td className="py-3 px-4 font-mono">
                      {d.head_phone ? (
                        <span className="text-emerald-800 font-bold">{d.head_phone}</span>
                      ) : (
                        <span className="text-slate-400">None</span>
                      )}
                      {d.pending_phone && (
                        <div className="text-[10px] text-amber-700 font-medium">Pending: {d.pending_phone}</div>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        d.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-800'
                      }`}>
                        {d.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center space-x-1.5 flex-wrap gap-y-1">
                        <button
                          onClick={() => {
                            setSelectedDept(d);
                            setNewPhoneNumber(d.head_phone || '');
                            setPhoneStep('request');
                            setPhoneChangeModalOpen(true);
                          }}
                          title="Change phone number using OTP verification"
                          className="px-2 py-1 bg-[#14273E] text-white rounded text-[11px] font-medium hover:bg-[#0E1E31] transition-colors"
                        >
                          OTP Edit
                        </button>
                        <button
                          onClick={() => {
                            setOverrideDept(d);
                            setOverrideHeadName(d.head_name || '');
                            setOverrideHeadNameEn(d.head_name_en || '');
                            setOverrideDesignation(d.designation || '');
                            setOverrideDesignationEn(d.designation_en || '');
                            setOverridePhone(d.head_phone || '');
                            setOverrideEmail(d.email || '');
                            setOverrideReason('');
                            setOverrideResetPassword(true);
                            setOverrideModalOpen(true);
                          }}
                          title="Super Admin direct contact override (logged to AuditLog)"
                          className="px-2 py-1 bg-amber-700 text-white rounded text-[11px] font-medium hover:bg-amber-800 transition-colors"
                        >
                          Override
                        </button>
                        <button
                          onClick={() => handleResetDepartmentPassword(d)}
                          title="Reset department head login password (generates one-time temp password)"
                          className="px-2 py-1 bg-indigo-700 text-white rounded text-[11px] font-medium hover:bg-indigo-800 transition-colors"
                        >
                          Reset Pwd
                        </button>
                        <button
                          onClick={() => handleToggleDepartmentActive(d)}
                          title="Toggle active status"
                          className={`px-2 py-1 rounded text-[11px] font-medium transition-colors ${
                            d.is_active
                              ? 'bg-red-50 border border-red-300 text-red-700 hover:bg-red-100'
                              : 'bg-emerald-50 border border-emerald-300 text-emerald-700 hover:bg-emerald-100'
                          }`}
                        >
                          {d.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                        <button
                          onClick={() => handleViewHistory(d)}
                          title="View phone number change audit trail"
                          className="px-2 py-1 bg-white border border-slate-300 text-slate-700 rounded text-[11px] font-medium hover:bg-slate-100 transition-colors flex items-center space-x-1"
                        >
                          <History className="w-3 h-3 text-slate-500" />
                          <span>History</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Categories & SLA Rules */}
      {activeSubTab === 'categories' && (
        <div className="space-y-6">
          <div className="pb-4 border-b border-slate-200">
            <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
              Grievance Categories & Deterministic SLA Rules
            </h2>
            <p className="text-xs text-slate-500">
              Rule-based configuration for deterministic department routing, priority assignment, and SLA hours.
            </p>
          </div>

          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[650px] text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                  <th className="py-3 px-4">Category Name</th>
                  <th className="py-3 px-4">Default Department</th>
                  <th className="py-3 px-4">Default Priority</th>
                  <th className="py-3 px-4">Resolution SLA</th>
                  <th className="py-3 px-4">Reply SLA</th>
                  <th className="py-3 px-4">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {categories.map((cat) => (
                  <tr key={cat.id} className="hover:bg-slate-50">
                    <td className="py-3 px-4 font-bold text-slate-900">{cat.name}</td>
                    <td className="py-3 px-4 font-medium">
                      {cat.department_name ? (
                        <span className="text-slate-800">{cat.department_name}</span>
                      ) : (
                        <span className="text-amber-800 font-bold bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                          Super Admin Review Queue (Others)
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        cat.default_priority === 'CRITICAL' ? 'bg-red-100 text-red-800' :
                        cat.default_priority === 'HIGH' ? 'bg-orange-100 text-orange-800' :
                        'bg-blue-100 text-blue-800'
                      }`}>
                        {cat.default_priority}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-semibold text-slate-800">{cat.default_sla_hours} hours</td>
                    <td className="py-3 px-4 font-semibold text-slate-800">{cat.default_reply_sla_hours} hours</td>
                    <td className="py-3 px-4">
                      <button
                        onClick={() => {
                          setEditingCategory(cat);
                          setCatSlaHours(cat.default_sla_hours);
                          setCatReplySlaHours(cat.default_reply_sla_hours);
                          setCatPriority(cat.default_priority);
                          setCatDefaultDept(cat.default_department || '');
                          setEditCategoryModalOpen(true);
                        }}
                        className="px-2.5 py-1 bg-white border border-slate-300 text-slate-700 rounded text-[11px] font-medium hover:bg-slate-100 transition-colors"
                      >
                        Edit Rule
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        </div>
      )}

      {/* Tab 4: Notification Audit Logs (WhatsApp & SMS Fallback) */}
      {activeSubTab === 'notifications' && (
        <div className="space-y-6">
          <div className="flex items-center justify-between pb-4 border-b border-slate-200">
            <div>
              <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
                Notification Audit Trail & Channel Fallback Logs
              </h2>
              <p className="text-xs text-slate-500">
                Audits all notification events, proving WhatsApp simulation and automatic SMS/Email failover.
              </p>
            </div>
            <div className="flex items-center space-x-3 flex-wrap gap-y-2">
              {whatsappEnabled && whatsappHealth && (
                <div className="flex items-center space-x-2 px-3 py-1.5 bg-emerald-50 border border-emerald-200 rounded text-xs font-semibold text-emerald-900 shadow-xs">
                  <span>WhatsApp API:</span>
                  <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                    whatsappHealth.is_token_valid ? 'bg-emerald-200 text-emerald-900' : 'bg-red-200 text-red-900'
                  }`}>
                    {whatsappHealth.is_token_valid ? 'Token OK' : 'Token Expired'}
                  </span>
                  <span className="text-[11px] font-mono text-emerald-800">
                    Quality: {whatsappHealth.quality_rating}
                  </span>
                  {whatsappHealth.mock && (
                    <span className="px-1.5 py-0.5 bg-emerald-200 text-emerald-800 text-[10px] rounded uppercase font-mono font-bold">
                      Mock
                    </span>
                  )}
                </div>
              )}
              {smsCreditInfo && (
                <div className="flex items-center space-x-2 px-3 py-1.5 bg-amber-50 border border-amber-200 rounded text-xs font-semibold text-amber-900 shadow-xs">
                  <span>Sparrow SMS Credits:</span>
                  <span className="font-mono font-bold text-amber-950">
                    {smsCreditInfo.mock ? (smsCreditInfo.display_text || 'Mock mode') : (smsCreditInfo.credits_available !== undefined ? smsCreditInfo.credits_available : 'N/A')}
                  </span>
                  {smsCreditInfo.mock && (
                    <span className="px-1.5 py-0.5 bg-amber-200 text-amber-800 text-[10px] rounded uppercase font-mono font-bold">
                      Mock
                    </span>
                  )}
                </div>
              )}
              {whatsappEnabled && (
                <button
                  onClick={handleRefreshHealth}
                  disabled={refreshingHealth}
                  className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-emerald-300 rounded text-xs font-semibold text-emerald-800 hover:bg-emerald-50 transition-colors"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>{refreshingHealth ? 'Checking...' : 'Check WhatsApp'}</span>
                </button>
              )}
              <button
                onClick={fetchNotificationLogs}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Refresh Logs</span>
              </button>
            </div>
          </div>

          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[850px] text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                    <th className="py-3 px-4">Recipient</th>
                    <th className="py-3 px-4">Channel Attempted</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Delivery Status</th>
                    <th className="py-3 px-4">Fallback Used</th>
                    <th className="py-3 px-4">SMS Parts</th>
                    <th className="py-3 px-4">Message Summary</th>
                    <th className="py-3 px-4">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {notificationLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50">
                      <td className="py-3 px-4 font-mono font-bold text-slate-900">{log.recipient}</td>
                      <td className="py-3 px-4 font-semibold">{log.channel_attempted}</td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          log.status === 'SENT' ? 'bg-emerald-100 text-emerald-800' :
                          log.status === 'FALLBACK_SENT' ? 'bg-purple-100 text-purple-900' :
                          'bg-red-100 text-red-800'
                        }`}>
                          {log.status}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        {log.delivery_status ? (
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase inline-flex items-center gap-1 ${
                            log.delivery_status === 'delivered' ? 'bg-blue-100 text-blue-800' :
                            log.delivery_status === 'read' ? 'bg-emerald-100 text-emerald-800' :
                            log.delivery_status === 'failed' ? 'bg-red-100 text-red-800' :
                            'bg-slate-100 text-slate-800'
                          }`}>
                            <span>{log.delivery_status}</span>
                            {log.meta_error_code && <span className="font-mono text-[9px]">({log.meta_error_code})</span>}
                          </span>
                        ) : (
                          <span className="text-slate-400 font-mono text-[10px]">—</span>
                        )}
                      </td>
                      <td className="py-3 px-4">
                        {log.fallback_used ? (
                          <span className="font-bold text-purple-800 bg-purple-50 px-2 py-0.5 rounded border border-purple-200">
                            YES ({log.fallback_channel})
                          </span>
                        ) : (
                          <span className="text-slate-400">NO</span>
                        )}
                      </td>
                      <td className="py-3 px-4 font-mono text-[11px] text-slate-700">
                        {log.sms_parts ? `${log.sms_parts} seg` : '—'}
                      </td>
                      <td className="py-3 px-4 text-slate-600 line-clamp-1 max-w-xs">{log.content}</td>
                      <td className="py-3 px-4 text-slate-500 font-mono text-[11px]">
                        {log.created_at?.slice(0, 19).replace('T', ' ')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Tab 5: Unmatched WhatsApp Replies */}
      {activeSubTab === 'unmatched' && (
        <div className="space-y-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-4 border-b border-slate-200">
            <div>
              <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
                Unmatched WhatsApp Replies
              </h2>
              <p className="text-xs text-slate-500">
                Inbound WhatsApp messages from department heads that could not be automatically matched to a complaint (e.g. multiple open grievances, invalid token, or token from another department).
              </p>
            </div>

            <div className="flex items-center space-x-3">
              <select
                value={unmatchedStatusFilter}
                onChange={(e) => setUnmatchedStatusFilter(e.target.value)}
                className="px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-white font-medium text-slate-700"
              >
                <option value="PENDING">Pending Assignment</option>
                <option value="ALL">All Statuses</option>
                <option value="ASSIGNED">Already Assigned</option>
              </select>

              <button
                onClick={fetchUnmatchedReplies}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            {unmatchedLoading ? (
              <div className="p-8 text-center text-xs text-slate-500">Loading unmatched replies...</div>
            ) : unmatchedReplies.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">
                No unmatched replies found for the selected filter.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[800px] text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                    <th className="py-3 px-4">ID</th>
                    <th className="py-3 px-4">Department</th>
                    <th className="py-3 px-4">Sender Phone</th>
                    <th className="py-3 px-4">Reply Content</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Assigned To</th>
                    <th className="py-3 px-4">Received At</th>
                    <th className="py-3 px-4">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {unmatchedReplies.map((reply) => (
                    <tr key={reply.id} className="hover:bg-slate-50">
                      <td className="py-3 px-4 font-mono font-bold text-slate-900">#{reply.id}</td>
                      <td className="py-3 px-4 font-semibold text-slate-800">
                        {reply.department_name || 'Unknown Department'}
                      </td>
                      <td className="py-3 px-4 font-mono text-slate-600">{reply.sender_phone}</td>
                      <td className="py-3 px-4 text-slate-800 max-w-sm whitespace-pre-wrap">{reply.raw_text}</td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          reply.status === 'ASSIGNED'
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-amber-100 text-amber-800'
                        }`}>
                          {reply.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 font-mono font-bold text-slate-700">
                        {reply.matched_complaint_token || '—'}
                      </td>
                      <td className="py-3 px-4 text-slate-500 font-mono text-[11px]">
                        {reply.created_at?.slice(0, 16).replace('T', ' ')}
                      </td>
                      <td className="py-3 px-4">
                        {reply.status === 'PENDING' ? (
                          <button
                            onClick={() => {
                              setSelectedUnmatched(reply);
                              setAssignComplaintId('');
                              setAssignModalOpen(true);
                            }}
                            className="px-2.5 py-1 bg-[#14273E] hover:bg-[#0E1E31] text-white rounded text-[11px] font-semibold transition-colors"
                          >
                            Assign to Grievance
                          </button>
                        ) : (
                          <span className="text-slate-400 text-[11px]">Completed</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 6: System Audit Logs */}
      {activeSubTab === 'audit_logs' && (
        <div className="space-y-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-4 border-b border-slate-200">
            <div>
              <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
                System Audit Trail & Security Logs
              </h2>
              <p className="text-xs text-slate-500">
                Immutable record of administrative logins, status transitions, staff phone overrides, password resets, and API key events.
              </p>
            </div>
            <button
              onClick={fetchAuditLogs}
              className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh Logs</span>
            </button>
          </div>

          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            {auditLoading ? (
              <div className="p-8 text-center text-xs text-slate-500">Loading system audit trail...</div>
            ) : auditLogs.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">No audit log entries recorded yet.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                      <th className="py-3 px-4">Timestamp</th>
                      <th className="py-3 px-4">Action</th>
                      <th className="py-3 px-4">Performed By</th>
                      <th className="py-3 px-4">Target Entity</th>
                      <th className="py-3 px-4">IP Address</th>
                      <th className="py-3 px-4">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {auditLogs.map((log) => (
                      <tr key={log.id} className="hover:bg-slate-50">
                        <td className="py-3 px-4 font-mono text-slate-600 text-[11px]">
                          {log.timestamp?.slice(0, 19).replace('T', ' ')}
                        </td>
                        <td className="py-3 px-4">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                            log.action === 'FAILED_LOGIN' ? 'bg-red-100 text-red-800' :
                            log.action === 'PASSWORD_RESET' ? 'bg-purple-100 text-purple-800' :
                            log.action === 'REASSIGNMENT' ? 'bg-blue-100 text-blue-800' :
                            log.action === 'CONTACT_CHANGE' ? 'bg-amber-100 text-amber-800' :
                            log.action === 'API_KEY_ACTION' ? 'bg-indigo-100 text-indigo-800' :
                            'bg-slate-100 text-slate-800'
                          }`}>
                            {log.action}
                          </span>
                        </td>
                        <td className="py-3 px-4 font-medium text-slate-800">
                          {log.performed_by_name || log.performed_by_username || 'System / Anonymous'}
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-700">
                          {log.target_entity} {log.target_id && `(#${log.target_id})`}
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-500 text-[11px]">
                          {log.ip_address || '—'}
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-600 text-[11px] max-w-xs truncate">
                          {JSON.stringify(log.details)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 7: Partner API Keys */}
      {activeSubTab === 'partner_keys' && (
        <div className="space-y-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-4 border-b border-slate-200">
            <div>
              <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
                Partner API Key Management
              </h2>
              <p className="text-xs text-slate-500">
                Generate and manage API keys for external partners such as the official Budhanilkantha Municipality Mobile App.
              </p>
            </div>
            <div className="flex items-center space-x-2">
              <button
                onClick={() => {
                  setNewKeyName('');
                  setCreatedKeyResult(null);
                  setNewKeyModalOpen(true);
                }}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-[#14273E] text-white rounded text-xs font-semibold hover:bg-[#0E1E31] transition-colors"
              >
                <Key className="w-3.5 h-3.5" />
                <span>Generate Partner Key</span>
              </button>
              <button
                onClick={fetchPartnerKeys}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            {partnerLoading ? (
              <div className="p-8 text-center text-xs text-slate-500">Loading partner keys...</div>
            ) : partnerKeys.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">
                No active partner API keys exist. Click "Generate Partner Key" to authorize an external mobile client.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                    <th className="py-3 px-4">Client Name</th>
                    <th className="py-3 px-4">Key Prefix</th>
                    <th className="py-3 px-4">Created By</th>
                    <th className="py-3 px-4">Created At</th>
                    <th className="py-3 px-4">Last Used</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {partnerKeys.map((k) => (
                    <tr key={k.id} className="hover:bg-slate-50">
                      <td className="py-3 px-4 font-semibold text-slate-900">{k.name}</td>
                      <td className="py-3 px-4 font-mono font-bold text-slate-700">
                        {k.prefix}••••••••••••
                      </td>
                      <td className="py-3 px-4 text-slate-600">{k.created_by_username || 'Admin'}</td>
                      <td className="py-3 px-4 font-mono text-slate-500 text-[11px]">
                        {k.created_at?.slice(0, 10)}
                      </td>
                      <td className="py-3 px-4 font-mono text-slate-500 text-[11px]">
                        {k.last_used_at ? k.last_used_at.slice(0, 19).replace('T', ' ') : 'Never'}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          k.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-800'
                        }`}>
                          {k.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <button
                          onClick={() => handleRevokePartnerKey(k.id)}
                          className="px-2 py-1 bg-red-50 border border-red-300 text-red-700 rounded text-[11px] font-medium hover:bg-red-100 transition-colors"
                        >
                          Revoke Key
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Reassign Modal */}
      {reassignModalOpen && targetComplaint && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Super Admin Override</span>
                <h3 className="text-base font-serif-civic font-bold">Manual Reassignment</h3>
              </div>
              <button onClick={() => setReassignModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleReassign} className="p-4 sm:p-6 space-y-4 text-xs overflow-y-auto grow">
              <div className="p-3 bg-blue-50 border border-blue-200 text-blue-900 rounded leading-relaxed">
                <strong>Rule Note:</strong> Manual reassignment by Super Admin gives the newly-assigned department a <strong>FRESH SLA window</strong> from the moment of reassignment, not the original deadline.
              </div>

              <div>
                <span className="text-slate-500 block">Complaint:</span>
                <div className="font-mono font-bold text-slate-900 text-sm">{targetComplaint.token}</div>
                <div className="text-slate-700 mt-0.5">{targetComplaint.title}</div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Target Department <span className="text-red-500">*</span>
                </label>
                <select
                  value={toDeptId}
                  onChange={(e) => setToDeptId(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded bg-white text-xs"
                  required
                >
                  <option value="">Select target department...</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>{d.name}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Administrative Justification <span className="text-red-500">*</span>
                </label>
                <textarea
                  rows={3}
                  value={reassignReason}
                  onChange={(e) => setReassignReason(e.target.value)}
                  placeholder="e.g. Site inspection verified fault originates from broken municipal water main, falling under Department of Water Supply."
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
                  required
                />
              </div>

              <button
                type="submit"
                disabled={reassigning}
                className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
              >
                {reassigning ? 'Reassigning...' : 'Confirm Reassignment with Fresh SLA'}
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Phone Change Modal */}
      {phoneChangeModalOpen && selectedDept && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Audit Security Flow</span>
                <h3 className="text-base font-serif-civic font-bold">Update Department Contact Phone</h3>
              </div>
              <button onClick={() => setPhoneChangeModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 sm:p-6 text-xs overflow-y-auto grow">
              <div className="mb-4">
                <span className="text-slate-500 block">Department:</span>
                <strong className="text-slate-900 text-sm">{selectedDept.name}</strong>
                <div className="text-slate-600 mt-1">Current Phone: <strong>{selectedDept.head_phone || 'None'}</strong></div>
              </div>

              {phoneStep === 'request' ? (
                <form onSubmit={handleRequestPhoneChange} className="space-y-4">
                  <p className="text-slate-600 leading-relaxed">
                    Enter the new official contact number. A one-time confirmation code will be sent to the <strong>new number</strong>. The phone change will NOT take effect until verified.
                  </p>

                  <div>
                    <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                      New Contact Phone Number <span className="text-red-500">*</span>
                    </label>
                    <input
                      type="tel"
                      value={newPhoneNumber}
                      onChange={(e) => setNewPhoneNumber(e.target.value)}
                      placeholder="+9779841234567"
                      className="w-full px-3 py-2 border border-slate-300 rounded font-mono"
                      required
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={phoneActionLoading}
                    className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
                  >
                    {phoneActionLoading ? 'Sending Confirmation Code...' : 'Send Confirmation Code'}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleConfirmPhoneChange} className="space-y-4">
                  <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 rounded">
                    Confirmation code dispatched to <strong>{newPhoneNumber}</strong>.
                  </div>

                  <div>
                    <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                      Enter 6-Digit Confirmation Code <span className="text-red-500">*</span>
                    </label>
                    <input
                      type="text"
                      maxLength={6}
                      value={confirmationCode}
                      onChange={(e) => setConfirmationCode(e.target.value.replace(/\D/g, ''))}
                      placeholder="123456"
                      className="w-full px-3 py-2 border border-slate-300 rounded font-mono text-center tracking-widest text-base"
                      required
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={phoneActionLoading}
                    className="w-full py-2.5 px-4 bg-[#1F5E39] hover:bg-[#184E2E] text-white font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
                  >
                    {phoneActionLoading ? 'Verifying...' : 'Verify Code & Apply Change'}
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Audit History Modal */}
      {historyModalOpen && selectedDept && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Immutable Audit Trail</span>
                <h3 className="text-base font-serif-civic font-bold">{selectedDept.name} Contact History</h3>
              </div>
              <button onClick={() => setHistoryModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 sm:p-6 text-xs max-h-[70vh] overflow-y-auto grow">
              {historyLoading ? (
                <div className="p-4 text-center text-slate-500">Loading audit history...</div>
              ) : deptHistory.length === 0 ? (
                <div className="p-4 text-center text-slate-500">No phone modifications logged for this department yet.</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[600px] text-left border-collapse">
                  <thead>
                    <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                      <th className="py-2 px-3">Changed At</th>
                      <th className="py-2 px-3">Contact Name</th>
                      <th className="py-2 px-3">Phone</th>
                      <th className="py-2 px-3">Reason</th>
                      <th className="py-2 px-3">Changed By</th>
                      <th className="py-2 px-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {deptHistory.map((h) => (
                      <tr key={h.id}>
                        <td className="py-2 px-3 font-mono text-[11px] text-slate-600 whitespace-nowrap">
                          {(h.changed_at || h.timestamp)?.slice(0, 16).replace('T', ' ')}
                        </td>
                        <td className="py-2 px-3">
                          {h.old_name && h.old_name !== h.new_name ? (
                            <span><span className="line-through text-slate-400">{h.old_name}</span> → <strong className="text-slate-800">{h.new_name}</strong></span>
                          ) : (
                            <strong className="text-slate-800">{h.new_name || '—'}</strong>
                          )}
                        </td>
                        <td className="py-2 px-3 font-mono text-[11px]">
                          {h.old_phone && h.old_phone !== h.new_phone ? (
                            <span><span className="line-through text-slate-400">{h.old_phone}</span> → <strong className="text-slate-900">{h.new_phone}</strong></span>
                          ) : (
                            <strong className="text-slate-900">{h.new_phone}</strong>
                          )}
                        </td>
                        <td className="py-2 px-3 text-slate-600 max-w-xs">{h.reason || '—'}</td>
                        <td className="py-2 px-3">{h.changed_by_name || h.changed_by_username || 'Admin'}</td>
                        <td className="py-2 px-3">
                          <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            h.status === 'CONFIRMED' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                          }`}>
                            {h.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Edit Category Modal */}
      {editCategoryModalOpen && editingCategory && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Rule Engine Configuration</span>
                <h3 className="text-base font-serif-civic font-bold">Edit Category: {editingCategory.name}</h3>
              </div>
              <button onClick={() => setEditCategoryModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveCategory} className="p-4 sm:p-6 space-y-4 text-xs overflow-y-auto grow">
              <div>
                <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Default Department
                </label>
                <select
                  value={catDefaultDept}
                  onChange={(e) => setCatDefaultDept(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded bg-white text-xs"
                >
                  <option value="">None (Super Admin Queue - "Others")</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>{d.name}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Default Priority
                </label>
                <select
                  value={catPriority}
                  onChange={(e) => setCatPriority(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded bg-white text-xs"
                >
                  <option value="LOW">Low</option>
                  <option value="MEDIUM">Medium</option>
                  <option value="HIGH">High</option>
                  <option value="CRITICAL">Critical</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Resolution SLA (Hours)
                  </label>
                  <input
                    type="number"
                    min="1"
                    value={catSlaHours}
                    onChange={(e) => setCatSlaHours(Number(e.target.value))}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
                    required
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Reply SLA (Hours)
                  </label>
                  <input
                    type="number"
                    min="1"
                    value={catReplySlaHours}
                    onChange={(e) => setCatReplySlaHours(Number(e.target.value))}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white font-semibold rounded shadow-sm transition-colors"
              >
                Save Category Rules
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Assign Unmatched Reply Modal */}
      {assignModalOpen && selectedUnmatched && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-lg w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Super Admin Assignment</span>
                <h3 className="text-base font-serif-civic font-bold">Assign WhatsApp Reply to Grievance</h3>
              </div>
              <button onClick={() => setAssignModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleAssignUnmatched} className="p-4 sm:p-6 space-y-4 text-xs overflow-y-auto grow">
              <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 rounded leading-relaxed">
                <strong>Attention:</strong> Assigning this reply will log it as the department's official response and dispatch the raw text directly to the citizen via WhatsApp/SMS fallback.
              </div>

              <div className="bg-slate-50 p-3 rounded border border-slate-200 space-y-1">
                <div className="flex justify-between">
                  <span className="text-slate-500 font-semibold">Department:</span>
                  <span className="font-bold text-slate-800">{selectedUnmatched.department_name || 'Unknown'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500 font-semibold">Sender Phone:</span>
                  <span className="font-mono text-slate-700">{selectedUnmatched.sender_phone}</span>
                </div>
                <div className="pt-2 border-t border-slate-200 mt-2">
                  <span className="text-slate-500 font-semibold block mb-1">Reply Message Content:</span>
                  <p className="text-slate-800 bg-white p-2.5 rounded border border-slate-300 font-mono text-[11px] whitespace-pre-wrap">
                    "{selectedUnmatched.raw_text}"
                  </p>
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Select Target Complaint <span className="text-red-500">*</span>
                </label>
                <select
                  value={assignComplaintId}
                  onChange={(e) => setAssignComplaintId(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded bg-white text-xs"
                  required
                >
                  <option value="">Select target grievance ticket...</option>
                  {complaints
                    .filter((c) => {
                      if (!selectedUnmatched.department_id) return true;
                      return c.department === selectedUnmatched.department_id || c.department_name === selectedUnmatched.department_name;
                    })
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        [{c.token}] {c.title} ({c.status})
                      </option>
                    ))}
                  <optgroup label="All Municipal Complaints">
                    {complaints.map((c) => (
                      <option key={`all-${c.id}`} value={c.id}>
                        [{c.token}] {c.title} — {c.department_name} ({c.status})
                      </option>
                    ))}
                  </optgroup>
                </select>
              </div>

              <div className="pt-2 flex space-x-2">
                <button
                  type="button"
                  onClick={() => setAssignModalOpen(false)}
                  className="w-1/3 py-2 px-3 bg-slate-200 hover:bg-slate-300 text-slate-700 font-semibold rounded transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={assigning}
                  className="w-2/3 py-2 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
                >
                  {assigning ? 'Assigning...' : 'Confirm Assignment & Deliver'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Super Admin Direct Contact & Phone Override Modal */}
      {overrideModalOpen && overrideDept && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-lg w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-amber-800 text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-amber-200 uppercase tracking-wider font-mono">Super Admin Override</span>
                <h3 className="text-base font-serif-civic font-bold">Edit Department Contact Person</h3>
              </div>
              <button onClick={() => setOverrideModalOpen(false)} className="text-amber-200 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleOverrideContactSubmit} className="p-6 space-y-3 text-xs overflow-y-auto grow">
              <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 rounded leading-relaxed text-[11px]">
                <strong>Attention:</strong> Updates the official department contact, notification dispatch number, and supervisor profile. All changes are recorded to the immutable <strong>AuditLog</strong> and <strong>DepartmentContactHistory</strong>.
              </div>

              <div>
                <span className="text-slate-500 block">Department:</span>
                <div className="font-bold text-slate-900 text-sm">{overrideDept.name}</div>
                <div className="text-slate-500 font-serif-civic text-[11px]">{overrideDept.name_ne}</div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Contact Name (Nepali) <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    value={overrideHeadName}
                    onChange={(e) => setOverrideHeadName(e.target.value)}
                    placeholder="e.g. सुनिल महर्जन"
                    className="w-full px-3 py-2 border border-slate-300 rounded text-xs focus:ring-1 focus:ring-amber-800 outline-hidden font-serif-civic"
                    required
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Contact Name (English) <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    value={overrideHeadNameEn}
                    onChange={(e) => setOverrideHeadNameEn(e.target.value)}
                    placeholder="e.g. Sunil Maharjan"
                    className="w-full px-3 py-2 border border-slate-300 rounded text-xs focus:ring-1 focus:ring-amber-800 outline-hidden"
                    required
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Designation (Nepali) <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    value={overrideDesignation}
                    onChange={(e) => setOverrideDesignation(e.target.value)}
                    placeholder="e.g. बरिष्ठ इन्जिनियर"
                    className="w-full px-3 py-2 border border-slate-300 rounded text-xs focus:ring-1 focus:ring-amber-800 outline-hidden font-serif-civic"
                    required
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Designation (English)
                  </label>
                  <input
                    type="text"
                    value={overrideDesignationEn}
                    onChange={(e) => setOverrideDesignationEn(e.target.value)}
                    placeholder="e.g. Senior Engineer"
                    className="w-full px-3 py-2 border border-slate-300 rounded text-xs focus:ring-1 focus:ring-amber-800 outline-hidden"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Dispatch Phone <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="tel"
                    value={overridePhone}
                    onChange={(e) => setOverridePhone(e.target.value)}
                    placeholder="e.g. 9705689558"
                    className="w-full px-3 py-2 border border-slate-300 rounded font-mono text-xs focus:ring-1 focus:ring-amber-800 outline-hidden"
                    required
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Contact Email (Optional)
                  </label>
                  <input
                    type="email"
                    value={overrideEmail}
                    onChange={(e) => setOverrideEmail(e.target.value)}
                    placeholder="e.g. dept@budhanilkantha.gov.np"
                    className="w-full px-3 py-2 border border-slate-300 rounded text-xs focus:ring-1 focus:ring-amber-800 outline-hidden"
                  />
                </div>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Reason for Contact Change <span className="text-red-500">*</span>
                </label>
                <textarea
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                  rows={2}
                  placeholder="State the administrative justification (e.g. Personnel rotation authorized by CAO, official municipality staff update)..."
                  className="w-full px-3 py-2 border border-slate-300 rounded text-xs focus:ring-1 focus:ring-amber-800 outline-hidden"
                  required
                />
              </div>

              <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                <label className="flex items-start space-x-2.5 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={overrideResetPassword}
                    onChange={(e) => setOverrideResetPassword(e.target.checked)}
                    className="mt-0.5 rounded border-slate-300 text-amber-700 focus:ring-amber-700"
                  />
                  <div>
                    <span className="font-bold text-slate-800">Reset password for new person</span>
                    <p className="text-[11px] text-slate-500 leading-snug">
                      Generates a one-time temporary password, forces password change at first login, and revokes all active JWT sessions.
                    </p>
                  </div>
                </label>
              </div>

              <div className="pt-2 flex space-x-2">
                <button
                  type="button"
                  onClick={() => setOverrideModalOpen(false)}
                  className="w-1/3 py-2 px-3 bg-slate-200 hover:bg-slate-300 text-slate-700 font-semibold rounded transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={overrideLoading}
                  className="w-2/3 py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
                >
                  {overrideLoading ? 'Applying...' : 'Confirm Contact Update'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Temporary Password Display Modal */}
      {tempPasswordModalOpen && tempPasswordInfo && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-indigo-900 text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-indigo-300 uppercase tracking-wider font-mono">Credentials Reset</span>
                <h3 className="text-base font-serif-civic font-bold">Temporary Staff Password</h3>
              </div>
              <button onClick={() => setTempPasswordModalOpen(false)} className="text-indigo-300 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 sm:p-6 space-y-4 text-xs overflow-y-auto grow">
              <div className="p-3 bg-rose-50 border border-rose-200 text-rose-900 rounded leading-relaxed">
                <strong>CRITICAL NOTICE:</strong> This temporary password will <strong>NEVER be shown again</strong>. Share it securely with the department head. They will be required to change it upon first login.
              </div>

              <div className="space-y-2 bg-slate-50 p-4 rounded border border-slate-200">
                <div>
                  <span className="text-slate-500 font-semibold block">Username:</span>
                  <span className="font-mono text-sm font-bold text-slate-900">{tempPasswordInfo.username}</span>
                </div>
                <div>
                  <span className="text-slate-500 font-semibold block">Temporary Password:</span>
                  <div className="flex items-center justify-between mt-1 bg-white p-2.5 rounded border border-slate-300">
                    <span className="font-mono text-sm font-bold text-indigo-900 tracking-wider">
                      {tempPasswordInfo.temporary_password}
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        navigator.clipboard.writeText(tempPasswordInfo.temporary_password);
                        alert('Temporary password copied to clipboard!');
                      }}
                      className="px-2 py-1 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 rounded text-[11px] font-semibold flex items-center space-x-1"
                    >
                      <Copy className="w-3 h-3" />
                      <span>Copy</span>
                    </button>
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setTempPasswordModalOpen(false)}
                className="w-full py-2.5 px-4 bg-indigo-900 hover:bg-indigo-950 text-white font-semibold rounded shadow-sm transition-colors"
              >
                I Have Securely Copied This Password
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Generate Partner Key Modal */}
      {newKeyModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider font-mono">External Integration</span>
                <h3 className="text-base font-serif-civic font-bold">Generate Partner API Key</h3>
              </div>
              <button onClick={() => setNewKeyModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            {createdKeyResult ? (
              <div className="p-4 sm:p-6 space-y-4 text-xs overflow-y-auto grow">
                <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 rounded leading-relaxed">
                  <strong>CRITICAL:</strong> Copy your API key now. For security purposes, it will <strong>NEVER be displayed again</strong>.
                </div>

                <div className="bg-slate-50 p-4 rounded border border-slate-200 space-y-2">
                  <div>
                    <span className="text-slate-500 font-semibold block">Client Name:</span>
                    <span className="font-bold text-slate-900">{createdKeyResult.name}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 font-semibold block">API Key:</span>
                    <div className="flex items-center justify-between mt-1 bg-white p-2.5 rounded border border-slate-300">
                      <span className="font-mono text-xs font-bold text-emerald-900 break-all select-all">
                        {createdKeyResult.api_key}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard.writeText(createdKeyResult.api_key);
                          alert('Partner API Key copied to clipboard!');
                        }}
                        className="ml-2 px-2.5 py-1 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 rounded text-[11px] font-semibold flex items-center space-x-1 shrink-0"
                      >
                        <Copy className="w-3.5 h-3.5" />
                        <span>Copy</span>
                      </button>
                    </div>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setCreatedKeyResult(null);
                    setNewKeyModalOpen(false);
                  }}
                  className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white font-semibold rounded shadow-sm transition-colors"
                >
                  Done
                </button>
              </div>
            ) : (
              <form onSubmit={handleCreatePartnerKey} className="p-4 sm:p-6 space-y-4 text-xs overflow-y-auto grow">
                <div>
                  <label className="block font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Client / Application Name <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    value={newKeyName}
                    onChange={(e) => setNewKeyName(e.target.value)}
                    placeholder="e.g. Budhanilkantha Municipality Citizen App (iOS/Android)"
                    className="w-full px-3 py-2 border border-slate-300 rounded text-xs focus:ring-1 focus:ring-[#14273E] outline-hidden"
                    required
                  />
                  <p className="mt-1 text-slate-500 text-[11px]">
                    This key grants access to <code>/api/partner/v1/</code> endpoints with a rate limit of 60 req/min.
                  </p>
                </div>

                <div className="pt-2 flex space-x-2">
                  <button
                    type="button"
                    onClick={() => setNewKeyModalOpen(false)}
                    className="w-1/3 py-2 px-3 bg-slate-200 hover:bg-slate-300 text-slate-700 font-semibold rounded transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={creatingKey}
                    className="w-2/3 py-2 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
                  >
                    {creatingKey ? 'Generating...' : 'Generate API Key'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
