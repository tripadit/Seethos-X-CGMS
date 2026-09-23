import React, { useState } from 'react';
import apiClient from '../api';
import { Landmark, Shield, User, Lock, AlertCircle } from 'lucide-react';

export default function Login({ onLoginSuccess }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const res = await apiClient.post('/auth/staff/login/', {
        username: username.trim(),
        password,
      });

      localStorage.setItem('cgms_staff_access_token', res.data.tokens.access);
      localStorage.setItem('cgms_staff_refresh_token', res.data.tokens.refresh);
      localStorage.setItem('cgms_staff_user', JSON.stringify(res.data.user));

      onLoginSuccess(res.data.user);
    } catch (err) {
      setError(err.response?.data?.detail || err.response?.data?.non_field_errors?.[0] || 'Authentication failed. Please verify credentials.');
    } finally {
      setLoading(false);
    }
  };

  const handleQuickFill = (u, p) => {
    setUsername(u);
    setPassword(p);
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F4F3EF] px-4 py-12">
      <div className="max-w-md w-full bg-white rounded-lg border border-[#D5D0C7] shadow-sm overflow-hidden">
        {/* Civic Header */}
        <div className="bg-[#14273E] text-white p-6 text-center">
          <div className="w-12 h-12 bg-[#1E3A5F] border border-[#334E68] rounded-md flex items-center justify-center mx-auto mb-3">
            <Landmark className="w-6 h-6 text-slate-100" />
          </div>
          <h2 className="text-xl font-serif-civic font-bold tracking-tight">
            Municipal Staff Administration
          </h2>
          <p className="text-xs text-slate-300 mt-1">
            Kathmandu Metropolitan City • CGMS Internal Operations
          </p>
        </div>

        {/* Login Form */}
        <div className="p-6 md:p-8">
          {error && (
            <div className="mb-5 p-3 bg-red-50 border border-red-200 text-red-700 text-xs rounded flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-red-600" />
              <span>{error}</span>
            </div>
          )}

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
                  placeholder="admin or dept_roads"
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
              Quick Role Switch (Development):
            </span>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => handleQuickFill('admin', '[REDACTED_PASSWORD]')}
                className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
              >
                <div className="font-bold text-slate-800">Super Admin</div>
                <div className="text-[10px] text-slate-500">admin</div>
              </button>
              <button
                type="button"
                onClick={() => handleQuickFill('dept_roads', 'StaffPass123!')}
                className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
              >
                <div className="font-bold text-slate-800">Dept Head: Roads</div>
                <div className="text-[10px] text-slate-500">dept_roads</div>
              </button>
              <button
                type="button"
                onClick={() => handleQuickFill('dept_water', 'StaffPass123!')}
                className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
              >
                <div className="font-bold text-slate-800">Dept Head: Water</div>
                <div className="text-[10px] text-slate-500">dept_water</div>
              </button>
              <button
                type="button"
                onClick={() => handleQuickFill('dept_electricity', 'StaffPass123!')}
                className="p-2 border border-slate-300 rounded bg-slate-50 hover:bg-slate-100 text-left transition-colors"
              >
                <div className="font-bold text-slate-800">Dept Head: Electricity</div>
                <div className="text-[10px] text-slate-500">dept_electricity</div>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
