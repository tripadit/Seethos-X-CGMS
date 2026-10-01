import React, { useState, useEffect } from 'react';
import apiClient from '../api';
import { useI18n } from '../i18n';
import { X, Phone, KeyRound, AlertCircle, CheckCircle } from 'lucide-react';

export default function AuthModal({ isOpen, onClose, onAuthSuccess }) {
  const { t, lang } = useI18n();
  const [step, setStep] = useState('phone'); // 'phone' | 'otp'
  const [phone, setPhone] = useState('');
  const [fullName, setFullName] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [consent, setConsent] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [whatsappEnabled, setWhatsappEnabled] = useState(false);

  useEffect(() => {
    apiClient.get('/config-status/')
      .then(res => {
        if (res.data && res.data.whatsapp_enabled) {
          setWhatsappEnabled(true);
        }
      })
      .catch(() => {});
  }, []);

  if (!isOpen) return null;

  const handleRequestOtp = async (e) => {
    e.preventDefault();
    setError('');
    if (!fullName || !fullName.trim()) {
      setError(lang === 'ne' ? 'कृपया आफ्नो पूरा नाम अनिवार्य रूपमा लेख्नुहोस्।' : 'Full Name is compulsory. Please enter your name.');
      return;
    }
    if (!consent) {
      setError(t('consent_required_error'));
      return;
    }
    if (!phone || phone.length < 8) {
      setError('Please enter a valid mobile number.');
      return;
    }

    setLoading(true);
    try {
      await apiClient.post('/auth/citizen/request-otp/', { phone });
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
    if (!fullName || !fullName.trim()) {
      setError(lang === 'ne' ? 'कृपया आफ्नो पूरा नाम अनिवार्य रूपमा लेख्नुहोस्।' : 'Full Name is compulsory. Please enter your name.');
      return;
    }
    if (!consent) {
      setError(t('consent_required_error'));
      return;
    }
    if (!otpCode || otpCode.length !== 6) {
      setError('Please enter the 6-digit verification code.');
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.post('/auth/citizen/verify-otp/', {
        phone,
        code: otpCode,
        full_name: fullName.trim(),
        whatsapp_consent: consent,
        preferred_language: lang,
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
            <p className="text-xs text-slate-300">Budhanilkantha Municipality Identity</p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white p-1">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Content */}
        <div className="p-6">
          <p className="text-sm text-slate-600 mb-3 leading-relaxed">
            {t('auth_desc')}
          </p>

          {/* Operator Notice (only when WhatsApp is enabled) */}
          {whatsappEnabled && (
            <div className="mb-4 p-2.5 bg-emerald-50/80 border border-emerald-200 rounded flex items-center space-x-2 text-xs text-emerald-900 font-medium">
              <span className="shrink-0 w-2 h-2 rounded-full bg-emerald-600"></span>
              <span>{t('operator_notice')}</span>
            </div>
          )}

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
                  {t('full_name_label')} <span className="text-red-500 font-bold">*</span>
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder={t('full_name_placeholder')}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                  required
                />
              </div>

              <div className="pt-1">
                <label className="flex items-start space-x-2.5 cursor-pointer text-xs text-slate-700 select-none">
                  <input
                    type="checkbox"
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                    className="mt-0.5 w-4 h-4 text-[#14273E] rounded border-slate-300 focus:ring-[#14273E]"
                    required
                  />
                  <span className="leading-snug">
                    {t('consent_checkbox')} <span className="text-red-600 font-bold">*</span>
                  </span>
                </label>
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
              <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs rounded-md space-y-1">
                <div className="flex items-center justify-between">
                  <span>
                    <strong>{fullName}</strong> ({phone})
                  </span>
                  <button
                    type="button"
                    onClick={() => setStep('phone')}
                    className="text-emerald-700 underline text-xs font-semibold hover:text-emerald-900"
                  >
                    {lang === 'ne' ? 'सच्याउनुहोस्' : 'Change'}
                  </button>
                </div>
                <div className="text-[11px] text-emerald-700">
                  {lang === 'ne' ? '६-अंकको प्रमाणीकरण कोड मोबाइलमा पठाइएको छ।' : '6-digit verification code sent to your phone.'}
                </div>
              </div>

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
