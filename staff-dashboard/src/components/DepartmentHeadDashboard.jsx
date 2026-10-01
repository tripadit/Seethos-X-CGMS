import React, { useState, useEffect, useMemo } from 'react';
import apiClient from '../api';
import GrievanceMap from './GrievanceMap';
import {
  Clock,
  AlertTriangle,
  CheckCircle2,
  Send,
  Upload,
  Split,
  Layers,
  MessageSquare,
  FileText,
  X,
  RefreshCw,
  MapPin,
  Filter
} from 'lucide-react';

export default function DepartmentHeadDashboard({ user }) {
  const [complaints, setComplaints] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedComplaint, setSelectedComplaint] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  // Filter & Sorting state
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [wardFilter, setWardFilter] = useState('ALL');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [sortBy, setSortBy] = useState('SLA_ASC');

  // Status update state
  const [newStatus, setNewStatus] = useState('');
  const [resolutionNotes, setResolutionNotes] = useState('');
  const [resolutionProof, setResolutionProof] = useState(null);
  const [statusUpdating, setStatusUpdating] = useState(false);

  // Reply state
  const [rawReplyText, setRawReplyText] = useState('');
  const [replySubmitting, setReplySubmitting] = useState(false);

  // Split state
  const [splitReason, setSplitReason] = useState('');
  const [splittingId, setSplittingId] = useState(null);

  const fetchComplaints = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/grievances/');
      setComplaints(res.data.results || res.data);
    } catch (err) {
      console.error('Failed to load department complaints:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchComplaints();
  }, []);

  const openDetail = async (complaintId) => {
    setDetailLoading(true);
    try {
      const res = await apiClient.get(`/grievances/${complaintId}/`);
      setSelectedComplaint(res.data);
      setNewStatus(res.data.status);
      setResolutionNotes(res.data.resolution_notes || '');
    } catch (e) {
      alert('Could not fetch complaint details.');
    } finally {
      setDetailLoading(false);
    }
  };

  const handleUpdateStatus = async (e) => {
    e.preventDefault();
    if (!selectedComplaint) return;
    setStatusUpdating(true);

    const formData = new FormData();
    formData.append('status', newStatus);
    if (resolutionNotes) formData.append('resolution_notes', resolutionNotes);
    if (resolutionProof) formData.append('resolution_proof', resolutionProof);

    try {
      const res = await apiClient.patch(`/grievances/${selectedComplaint.id}/update-status/`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setSelectedComplaint(res.data);
      setResolutionProof(null);
      fetchComplaints();
      alert('Grievance status successfully updated.');
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to update status.');
    } finally {
      setStatusUpdating(false);
    }
  };

  const handleAddReply = async (e) => {
    e.preventDefault();
    if (!selectedComplaint || !rawReplyText.trim()) return;
    setReplySubmitting(true);

    try {
      await apiClient.post(`/grievances/${selectedComplaint.id}/add-reply/`, {
        raw_text: rawReplyText.trim(),
      });
      setRawReplyText('');
      openDetail(selectedComplaint.id);
      fetchComplaints();
      alert('Department reply submitted. Direct notification dispatched to citizen.');
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to submit reply.');
    } finally {
      setReplySubmitting(false);
    }
  };

  const handleSplitDuplicate = async (linkId) => {
    const reason = prompt('Please enter the reason why this complaint is not a duplicate and should route independently:');
    if (reason === null) return; // cancelled

    try {
      await apiClient.post(`/grievances/links/${linkId}/split/`, { reason });
      alert('Duplicate complaint has been split into an independent work order.');
      openDetail(selectedComplaint.id);
      fetchComplaints();
    } catch (err) {
      alert('Failed to split duplicate.');
    }
  };

  // Unique categories for filtering
  const uniqueCategories = useMemo(() => {
    return Array.from(new Set(complaints.map(c => c.category_name).filter(Boolean))).sort();
  }, [complaints]);

  // Filtered & Sorted complaints
  const filteredComplaints = useMemo(() => {
    return complaints.filter(c => {
      if (statusFilter !== 'ALL' && c.status !== statusFilter) return false;
      if (wardFilter !== 'ALL' && String(c.ward_number) !== String(wardFilter)) return false;
      if (categoryFilter !== 'ALL' && (c.category_name || '') !== categoryFilter) return false;
      if (overdueOnly && !(c.is_resolution_breached || c.is_reply_breached)) return false;
      return true;
    }).sort((a, b) => {
      if (sortBy === 'SLA_ASC') {
        const aBreached = a.is_resolution_breached || a.is_reply_breached;
        const bBreached = b.is_resolution_breached || b.is_reply_breached;
        if (aBreached && !bBreached) return -1;
        if (!aBreached && bBreached) return 1;
        if (a.resolution_deadline && b.resolution_deadline) {
          return new Date(a.resolution_deadline) - new Date(b.resolution_deadline);
        }
        if (a.resolution_deadline && !b.resolution_deadline) return -1;
        if (!a.resolution_deadline && b.resolution_deadline) return 1;
        return new Date(b.created_at) - new Date(a.created_at);
      }
      return new Date(b.created_at) - new Date(a.created_at);
    });
  }, [complaints, statusFilter, wardFilter, categoryFilter, overdueOnly, sortBy]);

  // Metrics
  const totalCount = complaints.length;
  const inProgressCount = complaints.filter(c => c.status === 'IN_PROGRESS' || c.status === 'ASSIGNED').length;
  const resolvedCount = complaints.filter(c => c.status === 'RESOLVED' || c.status === 'CLOSED').length;
  const breachedCount = complaints.filter(c => c.is_resolution_breached || c.is_reply_breached).length;

  return (
    <div className="max-w-7xl mx-auto px-3 sm:px-4 py-4 sm:py-8">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between pb-6 border-b border-slate-200 mb-6 gap-3">
        <div>
          <h2 className="text-2xl font-serif-civic font-bold text-[#14273E]">
            {user.department?.name || 'Department Operations'}
          </h2>
          <p className="text-xs text-slate-500">
            Head of Department: {user.first_name} {user.last_name} • Direct Phone: {user.department?.head_phone || 'Unconfirmed'}
          </p>
        </div>
        <button
          onClick={fetchComplaints}
          className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border border-slate-300 rounded text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shrink-0"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh Queue</span>
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
        <div className="bg-white p-4 rounded-lg border border-[#D5D0C7] shadow-xs">
          <span className="text-xs text-slate-500 font-semibold uppercase tracking-wider block">Assigned Total</span>
          <div className="text-2xl font-bold text-slate-800 mt-1">{totalCount}</div>
        </div>
        <div className="bg-white p-4 rounded-lg border border-[#D5D0C7] shadow-xs">
          <span className="text-xs text-slate-500 font-semibold uppercase tracking-wider block">Active / In Progress</span>
          <div className="text-2xl font-bold text-blue-700 mt-1">{inProgressCount}</div>
        </div>
        <div className="bg-white p-4 rounded-lg border border-[#D5D0C7] shadow-xs">
          <span className="text-xs text-slate-500 font-semibold uppercase tracking-wider block">Resolved</span>
          <div className="text-2xl font-bold text-emerald-700 mt-1">{resolvedCount}</div>
        </div>
        <div className="bg-white p-4 rounded-lg border border-[#D5D0C7] shadow-xs">
          <span className="text-xs text-slate-500 font-semibold uppercase tracking-wider block">SLA Breached</span>
          <div className="text-2xl font-bold text-red-700 mt-1">{breachedCount}</div>
        </div>
      </div>

      {/* Complaints Table */}
      <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs overflow-hidden">
        <div className="p-4 border-b border-slate-200 bg-slate-50 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div>
            <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
              Operational Grievance Docket
            </h3>
            <span className="text-xs text-slate-500">
              Showing {filteredComplaints.length} of {complaints.length} Records
            </span>
          </div>

          {/* Filter & Sort Controls */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {/* Status Filter */}
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-2 py-1 border border-slate-300 rounded bg-white font-medium text-slate-700"
            >
              <option value="ALL">All Statuses</option>
              <option value="ASSIGNED">Assigned</option>
              <option value="IN_PROGRESS">In Progress</option>
              <option value="RESOLVED">Resolved</option>
              <option value="CLOSED">Closed</option>
            </select>

            {/* Ward Filter */}
            <select
              value={wardFilter}
              onChange={(e) => setWardFilter(e.target.value)}
              className="px-2 py-1 border border-slate-300 rounded bg-white font-medium text-slate-700"
            >
              <option value="ALL">All Wards</option>
              {Array.from({ length: 13 }, (_, i) => i + 1).map((w) => (
                <option key={w} value={String(w)}>Ward {w}</option>
              ))}
            </select>

            {/* Category Filter */}
            {uniqueCategories.length > 0 && (
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="px-2 py-1 border border-slate-300 rounded bg-white font-medium text-slate-700 max-w-[150px] truncate"
              >
                <option value="ALL">All Categories</option>
                {uniqueCategories.map((cat) => (
                  <option key={cat} value={cat}>{cat}</option>
                ))}
              </select>
            )}

            {/* Overdue Checkbox */}
            <label className="flex items-center space-x-1.5 px-2 py-1 border border-slate-300 rounded bg-white cursor-pointer select-none text-slate-700">
              <input
                type="checkbox"
                checked={overdueOnly}
                onChange={(e) => setOverdueOnly(e.target.checked)}
                className="rounded text-red-600 focus:ring-red-500"
              />
              <span className={overdueOnly ? 'text-red-700 font-bold' : ''}>Overdue Only</span>
            </label>

            {/* Sort Dropdown */}
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="px-2 py-1 border border-slate-300 rounded bg-white font-medium text-slate-700"
            >
              <option value="SLA_ASC">Sort: Urgent SLA First</option>
              <option value="NEWEST">Sort: Newest First</option>
            </select>
          </div>
        </div>

        {loading ? (
          <div className="p-8 text-center text-xs text-slate-500">Loading complaints...</div>
        ) : filteredComplaints.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">
            {complaints.length === 0
              ? 'No grievances currently assigned to your department.'
              : 'No grievances match the selected filters.'}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[650px] text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-100 text-slate-600 font-semibold border-b border-slate-200">
                  <th className="py-3 px-4">Token</th>
                  <th className="py-3 px-4">Subject</th>
                  <th className="py-3 px-4">Ward</th>
                  <th className="py-3 px-4">Priority</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Resolution SLA</th>
                  <th className="py-3 px-4">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {filteredComplaints.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4 font-mono font-bold text-slate-900">{c.token}</td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-800 line-clamp-1">{c.title}</div>
                      <div className="text-slate-500 text-[11px]">{c.citizen_phone}</div>
                    </td>
                    <td className="py-3 px-4">Ward {c.ward_number || 'N/A'}</td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        c.priority === 'CRITICAL' ? 'bg-red-100 text-red-800' :
                        c.priority === 'HIGH' ? 'bg-orange-100 text-orange-800' :
                        c.priority === 'MEDIUM' ? 'bg-blue-100 text-blue-800' :
                        'bg-slate-100 text-slate-700'
                      }`}>
                        {c.priority}
                      </span>
                    </td>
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
                      {c.is_resolution_breached ? (
                        <span className="text-red-700 font-bold flex items-center space-x-1">
                          <AlertTriangle className="w-3.5 h-3.5" />
                          <span>BREACHED</span>
                        </span>
                      ) : c.resolution_deadline ? (
                        <span className="text-slate-600 font-mono text-[11px]">
                          {c.resolution_deadline?.slice(0, 16).replace('T', ' ')}
                        </span>
                      ) : (
                        <span className="text-slate-400">N/A</span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <button
                        onClick={() => openDetail(c.id)}
                        className="px-2.5 py-1 bg-[#14273E] hover:bg-[#0E1E31] text-white rounded text-[11px] font-medium transition-colors"
                      >
                        Manage
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Detail & Action Modal Drawer */}
      {selectedComplaint && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-3xl w-full border border-[#D5D0C7] max-h-[90vh] flex flex-col">
            {/* Drawer Header */}
            <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
              <div>
                <span className="text-xs text-slate-400 uppercase tracking-wider">Complaint Action Console</span>
                <h3 className="text-lg font-mono font-bold">{selectedComplaint.token}</h3>
              </div>
              <button onClick={() => setSelectedComplaint(null)} className="text-slate-400 hover:text-white p-1">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 sm:p-6 space-y-6 overflow-y-auto grow">
              {/* Summary */}
              <div className="bg-slate-50 p-4 rounded border border-slate-200 text-xs">
                <h4 className="text-sm font-bold text-slate-900 mb-1">{selectedComplaint.title}</h4>
                <p className="text-slate-700 leading-relaxed mb-3">{selectedComplaint.description}</p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-slate-600 border-t border-slate-200 pt-2 text-[11px]">
                  <div>Citizen: <strong>{selectedComplaint.citizen_name}</strong> ({selectedComplaint.citizen_phone})</div>
                  <div>Ward: <strong>Ward {selectedComplaint.effective_ward?.number}</strong></div>
                  <div>Priority: <strong>{selectedComplaint.priority}</strong></div>
                </div>
              </div>

              {/* Reported Location Map */}
              {selectedComplaint.latitude && selectedComplaint.longitude && (
                <div className="border border-slate-200 rounded p-4">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center space-x-1.5">
                      <MapPin className="w-4 h-4 text-blue-700" />
                      <span>Reported Location (Ward {selectedComplaint.effective_ward?.number || 'Detected'})</span>
                    </span>
                    <span className="text-[11px] font-mono text-slate-500">
                      {Number(selectedComplaint.latitude).toFixed(5)}, {Number(selectedComplaint.longitude).toFixed(5)}
                    </span>
                  </div>
                  <GrievanceMap
                    initialLat={Number(selectedComplaint.latitude)}
                    initialLng={Number(selectedComplaint.longitude)}
                    interactive={false}
                    height="200px"
                  />
                </div>
              )}

              {/* Status Update Form */}
              <div className="border border-slate-200 rounded p-4">
                <h4 className="text-xs font-bold uppercase text-slate-800 mb-3 tracking-wider">
                  Update Workflow Status
                </h4>
                <form onSubmit={handleUpdateStatus} className="space-y-3 text-xs">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block font-semibold text-slate-600 mb-1">Status</label>
                      <select
                        value={newStatus}
                        onChange={(e) => setNewStatus(e.target.value)}
                        className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white"
                      >
                        <option value="IN_PROGRESS">In Progress</option>
                        <option value="RESOLVED">Resolved</option>
                        <option value="CLOSED">Closed</option>
                      </select>
                    </div>

                    <div>
                      <label className="block font-semibold text-slate-600 mb-1">Upload Resolution Proof</label>
                      <input
                        type="file"
                        onChange={(e) => setResolutionProof(e.target.files[0] || null)}
                        className="w-full text-xs text-slate-500 file:mr-2 file:py-1 file:px-2 file:rounded file:border-0 file:text-xs file:bg-slate-100 file:text-slate-700 hover:file:bg-slate-200"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block font-semibold text-slate-600 mb-1">Field Resolution Notes</label>
                    <textarea
                      rows={2}
                      value={resolutionNotes}
                      onChange={(e) => setResolutionNotes(e.target.value)}
                      placeholder="e.g. Repaired 4m asphalt section with standard cold mix."
                      className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={statusUpdating}
                    className="px-4 py-2 bg-[#1F5E39] hover:bg-[#184E2E] text-white font-semibold rounded transition-colors disabled:opacity-50"
                  >
                    {statusUpdating ? 'Saving...' : 'Confirm Status Update'}
                  </button>
                </form>
              </div>

              {/* Submit Department Reply (Direct Words, No AI) */}
              <div className="border border-slate-200 rounded p-4">
                <div className="flex items-center space-x-1.5 mb-2 text-slate-800">
                  <MessageSquare className="w-4 h-4 text-blue-700" />
                  <h4 className="text-xs font-bold uppercase tracking-wider">
                    Submit Department Reply
                  </h4>
                </div>
                
                {/* Prominent Exact Text Notice */}
                <div className="bg-amber-50 border border-amber-300 rounded p-2.5 text-xs text-amber-900 font-semibold mb-3 flex items-center space-x-2">
                  <span className="w-2 h-2 rounded-full bg-amber-600 inline-block shrink-0"></span>
                  <span>This message will be sent to the citizen exactly as you write it.</span>
                </div>

                <form onSubmit={handleAddReply} className="space-y-3 text-xs">
                  <textarea
                    rows={3}
                    value={rawReplyText}
                    onChange={(e) => setRawReplyText(e.target.value)}
                    placeholder="e.g. Work order #402 dispatched with 3-man crew; road surface prep in progress."
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded font-normal"
                    required
                  />
                  <button
                    type="submit"
                    disabled={replySubmitting}
                    className="px-4 py-2 bg-[#14273E] hover:bg-[#0E1E31] text-white font-semibold rounded transition-colors disabled:opacity-50 flex items-center space-x-1.5"
                  >
                    <Send className="w-3.5 h-3.5" />
                    <span>{replySubmitting ? 'Submitting...' : 'Send Reply to Citizen'}</span>
                  </button>
                </form>

                {/* Reply Logs */}
                {selectedComplaint.replies && selectedComplaint.replies.length > 0 && (
                  <div className="mt-4 pt-3 border-t border-slate-200 space-y-2">
                    <span className="text-[11px] font-bold text-slate-600 uppercase tracking-wider block">
                      Prior Responses Sent to Citizen:
                    </span>
                    {selectedComplaint.replies.map((r) => (
                      <div key={r.id} className="p-2.5 bg-slate-50 rounded border border-slate-200 text-xs">
                        <div className="text-[10px] text-slate-500 flex justify-between mb-1">
                          <span className="font-semibold text-slate-700">By: {r.author_name}</span>
                          <span>{r.created_at?.slice(0, 16).replace('T', ' ')}</span>
                        </div>
                        <div className="text-slate-800 text-xs leading-relaxed whitespace-pre-wrap">{r.raw_text}</div>
                      </div>
                    ))}
                  </div>
                )}

                {/* WhatsApp Dispatches & Delivery Status */}
                {selectedComplaint.outbound_whatsapp_messages && selectedComplaint.outbound_whatsapp_messages.length > 0 && (
                  <div className="mt-4 pt-3 border-t border-slate-200 space-y-2">
                    <span className="text-[11px] font-bold text-slate-600 uppercase tracking-wider block">
                      WhatsApp Notifications & Delivery Status:
                    </span>
                    {selectedComplaint.outbound_whatsapp_messages.map((m) => (
                      <div key={m.id} className="p-2.5 bg-slate-50 rounded border border-slate-200 text-xs flex items-center justify-between">
                        <div>
                          <span className="font-semibold text-slate-800">{m.message_type}</span>
                          <span className="text-slate-500 ml-2 font-mono text-[11px]">{m.recipient}</span>
                        </div>
                        <div className="flex items-center space-x-1.5">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                            m.delivery_status === 'READ' ? 'bg-emerald-100 text-emerald-800' :
                            m.delivery_status === 'DELIVERED' ? 'bg-blue-100 text-blue-800' :
                            m.delivery_status === 'FAILED' ? 'bg-red-100 text-red-800' :
                            'bg-slate-200 text-slate-700'
                          }`}>
                            {m.delivery_status}
                          </span>
                          {m.fallback_sms_triggered && (
                            <span className="px-1.5 py-0.5 bg-purple-100 text-purple-800 text-[10px] rounded font-bold uppercase">
                              SMS Fallback
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Linked Duplicate Grievances & Split Action */}
              <div className="border border-slate-200 rounded p-4">
                <div className="flex items-center space-x-1.5 mb-2 text-slate-800">
                  <Layers className="w-4 h-4 text-amber-600" />
                  <h4 className="text-xs font-bold uppercase tracking-wider">
                    Linked Duplicate Grievances ({selectedComplaint.linked_duplicates?.length || 0})
                  </h4>
                </div>

                {selectedComplaint.linked_duplicates && selectedComplaint.linked_duplicates.length > 0 ? (
                  <div className="space-y-2">
                    {selectedComplaint.linked_duplicates.map((dup) => (
                      <div key={dup.link_id} className="p-3 bg-amber-50/50 border border-amber-200 rounded flex items-center justify-between text-xs">
                        <div>
                          <span className="font-mono font-bold text-slate-900">{dup.token}</span>
                          <p className="text-slate-600 text-[11px]">{dup.title}</p>
                          <span className="text-[10px] text-slate-500">
                            Similarity Match: {(dup.similarity_score * 100).toFixed(0)}%
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleSplitDuplicate(dup.link_id)}
                          className="flex items-center space-x-1 px-3 py-1.5 bg-white border border-amber-300 hover:bg-amber-100 text-amber-900 rounded text-xs font-semibold transition-colors"
                        >
                          <Split className="w-3.5 h-3.5 text-amber-700" />
                          <span>Not Duplicate (Split)</span>
                        </button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500 italic">No duplicates linked to this grievance.</p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
