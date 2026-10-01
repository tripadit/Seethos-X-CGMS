import React, { useState, useEffect } from 'react';
import apiClient from '../api';
import { useI18n } from '../i18n';
import FeedbackModal from './FeedbackModal';
import ReopenModal from './ReopenModal';
import GrievanceMap from './GrievanceMap';
import {
  Search,
  CheckCircle2,
  Clock,
  Building2,
  MapPin,
  Layers,
  RotateCcw,
  Star,
  FileText,
  AlertCircle,
  MessageSquare
} from 'lucide-react';

const STATUS_ORDER = ['SUBMITTED', 'UNDER_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED'];

const STATUS_LABELS = {
  SUBMITTED: 'Submitted',
  UNDER_REVIEW: 'Under Review',
  ASSIGNED: 'Assigned',
  IN_PROGRESS: 'In Progress',
  RESOLVED: 'Resolved',
  CLOSED: 'Closed',
};

export default function TrackGrievance({ initialToken = '' }) {
  const { t } = useI18n();
  const [tokenInput, setTokenInput] = useState(initialToken);
  const [complaint, setComplaint] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Modals
  const [showFeedbackModal, setShowFeedbackModal] = useState(false);
  const [showReopenModal, setShowReopenModal] = useState(false);

  useEffect(() => {
    if (initialToken) {
      setTokenInput(initialToken);
      fetchComplaint(initialToken);
    }
  }, [initialToken]);

  const fetchComplaint = async (tokenToFetch) => {
    const clean = (tokenToFetch || tokenInput).trim();
    if (!clean) return;

    setLoading(true);
    setError('');
    try {
      const res = await apiClient.get(`/grievances/track/${clean}/`);
      setComplaint(res.data);
    } catch (err) {
      setComplaint(null);
      setError('No grievance found matching this tracking token. Please verify the code.');
    } finally {
      setLoading(false);
    }
  };

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    fetchComplaint();
  };

  const getStatusStepIndex = (status) => {
    const idx = STATUS_ORDER.indexOf(status);
    return idx === -1 ? 0 : idx;
  };

  return (
    <div className="max-w-3xl mx-auto py-5 sm:py-8 px-3 sm:px-4">
      {/* Search Header */}
      <div className="mb-6">
        <h2 className="text-2xl md:text-3xl font-serif-civic font-bold text-[#14273E] tracking-tight mb-2">
          {t('track_heading')}
        </h2>
        <p className="text-sm text-slate-600">
          {t('track_desc')}
        </p>
      </div>

      {/* Search Bar */}
      <form onSubmit={handleSearchSubmit} className="mb-8">
        <div className="flex rounded-md shadow-xs border border-[#D5D0C7] bg-white overflow-hidden">
          <div className="relative grow">
            <Search className="w-5 h-5 text-slate-400 absolute left-3.5 top-3.5" />
            <input
              type="text"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value.toUpperCase())}
              placeholder={t('token_placeholder')}
              className="w-full pl-11 pr-4 py-3 text-sm font-mono tracking-wider focus:outline-hidden"
              required
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="px-6 py-3 bg-[#14273E] hover:bg-[#0E1E31] text-white text-sm font-semibold transition-colors disabled:opacity-50 shrink-0"
          >
            {loading ? 'Searching...' : t('track_btn')}
          </button>
        </div>
      </form>

      {error && (
        <div className="p-4 bg-red-50 border border-red-200 text-red-700 text-xs rounded-md mb-6 flex items-center space-x-2">
          <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {complaint && (
        <div className="space-y-6">
          {/* Main Status & Token Card */}
          <div className="bg-white rounded-lg border border-[#D5D0C7] p-4 sm:p-6 shadow-xs">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between pb-4 border-b border-slate-200 gap-2">
              <div>
                <span className="text-xs uppercase font-semibold text-slate-500 tracking-wider">
                  Tracking Registry Ref
                </span>
                <h3 className="text-xl font-mono font-bold text-[#14273E]">{complaint.token}</h3>
              </div>
              <div className="flex items-center space-x-2">
                {complaint.is_duplicate && (
                  <span className="px-2.5 py-1 text-xs font-semibold rounded bg-amber-100 text-amber-800 border border-amber-300 flex items-center space-x-1">
                    <Layers className="w-3.5 h-3.5" />
                    <span>Linked Duplicate</span>
                  </span>
                )}
                <span className={`px-3 py-1 text-xs font-bold rounded uppercase tracking-wider ${
                  complaint.status === 'RESOLVED'
                    ? 'bg-emerald-100 text-emerald-800 border border-emerald-300'
                    : complaint.status === 'CLOSED'
                    ? 'bg-slate-100 text-slate-800 border border-slate-300'
                    : 'bg-blue-100 text-blue-800 border border-blue-300'
                }`}>
                  {STATUS_LABELS[complaint.status] || complaint.status}
                </span>
              </div>
            </div>

            {/* Grievance Core Details */}
            <div className="py-4 border-b border-slate-200">
              <h4 className="text-lg font-bold text-slate-900 mb-1">{complaint.title}</h4>
              <p className="text-xs text-slate-600 leading-relaxed whitespace-pre-wrap">{complaint.description}</p>
            </div>

            {/* Meta attributes */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-4 text-xs">
              <div>
                <span className="text-slate-400 block mb-0.5">Category</span>
                <span className="font-semibold text-slate-800">{complaint.category_name || 'N/A'}</span>
              </div>
              <div>
                <span className="text-slate-400 block mb-0.5">Assigned Department</span>
                <span className="font-semibold text-slate-800 flex items-center space-x-1">
                  <Building2 className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                  <span className="truncate">{complaint.department_name || 'Super Admin Queue'}</span>
                </span>
              </div>
              <div>
                <span className="text-slate-400 block mb-0.5">Ward Location</span>
                <span className="font-semibold text-slate-800 flex items-center space-x-1">
                  <MapPin className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                  <span>Ward {complaint.ward_number || 'Pending'} ({complaint.ward_name || ''})</span>
                </span>
              </div>
              <div>
                <span className="text-slate-400 block mb-0.5">Date Registered</span>
                <span className="font-semibold text-slate-800">{complaint.created_at?.slice(0, 10)}</span>
              </div>
            </div>

            {/* Reported Location Map */}
            {complaint.latitude && complaint.longitude && (
              <div className="pt-4 border-t border-slate-200">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold text-slate-700 flex items-center space-x-1.5">
                    <MapPin className="w-3.5 h-3.5 text-blue-600" />
                    <span>Reported Location (Ward {complaint.ward_number || 'Detected'})</span>
                  </span>
                  <span className="text-[11px] font-mono text-slate-500">
                    {Number(complaint.latitude).toFixed(5)}, {Number(complaint.longitude).toFixed(5)}
                  </span>
                </div>
                <div className="rounded-md overflow-hidden border border-[#D5D0C7]">
                  <GrievanceMap
                    initialLat={Number(complaint.latitude)}
                    initialLng={Number(complaint.longitude)}
                    interactive={false}
                    height="220px"
                  />
                </div>
              </div>
            )}
          </div>

          {/* Lifecycle Progression Timeline */}
          <div className="bg-white rounded-lg border border-[#D5D0C7] p-4 sm:p-6 shadow-xs">
            <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider mb-6">
              {t('timeline_title')}
            </h4>
            <div className="relative">
              <div className="overflow-x-auto pb-2">
                <div className="flex items-center min-w-[500px] justify-between relative">
                  {/* Connecting Line */}
                  <div className="absolute top-3.5 left-4 right-4 h-0.5 bg-slate-200 -z-0" />
                  
                  {STATUS_ORDER.map((st, i) => {
                    const currentIdx = getStatusStepIndex(complaint.status);
                    const isDone = i <= currentIdx;
                    const isCurrent = i === currentIdx;

                    return (
                      <div key={st} className="flex flex-col items-center z-10 bg-white px-2">
                        <div className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold transition-all ${
                          isCurrent
                            ? 'bg-[#14273E] text-white ring-4 ring-slate-200'
                            : isDone
                            ? 'bg-emerald-600 text-white'
                            : 'bg-slate-100 text-slate-400 border border-slate-300'
                        }`}>
                          {isDone ? '✓' : i + 1}
                        </div>
                        <span className={`text-[11px] mt-2 font-medium tracking-tight text-center ${
                          isCurrent ? 'text-[#14273E] font-bold' : isDone ? 'text-slate-800' : 'text-slate-400'
                        }`}>
                          {STATUS_LABELS[st]}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>

          {/* Department Status Updates (Direct Words, No AI) */}
          <div className="bg-white rounded-lg border border-[#D5D0C7] p-4 sm:p-6 shadow-xs">
            <div className="flex items-center space-x-2 mb-4">
              <MessageSquare className="w-4 h-4 text-blue-700" />
              <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider">
                {t('dept_updates_title')}
              </h4>
            </div>

            {complaint.replies && complaint.replies.length > 0 ? (
              <div className="space-y-3">
                {complaint.replies.map((r) => (
                  <div key={r.id} className="p-3.5 bg-[#F8F7F4] border border-[#E2DFD8] rounded-md text-xs">
                    <div className="flex items-center justify-between text-slate-500 mb-1">
                      <span className="font-semibold text-slate-800">{r.department}</span>
                      <span>{r.created_at?.slice(0, 16).replace('T', ' ')}</span>
                    </div>
                    <p className="text-slate-700 leading-relaxed font-normal">{r.message}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500 italic py-2">
                {t('no_updates_yet')}
              </p>
            )}
          </div>

          {/* Resolution & Reopen Section */}
          {complaint.status === 'RESOLVED' && (
            <div className="bg-emerald-50/60 rounded-lg border border-emerald-200 p-4 sm:p-6 shadow-xs space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-2 text-emerald-900 font-bold text-sm">
                  <CheckCircle2 className="w-5 h-5 text-emerald-700" />
                  <span>Resolution Details Confirmed</span>
                </div>
                <span className="text-xs text-slate-500">
                  Resolved on: {complaint.resolved_at?.slice(0, 16).replace('T', ' ')}
                </span>
              </div>

              {complaint.resolution_notes && (
                <div className="text-xs text-slate-700 bg-white p-3 rounded border border-emerald-200">
                  <span className="font-semibold text-slate-900 block mb-0.5">Field Inspection Notes:</span>
                  {complaint.resolution_notes}
                </div>
              )}

              {complaint.resolution_proof && (
                <div>
                  <span className="text-xs font-semibold text-slate-700 block mb-1">
                    {t('resolution_proof_title')}:
                  </span>
                  <a
                    href={complaint.resolution_proof}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center space-x-1.5 text-xs text-blue-700 underline font-medium"
                  >
                    <FileText className="w-3.5 h-3.5" />
                    <span>View Resolution Proof Document / Image</span>
                  </a>
                </div>
              )}

              {/* Citizen Rating / Feedback */}
              <div className="pt-2 border-t border-emerald-200 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                {complaint.citizen_rating ? (
                  <div className="flex items-center space-x-2 text-xs">
                    <span className="text-slate-600">Your Rating:</span>
                    <div className="flex items-center text-amber-500">
                      {[...Array(complaint.citizen_rating)].map((_, i) => (
                        <Star key={i} className="w-4 h-4 fill-amber-400" />
                      ))}
                    </div>
                  </div>
                ) : (
                  <button
                    onClick={() => setShowFeedbackModal(true)}
                    className="px-3.5 py-1.5 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold rounded transition-colors"
                  >
                    Rate Resolution Quality
                  </button>
                )}

                {/* Reopen Action (Only if can_reopen is true!) */}
                {complaint.can_reopen && (
                  <div className="flex items-center space-x-2">
                    <button
                      onClick={() => setShowReopenModal(true)}
                      className="flex items-center space-x-1.5 px-3 py-1.5 bg-[#B93822] hover:bg-[#9B2C19] text-white text-xs font-semibold rounded transition-colors"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      <span>{t('reopen_btn')}</span>
                    </button>
                    <span className="text-[11px] text-slate-500">
                      ({complaint.reopen_window_days_remaining}d window remaining)
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Modals */}
      {complaint && (
        <>
          <FeedbackModal
            isOpen={showFeedbackModal}
            onClose={() => setShowFeedbackModal(false)}
            token={complaint.token}
            onFeedbackSubmitted={() => fetchComplaint(complaint.token)}
          />
          <ReopenModal
            isOpen={showReopenModal}
            onClose={() => setShowReopenModal(false)}
            token={complaint.token}
            daysRemaining={complaint.reopen_window_days_remaining}
            onReopened={() => fetchComplaint(complaint.token)}
          />
        </>
      )}
    </div>
  );
}
