import React, { useState } from 'react';
import apiClient from '../api';
import { useI18n } from '../i18n';
import { X, Phone, KeyRound, AlertCircle, CheckCircle } from 'lucide-react';

export default function AuthModal({ isOpen, onClose, onAuthSuccess }) {
  const { t } = useI18n();
  const [step, setStep] = useState('phone'); // 'phone' | 'otp'
  const [phone, setPhone] = useState('');
  const [fullName, setFullName] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [debugOtp, setDebugOtp] = useState('');

  if (!isOpen) return null;

  const handleRequestOtp = async (e) => {
    e.preventDefault();
    setError('');
    if (!phone || phone.length < 8) {
      setError('Please enter a valid mobile number.');
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.post('/auth/citizen/request-otp/', { phone });
      if (res.data.debug_otp) {
        setDebugOtp(res.data.debug_otp);
      }
      setStep('otp');
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to send OTP. Please check your number.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setError('');
    if (!otpCode || otpCode.length !== 6) {
      setError('Please enter the 6-digit verification code.');
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.post('/auth/citizen/verify-otp/', {
        phone,
        code: otpCode,
        full_name: fullName,
      });

      // Save tokens
      localStorage.setItem('cgms_citizen_access_token', res.data.tokens.access);
      localStorage.setItem('cgms_citizen_refresh_token', res.data.tokens.refresh);
      localStorage.setItem('cgms_citizen_profile', JSON.stringify(res.data.citizen));

      onAuthSuccess(res.data.citizen);
      onClose();
    } catch (err) {
      setError(err.response?.data?.error || 'Invalid or expired OTP code.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full border border-[#D5D0C7] overflow-hidden">
        {/* Modal Header */}
        <div className="bg-[#14273E] text-white px-6 py-4 flex items-center justify-between">
          <div>
            <h3 className="text-lg font-serif-civic font-bold">{t('auth_title')}</h3>
            <p className="text-xs text-slate-300">Kathmandu Metropolitan City Identity</p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white p-1">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Content */}
        <div className="p-6">
          <p className="text-sm text-slate-600 mb-5 leading-relaxed">
            {t('auth_desc')}
          </p>

          {error && (
            <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-xs rounded flex items-start space-x-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-600" />
              <span>{error}</span>
            </div>
          )}

          {step === 'phone' ? (
            <form onSubmit={handleRequestOtp} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                  {t('phone_label')}
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder={t('phone_placeholder')}
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                    required
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                  {t('full_name_label')} (Optional)
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder={t('full_name_placeholder')}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white text-sm font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
              >
                {loading ? 'Sending SMS...' : t('send_otp_btn')}
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyOtp} className="space-y-4">
              <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded flex items-center justify-between">
                <span>Code sent to: <strong>{phone}</strong></span>
                <button
                  type="button"
                  onClick={() => setStep('phone')}
                  className="text-emerald-700 underline text-xs"
                >
                  Change
                </button>
              </div>

              {debugOtp && (
                <div className="p-2.5 bg-blue-50 border border-blue-200 text-blue-800 text-xs rounded flex items-center space-x-2">
                  <CheckCircle className="w-4 h-4 shrink-0 text-blue-600" />
                  <span>Dev Mock Code: <strong>{debugOtp}</strong></span>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                  {t('otp_label')}
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input
                    type="text"
                    maxLength={6}
                    value={otpCode}
                    onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ''))}
                    placeholder="123456"
                    className="w-full pl-9 pr-3 py-2 text-base tracking-widest font-mono border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden"
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-[#1F5E39] hover:bg-[#184E2E] text-white text-sm font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
              >
                {loading ? 'Verifying...' : t('verify_otp_btn')}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
