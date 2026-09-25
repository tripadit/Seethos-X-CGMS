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
  Layers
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

  const fetchWhatsAppHealth = async () => {
    try {
      const res = await apiClient.get('/notifications/whatsapp/health/');
      setWhatsappHealth(res.data);
    } catch (err) {
      console.error('Failed to load WhatsApp health:', err);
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

  useEffect(() => {
    fetchWhatsAppHealth();
    apiClient.get('/config-status/')
      .then(res => {
        if (res.data && res.data.wards_are_placeholder) {
          setWardsArePlaceholder(true);
        }
      })
      .catch(() => {});
  }, []);



  // Filters for Complaints
  const [statusFilter, setStatusFilter] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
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
  const [debugOtp, setDebugOtp] = useState('');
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
        apiClient.get('/notifications/sms/credits/').catch(err => ({ data: { credits_available: null, mock: true } }))
      ]);
      setNotificationLogs(logsRes.data.results || logsRes.data);
      if (creditRes && creditRes.data) {
        setSmsCreditInfo(creditRes.data);
      }
    } catch (e) {
      console.error('Failed to load notification logs or SMS credits:', e);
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
    } else {
      fetchAllData();
    }
  }, [activeSubTab, statusFilter, deptFilter, wardFilter, manualReviewFilter, breachedFilter, unmatchedStatusFilter]);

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
      const res = await apiClient.post(`/departments/${selectedDept.id}/request-phone-change/`, {
        new_phone: newPhoneNumber.trim(),
      });
      if (res.data.debug_otp) setDebugOtp(res.data.debug_otp);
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
    <div className="max-w-7xl mx-auto px-4 py-8">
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

      {/* WhatsApp Health Alerts Banner */}
      {whatsappHealth && (!whatsappHealth.is_token_valid || (whatsappHealth.alerts && whatsappHealth.alerts.length > 0)) && (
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

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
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

              <select
                value={breachedFilter}
                onChange={(e) => setBreachedFilter(e.target.value)}
                className="p-1.5 border border-slate-300 rounded bg-white"
              >
                <option value="">SLA Status (Any)</option>
                <option value="true">Breached Overdue Only</option>
              </select>
            </div>
          </div>

          {/* Grievance Table */}
          <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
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
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                  <th className="py-3 px-4">Department Name</th>
                  <th className="py-3 px-4">Code</th>
                  <th className="py-3 px-4">Department Head</th>
                  <th className="py-3 px-4">Confirmed Contact Number</th>
                  <th className="py-3 px-4">Pending Number</th>
                  <th className="py-3 px-4">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {departments.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className="py-3 px-4 font-semibold text-slate-900">{d.name}</td>
                    <td className="py-3 px-4 font-mono text-slate-500">{d.code}</td>
                    <td className="py-3 px-4">{d.head_name || 'N/A'}</td>
                    <td className="py-3 px-4 font-mono">
                      {d.head_phone ? (
                        <span className="text-emerald-800 font-bold">{d.head_phone}</span>
                      ) : (
                        <span className="text-slate-400">None</span>
                      )}
                    </td>
                    <td className="py-3 px-4 font-mono">
                      {d.pending_phone ? (
                        <span className="bg-amber-100 text-amber-900 px-2 py-0.5 rounded font-bold">
                          {d.pending_phone} (Awaiting OTP)
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center space-x-2">
                        <button
                          onClick={() => {
                            setSelectedDept(d);
                            setNewPhoneNumber(d.head_phone || '');
                            setPhoneStep('request');
                            setPhoneChangeModalOpen(true);
                          }}
                          className="px-2.5 py-1 bg-[#14273E] text-white rounded text-[11px] font-medium hover:bg-[#0E1E31] transition-colors"
                        >
                          Change Number
                        </button>
                        <button
                          onClick={() => handleViewHistory(d)}
                          className="px-2.5 py-1 bg-white border border-slate-300 text-slate-700 rounded text-[11px] font-medium hover:bg-slate-100 transition-colors flex items-center space-x-1"
                        >
                          <History className="w-3 h-3 text-slate-500" />
                          <span>Audit Trail</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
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
            <table className="w-full text-left text-xs border-collapse">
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
              {whatsappHealth && (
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
                    {smsCreditInfo.credits_available !== undefined ? smsCreditInfo.credits_available : 'N/A'}
                  </span>
                  {smsCreditInfo.mock && (
                    <span className="px-1.5 py-0.5 bg-amber-200 text-amber-800 text-[10px] rounded uppercase font-mono font-bold">
                      Mock
                    </span>
                  )}
                </div>
              )}
              <button
                onClick={handleRefreshHealth}
                disabled={refreshingHealth}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-emerald-300 rounded text-xs font-semibold text-emerald-800 hover:bg-emerald-50 transition-colors"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>{refreshingHealth ? 'Checking...' : 'Check WhatsApp'}</span>
              </button>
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
            <table className="w-full text-left text-xs border-collapse">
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
              <table className="w-full text-left text-xs border-collapse">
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
            )}
          </div>
        </div>
      )}

      {/* Reassign Modal */}
      {reassignModalOpen && targetComplaint && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Super Admin Override</span>
                <h3 className="text-base font-serif-civic font-bold">Manual Reassignment</h3>
              </div>
              <button onClick={() => setReassignModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleReassign} className="p-6 space-y-4 text-xs">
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
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Audit Security Flow</span>
                <h3 className="text-base font-serif-civic font-bold">Update Department Contact Phone</h3>
              </div>
              <button onClick={() => setPhoneChangeModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 text-xs">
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

                  {debugOtp && (
                    <div className="p-2.5 bg-blue-50 border border-blue-200 text-blue-800 rounded flex items-center space-x-2">
                      <CheckCircle2 className="w-4 h-4 text-blue-600 shrink-0" />
                      <span>Mock OTP Code: <strong>{debugOtp}</strong></span>
                    </div>
                  )}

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
          <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full border border-[#D5D0C7] overflow-hidden">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Immutable Audit Trail</span>
                <h3 className="text-base font-serif-civic font-bold">{selectedDept.name} Contact History</h3>
              </div>
              <button onClick={() => setHistoryModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 text-xs max-h-[70vh] overflow-y-auto">
              {historyLoading ? (
                <div className="p-4 text-center text-slate-500">Loading audit history...</div>
              ) : deptHistory.length === 0 ? (
                <div className="p-4 text-center text-slate-500">No phone modifications logged for this department yet.</div>
              ) : (
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-slate-100 text-slate-700 font-semibold border-b border-slate-200">
                      <th className="py-2 px-3">Timestamp</th>
                      <th className="py-2 px-3">Old Phone</th>
                      <th className="py-2 px-3">New Phone</th>
                      <th className="py-2 px-3">Initiated By</th>
                      <th className="py-2 px-3">Status</th>
                      <th className="py-2 px-3">Confirmed At</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {deptHistory.map((h) => (
                      <tr key={h.id}>
                        <td className="py-2 px-3 font-mono text-[11px] text-slate-600">
                          {h.timestamp?.slice(0, 16).replace('T', ' ')}
                        </td>
                        <td className="py-2 px-3 font-mono text-slate-500">{h.old_phone || '—'}</td>
                        <td className="py-2 px-3 font-mono font-bold text-slate-900">{h.new_phone}</td>
                        <td className="py-2 px-3">{h.changed_by_name || 'Admin'}</td>
                        <td className="py-2 px-3">
                          <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            h.status === 'CONFIRMED' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                          }`}>
                            {h.status}
                          </span>
                        </td>
                        <td className="py-2 px-3 font-mono text-[11px] text-slate-600">
                          {h.confirmed_at?.slice(0, 16).replace('T', ' ') || 'Pending'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Edit Category Modal */}
      {editCategoryModalOpen && editingCategory && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Rule Engine Configuration</span>
                <h3 className="text-base font-serif-civic font-bold">Edit Category: {editingCategory.name}</h3>
              </div>
              <button onClick={() => setEditCategoryModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveCategory} className="p-6 space-y-4 text-xs">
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
          <div className="bg-white rounded-lg shadow-xl max-w-lg w-full border border-[#D5D0C7] overflow-hidden">
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between">
              <div>
                <span className="text-[10px] text-slate-400 uppercase tracking-wider">Super Admin Assignment</span>
                <h3 className="text-base font-serif-civic font-bold">Assign WhatsApp Reply to Grievance</h3>
              </div>
              <button onClick={() => setAssignModalOpen(false)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleAssignUnmatched} className="p-6 space-y-4 text-xs">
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
    </div>
  );
}
