import React, { useState } from 'react';
import apiClient from '../api';
import { Landmark, Shield, User, Lock, AlertCircle, Key, QrCode, Copy, Check, ArrowLeft, ShieldCheck } from 'lucide-react';

export default function Login({ onLoginSuccess }) {
  const [step, setStep] = useState('LOGIN'); // 'LOGIN' | '2FA_SETUP' | '2FA_VERIFY' | 'BACKUP_CODES'
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [twoFactorData, setTwoFactorData] = useState(null);
  const [backupCodes, setBackupCodes] = useState([]);
  const [pendingAuth, setPendingAuth] = useState(null);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const completeLogin = (tokens, user, mustChangePassword) => {
    localStorage.setItem('cgms_staff_access_token', tokens.access);
    localStorage.setItem('cgms_staff_refresh_token', tokens.refresh);
    const resolvedUser = {
      ...user,
      must_change_password: mustChangePassword ?? user.must_change_password ?? false
    };
    localStorage.setItem('cgms_staff_user', JSON.stringify(resolvedUser));
    onLoginSuccess(resolvedUser);
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const res = await apiClient.post('/auth/staff/login/', {
        username: username.trim(),
        password,
      });

      if (res.data.requires_2fa_setup) {
        setTwoFactorData(res.data);
        setTotpCode('');
        setStep('2FA_SETUP');
        return;
      }

      if (res.data.requires_2fa) {
        setTwoFactorData(res.data);
        setTotpCode('');
        setStep('2FA_VERIFY');
        return;
      }

      if (res.data.tokens) {
        completeLogin(res.data.tokens, res.data.user, res.data.must_change_password);
      } else {
        setError('Unexpected authentication response format.');
      }
    } catch (err) {
      const msg =
        err.response?.data?.non_field_errors?.[0] ||
        err.response?.data?.detail ||
        err.response?.data?.error ||
        'Authentication failed. Please verify credentials.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleVerify2FA = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const res = await apiClient.post('/auth/2fa/verify/', {
        temp_token: twoFactorData?.temp_token,
        code: totpCode.trim(),
      });

      if (res.data.backup_codes && res.data.backup_codes.length > 0) {
        setPendingAuth({ tokens: res.data.tokens, user: res.data.user, mustChangePassword: res.data.must_change_password });
        setBackupCodes(res.data.backup_codes);
        setStep('BACKUP_CODES');
        return;
      }

      if (res.data.tokens) {
        completeLogin(res.data.tokens, res.data.user, res.data.must_change_password);
      } else {
        setError('Verification succeeded but session tokens were not returned.');
      }
    } catch (err) {
      const msg =
        err.response?.data?.error ||
        err.response?.data?.detail ||
        'Invalid two-factor authentication code.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleAcknowledgeBackupCodes = () => {
    if (pendingAuth?.tokens && pendingAuth?.user) {
      completeLogin(pendingAuth.tokens, pendingAuth.user, pendingAuth.mustChangePassword);
    } else {
      setStep('LOGIN');
    }
  };

  const copyToClipboard = (text) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleQuickFill = (u) => {
    setUsername(u);
    setPassword('');
  };

  const handleBackToLogin = () => {
    setStep('LOGIN');
    setTotpCode('');
    setError('');
    setTwoFactorData(null);
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F4F3EF] px-4 py-12">
      <div className="max-w-md w-full bg-white rounded-lg border border-[#D5D0C7] shadow-sm overflow-hidden">
        {/* Civic Header */}
        <div className="bg-[#14273E] text-white p-6 text-center">
          <div className="w-12 h-12 bg-[#1E3A5F] border border-[#334E68] rounded-md flex items-center justify-center mx-auto mb-3">
            {step === 'LOGIN' ? (
              <Landmark className="w-6 h-6 text-slate-100" />
            ) : (
              <ShieldCheck className="w-6 h-6 text-emerald-400" />
            )}
          </div>
          <h2 className="text-xl font-serif-civic font-bold tracking-tight">
            {step === 'LOGIN' && 'Municipal Staff Administration'}
            {step === '2FA_SETUP' && 'Two-Factor Authentication Setup'}
            {step === '2FA_VERIFY' && 'Two-Factor Authentication Required'}
            {step === 'BACKUP_CODES' && 'Emergency Recovery Codes'}
          </h2>
          <p className="text-xs text-slate-300 mt-1">
            Budhanilkantha Municipality • CGMS Internal Operations
          </p>
        </div>

        {/* Content Container */}
        <div className="p-6 md:p-8">
          {error && (
            <div className="mb-5 p-3 bg-red-50 border border-red-200 text-red-700 text-xs rounded flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-red-600" />
              <span>{error}</span>
            </div>
          )}

          {/* STEP 1: LOGIN FORM */}
          {step === 'LOGIN' && (
            <>
              <form onSubmit={handleLogin} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Staff Username
                  </label>
                  <div className="relative">
                    <User className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="text"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="admin or dept-urban-infra"
                      className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                      required
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white text-xs font-semibold uppercase tracking-wider rounded shadow-sm transition-colors disabled:opacity-50"
                >
                  {loading ? 'Authenticating...' : 'Sign In to Operations Portal'}
                </button>
              </form>

              {/* Quick Demo Credentials */}
              <div className="mt-8 pt-5 border-t border-slate-200 text-xs">
                <span className="text-slate-500 font-semibold uppercase tracking-wider block mb-2">
                  Quick Role Switch (Username Helper):
                </span>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => handleQuickFill('admin')}
                    className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
                  >
                    <div className="font-bold text-slate-800">Super Admin</div>
                    <div className="text-[10px] text-slate-500">Username: admin</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleQuickFill('dept-urban-infra')}
                    className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
                  >
                    <div className="font-bold text-slate-800">Urban Development</div>
                    <div className="text-[10px] text-slate-500">dept-urban-infra</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleQuickFill('dept-sanitation')}
                    className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
                  >
                    <div className="font-bold text-slate-800">Sanitation</div>
                    <div className="text-[10px] text-slate-500">dept-sanitation</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleQuickFill('dept-health')}
                    className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
                  >
                    <div className="font-bold text-slate-800">Public Health</div>
                    <div className="text-[10px] text-slate-500">dept-health</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleQuickFill('dept-police')}
                    className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
                  >
                    <div className="font-bold text-slate-800">Municipal Police</div>
                    <div className="text-[10px] text-slate-500">dept-police</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleQuickFill('dept-admin')}
                    className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
                  >
                    <div className="font-bold text-slate-800">Administration</div>
                    <div className="text-[10px] text-slate-500">dept-admin</div>
                  </button>
                </div>
              </div>
            </>
          )}

          {/* STEP 2: 2FA SETUP (MANDATORY FOR SUPER ADMIN) */}
          {step === '2FA_SETUP' && (
            <div className="space-y-4">
              <div className="text-xs text-slate-600 bg-amber-50 border border-amber-200 p-3 rounded leading-relaxed">
                Super Administrator privileges require Two-Factor Authentication (TOTP). Scan the QR code with your authenticator app (Google Authenticator, Authy, 1Password) or manually enter the key below.
              </div>

              {twoFactorData?.provisioning_uri && (
                <div className="flex justify-center p-3 bg-white border border-slate-200 rounded">
                  <img
                    src={`https://api.qrserver.com/v1/create-qr-code/?size=160x160&data=${encodeURIComponent(
                      twoFactorData.provisioning_uri
                    )}`}
                    alt="2FA QR Code"
                    className="w-40 h-40"
                  />
                </div>
              )}

              {twoFactorData?.totp_secret && (
                <div className="bg-slate-100 p-2.5 rounded border border-slate-200">
                  <div className="text-[10px] uppercase font-bold text-slate-500 mb-1">
                    Manual Setup Key:
                  </div>
                  <div className="flex items-center justify-between">
                    <code className="text-xs font-mono font-semibold text-slate-800 tracking-wider">
                      {twoFactorData.totp_secret}
                    </code>
                    <button
                      type="button"
                      onClick={() => copyToClipboard(twoFactorData.totp_secret)}
                      className="text-slate-600 hover:text-slate-900 p-1 text-xs flex items-center space-x-1"
                      title="Copy Key"
                    >
                      {copied ? (
                        <Check className="w-3.5 h-3.5 text-emerald-600" />
                      ) : (
                        <Copy className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>
                </div>
              )}

              <form onSubmit={handleVerify2FA} className="space-y-3 pt-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Verification Code
                  </label>
                  <div className="relative">
                    <Key className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="text"
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      placeholder="6-digit code (e.g. 123456)"
                      maxLength={6}
                      className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden font-mono tracking-widest text-center"
                      required
                      autoFocus
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={loading || totpCode.trim().length < 6}
                  className="w-full py-2.5 px-4 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold uppercase tracking-wider rounded shadow-sm transition-colors disabled:opacity-50"
                >
                  {loading ? 'Verifying...' : 'Confirm & Activate 2FA'}
                </button>

                <button
                  type="button"
                  onClick={handleBackToLogin}
                  className="w-full py-2 text-xs text-slate-600 hover:text-slate-900 flex items-center justify-center space-x-1"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  <span>Back to Login</span>
                </button>
              </form>
            </div>
          )}

          {/* STEP 3: 2FA VERIFICATION CHALLENGE */}
          {step === '2FA_VERIFY' && (
            <div className="space-y-4">
              <div className="text-xs text-slate-600 bg-blue-50 border border-blue-200 p-3 rounded leading-relaxed">
                Enter the 6-digit verification code from your authenticator app, or a one-time emergency recovery backup code.
              </div>

              <form onSubmit={handleVerify2FA} className="space-y-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Authenticator Code / Recovery Code
                  </label>
                  <div className="relative">
                    <Key className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="text"
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      placeholder="6-digit code or 8-char recovery code"
                      maxLength={10}
                      className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden font-mono tracking-widest text-center"
                      required
                      autoFocus
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={loading || totpCode.trim().length < 6}
                  className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white text-xs font-semibold uppercase tracking-wider rounded shadow-sm transition-colors disabled:opacity-50"
                >
                  {loading ? 'Verifying...' : 'Verify & Continue'}
                </button>

                <button
                  type="button"
                  onClick={handleBackToLogin}
                  className="w-full py-2 text-xs text-slate-600 hover:text-slate-900 flex items-center justify-center space-x-1"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  <span>Back to Login</span>
                </button>
              </form>
            </div>
          )}

          {/* STEP 4: BACKUP CODES ACKNOWLEDGEMENT */}
          {step === 'BACKUP_CODES' && (
            <div className="space-y-4">
              <div className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 p-3 rounded leading-relaxed">
                Two-Factor Authentication is now enabled! Save these 10 one-time recovery codes in a secure vault. Each code can only be used once if you ever lose access to your device.
              </div>

              <div className="bg-slate-50 border border-slate-200 p-3 rounded">
                <div className="grid grid-cols-2 gap-2 font-mono text-xs font-bold text-slate-800 text-center">
                  {backupCodes.map((code, idx) => (
                    <div key={idx} className="bg-white border border-slate-200 py-1.5 rounded">
                      {code}
                    </div>
                  ))}
                </div>
              </div>

              <div className="flex space-x-2">
                <button
                  type="button"
                  onClick={() => copyToClipboard(backupCodes.join('\n'))}
                  className="flex-1 py-2 px-3 border border-slate-300 text-slate-700 hover:bg-slate-100 text-xs font-semibold rounded flex items-center justify-center space-x-1"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copied ? 'Copied' : 'Copy All Codes'}</span>
                </button>
              </div>

              <button
                type="button"
                onClick={handleAcknowledgeBackupCodes}
                className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white text-xs font-semibold uppercase tracking-wider rounded shadow-sm transition-colors"
              >
                I Have Saved These Codes • Proceed to Dashboard
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
