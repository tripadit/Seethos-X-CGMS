import React, { useState } from 'react';
import apiClient from '../api';
import { useI18n } from '../i18n';
import { X, Star, AlertCircle, CheckCircle2 } from 'lucide-react';

export default function FeedbackModal({ isOpen, onClose, token, onFeedbackSubmitted }) {
  const { t } = useI18n();
  const [rating, setRating] = useState(5);
  const [feedback, setFeedback] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      await apiClient.post(`/grievances/${token}/feedback/`, {
        rating,
        feedback,
      });
      onFeedbackSubmitted();
      onClose();
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to submit feedback.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden max-h-[90vh] flex flex-col">
        <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between shrink-0">
          <h3 className="text-base font-serif-civic font-bold">{t('feedback_title')}</h3>
          <button onClick={onClose} className="text-slate-400 hover:text-white p-1">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4 overflow-y-auto grow">
          <p className="text-xs text-slate-600 leading-relaxed">
            {t('feedback_desc')} (Grievance #{token})
          </p>

          {error && (
            <div className="p-3 bg-red-50 text-red-700 text-xs rounded border border-red-200 flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-2">
              Service Rating (1 to 5 Stars)
            </label>
            <div className="flex items-center space-x-2">
              {[1, 2, 3, 4, 5].map((star) => (
                <button
                  type="button"
                  key={star}
                  onClick={() => setRating(star)}
                  className="p-1 focus:outline-hidden"
                >
                  <Star
                    className={`w-7 h-7 transition-colors ${
                      star <= rating ? 'fill-amber-400 text-amber-500' : 'text-slate-300'
                    }`}
                  />
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              Citizen Comments & Observations (Optional)
            </label>
            <textarea
              rows={3}
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              placeholder="Was the work done cleanly? How was the municipal team's response?"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 bg-[#1F5E39] hover:bg-[#184E2E] text-white text-xs font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
          >
            {loading ? 'Submitting...' : t('rate_btn')}
          </button>
        </form>
      </div>
    </div>
  );
}
