import React, { useState } from 'react';
import apiClient from '../api';
import { Lock, ShieldAlert, CheckCircle2, AlertCircle, LogOut } from 'lucide-react';

export default function ChangePasswordModal({ user, onPasswordChanged, onLogout }) {
  const [oldPassword, setOldPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (newPassword.length < 8) {
      setError('New permanent password must be at least 8 characters long.');
      return;
    }

    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }

    if (oldPassword === newPassword) {
      setError('New password must be different from your current temporary password.');
      return;
    }

    setLoading(true);

    try {
      const res = await apiClient.post('/auth/staff/change-password/', {
        old_password: oldPassword,
        new_password: newPassword,
      });

      if (res.data.tokens) {
        localStorage.setItem('cgms_staff_access_token', res.data.tokens.access);
        localStorage.setItem('cgms_staff_refresh_token', res.data.tokens.refresh);
      }

      const updatedUser = res.data.user || {
        ...user,
        must_change_password: false,
      };

      setSuccess(true);
      setTimeout(() => {
        onPasswordChanged(updatedUser);
      }, 1200);
    } catch (err) {
      setError(
        err.response?.data?.error ||
        err.response?.data?.detail ||
        'Failed to update password. Please verify your current temporary password.'
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
      <div className="max-w-md w-full bg-white rounded-lg border border-[#D5D0C7] shadow-xl overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="bg-[#14273E] text-white p-6 text-center">
          <div className="w-12 h-12 bg-amber-500/20 border border-amber-500/40 rounded-full flex items-center justify-center mx-auto mb-3">
            <ShieldAlert className="w-6 h-6 text-amber-400" />
          </div>
          <h2 className="text-lg font-serif-civic font-bold tracking-tight">
            Security Update Required
          </h2>
          <p className="text-xs text-slate-300 mt-1">
            Budhanilkantha Municipality • Mandatory Password Change
          </p>
        </div>

        {/* Form Body */}
        <div className="p-6 md:p-8">
          <div className="mb-5 text-xs text-slate-600 bg-amber-50 border border-amber-200 p-3.5 rounded leading-relaxed">
            <span className="font-semibold text-amber-900 block mb-1">
              Temporary Password Detected
            </span>
            Welcome, <strong>{user?.first_name || user?.username}</strong>. You are currently signed in with a temporary password. Before accessing municipal operations, municipal security policy requires establishing a private, permanent password.
          </div>

          {error && (
            <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-xs rounded flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-red-600" />
              <span>{error}</span>
            </div>
          )}

          {success && (
            <div className="mb-4 p-3 bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs rounded flex items-center space-x-2">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              <span>Password updated successfully! Entering operations dashboard...</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                Current Temporary Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  value={oldPassword}
                  onChange={(e) => setOldPassword(e.target.value)}
                  placeholder="Enter current temp password"
                  className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                  required
                  autoFocus
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                New Permanent Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                  required
                  minLength={8}
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                Confirm New Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter new password"
                  className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden bg-slate-50/50"
                  required
                  minLength={8}
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading || success}
              className="w-full py-2.5 px-4 bg-[#14273E] hover:bg-[#0E1E31] text-white text-xs font-semibold uppercase tracking-wider rounded shadow-sm transition-colors disabled:opacity-50 mt-2"
            >
              {loading ? 'Updating Password...' : 'Save Permanent Password & Continue'}
            </button>
          </form>

          <div className="mt-4 pt-4 border-t border-slate-200 text-center">
            <button
              type="button"
              onClick={onLogout}
              className="text-xs text-slate-500 hover:text-red-700 font-semibold inline-flex items-center space-x-1 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Cancel & Sign Out</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
