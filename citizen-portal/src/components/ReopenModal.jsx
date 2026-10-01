import React, { useState } from 'react';
import apiClient from '../api';
import { useI18n } from '../i18n';
import { X, RotateCcw, AlertTriangle } from 'lucide-react';

export default function ReopenModal({ isOpen, onClose, token, daysRemaining, onReopened }) {
  const { t } = useI18n();
  const [reason, setReason] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!reason.trim()) {
      setError('Please provide a reason explaining why the grievance needs to be reopened.');
      return;
    }

    setLoading(true);
    setError('');

    try {
      await apiClient.post(`/grievances/${token}/reopen/`, { reason: reason.trim() });
      onReopened();
      onClose();
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to reopen grievance.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
        <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
          <div className="flex items-center space-x-2">
            <RotateCcw className="w-5 h-5 text-amber-400" />
            <h3 className="text-base font-serif-civic font-bold">{t('reopen_title')}</h3>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white p-1">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4 overflow-y-auto grow">
          <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 rounded text-xs leading-relaxed">
            <div className="font-bold mb-1">Administrative Reopen Window: Active</div>
            You have <strong>{daysRemaining} days</strong> remaining to reopen this resolved grievance. Reopening will return it to municipal review for immediate departmental follow-up.
          </div>

          {error && (
            <div className="p-3 bg-red-50 text-red-700 text-xs rounded border border-red-200 flex items-center space-x-2">
              <AlertTriangle className="w-4 h-4 text-red-600 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              Reason for Reopening <span className="text-red-500">*</span>
            </label>
            <textarea
              rows={4}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. The pothole was only filled with sand and washed away after the first rain."
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden"
              required
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 bg-[#B93822] hover:bg-[#9B2C19] text-white text-xs font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
          >
            {loading ? 'Reopening...' : t('reopen_btn')}
          </button>
        </form>
      </div>
    </div>
  );
}
