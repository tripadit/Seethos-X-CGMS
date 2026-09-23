import React, { useState, useEffect } from 'react';
import apiClient from '../api';
import { useI18n } from '../i18n';
import {
  MapPin,
  Upload,
  Mic,
  AlertTriangle,
  CheckCircle2,
  Copy,
  ArrowRight,
  ShieldAlert,
  Layers
} from 'lucide-react';

export default function SubmitGrievance({ onNavigateToTrack, citizen, onOpenAuth }) {
  const { t } = useI18n();

  const [categories, setCategories] = useState([]);
  const [wards, setWards] = useState([]);
  const [loadingInitial, setLoadingInitial] = useState(true);

  // Form State
  const [categoryId, setCategoryId] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [manualWardId, setManualWardId] = useState('');
  const [imageFile, setImageFile] = useState(null);
  const [voiceFile, setVoiceFile] = useState(null);

  // Submission State
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [submittedData, setSubmittedData] = useState(null);
  const [copiedToken, setCopiedToken] = useState(false);

  useEffect(() => {
    const fetchMasterdata = async () => {
      try {
        const [catRes, wardRes] = await Promise.all([
          apiClient.get('/categories/'),
          apiClient.get('/wards/')
        ]);
        setCategories(catRes.data.results || catRes.data);
        setWards(wardRes.data.results || wardRes.data);
      } catch (err) {
        console.error('Failed to load categories/wards:', err);
      } finally {
        setLoadingInitial(false);
      }
    };
    fetchMasterdata();
  }, []);

  const handleUseDeviceLocation = () => {
    if (!navigator.geolocation) {
      alert('Geolocation is not supported by your browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLatitude(pos.coords.latitude.toFixed(6));
        setLongitude(pos.coords.longitude.toFixed(6));
      },
      (err) => {
        alert('Could not retrieve GPS coordinates. Please select your ward manually or grant location permission.');
      }
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!citizen) {
      onOpenAuth();
      return;
    }

    if (!categoryId || !title.trim() || !description.trim()) {
      setError('Please provide a category, title, and detailed description.');
      return;
    }

    setSubmitting(true);
    const formData = new FormData();
    formData.append('category_id', categoryId);
    formData.append('title', title.trim());
    formData.append('description', description.trim());

    if (latitude && longitude) {
      formData.append('latitude', latitude);
      formData.append('longitude', longitude);
    }
    if (manualWardId) {
      formData.append('manual_ward_id', manualWardId);
    }
    if (imageFile) {
      formData.append('image', imageFile);
    }
    if (voiceFile) {
      formData.append('voice_note', voiceFile);
    }

    try {
      const res = await apiClient.post('/grievances/submit/', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setSubmittedData(res.data);
    } catch (err) {
      const msg = err.response?.data?.error || err.response?.data?.message || 'Submission failed. Please verify your details.';
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const copyToClipboard = (token) => {
    navigator.clipboard.writeText(token);
    setCopiedToken(true);
    setTimeout(() => setCopiedToken(false), 2000);
  };

  if (submittedData) {
    return (
      <div className="max-w-2xl mx-auto py-10 px-4">
        <div className="bg-white rounded-lg border border-[#D5D0C7] shadow-sm p-6 md:p-8 text-center">
          <div className="w-14 h-14 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <CheckCircle2 className="w-8 h-8 text-emerald-700" />
          </div>

          <h2 className="text-2xl font-serif-civic font-bold text-slate-900 mb-2">
            Grievance Submitted Successfully
          </h2>
          <p className="text-sm text-slate-600 mb-6">
            Your grievance has been logged into the municipal tracking registry.
          </p>

          {/* Token Card */}
          <div className="bg-[#F8F7F4] border border-[#E2DFD8] rounded-md p-4 mb-6 text-left">
            <div className="text-xs uppercase font-semibold text-slate-500 tracking-wider mb-1">
              Tracking Token
            </div>
            <div className="flex items-center justify-between">
              <span className="font-mono text-xl font-bold text-[#14273E] tracking-wider">
                {submittedData.token}
              </span>
              <button
                onClick={() => copyToClipboard(submittedData.token)}
                className="flex items-center space-x-1 text-xs px-2.5 py-1 bg-white border border-slate-300 rounded text-slate-700 hover:bg-slate-50 transition-colors"
              >
                <Copy className="w-3.5 h-3.5" />
                <span>{copiedToken ? 'Copied!' : 'Copy'}</span>
              </button>
            </div>
          </div>

          {/* Duplicate Linkage Banner if detected */}
          {submittedData.is_duplicate && (
            <div className="mb-6 p-4 bg-amber-50 border border-amber-200 text-amber-900 rounded-md text-left text-xs leading-relaxed">
              <div className="flex items-center space-x-2 font-bold text-sm mb-1 text-amber-800">
                <Layers className="w-4 h-4 text-amber-600" />
                <span>Existing Similar Grievance Linked</span>
              </div>
              <p>
                Our rule-based duplicate detector identified an active, identical issue reported in your ward under token{' '}
                <strong>{submittedData.primary_token}</strong>. Your report has been attached to the primary work order.
                You will automatically receive all status notifications and resolution proofs without redundant field inspections.
              </p>
            </div>
          )}

          {/* Manual Review Banner if flagged */}
          {submittedData.requires_manual_review && (
            <div className="mb-6 p-4 bg-blue-50 border border-blue-200 text-blue-900 rounded-md text-left text-xs leading-relaxed">
              <div className="flex items-center space-x-2 font-bold text-sm mb-1 text-blue-800">
                <ShieldAlert className="w-4 h-4 text-blue-600" />
                <span>Flagged for Administrative Review</span>
              </div>
              <p>
                Reason: {submittedData.manual_review_reason || 'Special category routing required.'}
                <br />
                The grievance will be reviewed by the Super Admin office before dispatch.
              </p>
            </div>
          )}

          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <button
              onClick={() => onNavigateToTrack(submittedData.token)}
              className="flex items-center justify-center space-x-2 px-6 py-2.5 bg-[#14273E] hover:bg-[#0E1E31] text-white text-sm font-semibold rounded shadow-sm transition-colors"
            >
              <span>Track This Grievance</span>
              <ArrowRight className="w-4 h-4" />
            </button>
            <button
              onClick={() => {
                setSubmittedData(null);
                setTitle('');
                setDescription('');
                setLatitude('');
                setLongitude('');
                setManualWardId('');
                setImageFile(null);
                setVoiceFile(null);
              }}
              className="px-6 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 text-sm font-semibold rounded transition-colors"
            >
              File Another Grievance
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto py-8 px-4">
      {/* Introduction Banner */}
      <div className="mb-8">
        <h2 className="text-2xl md:text-3xl font-serif-civic font-bold text-[#14273E] tracking-tight mb-2">
          {t('form_heading')}
        </h2>
        <p className="text-sm text-slate-600 leading-relaxed">
          {t('form_desc')}
        </p>
      </div>

      {!citizen && (
        <div className="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-md flex items-center justify-between">
          <div className="flex items-center space-x-2 text-xs text-amber-900">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
            <span>Please log in with your mobile number to register and track grievances.</span>
          </div>
          <button
            onClick={onOpenAuth}
            className="px-3 py-1.5 bg-[#14273E] text-white text-xs font-semibold rounded hover:bg-[#0E1E31] transition-colors"
          >
            {t('nav_login')}
          </button>
        </div>
      )}

      {error && (
        <div className="mb-6 p-3.5 bg-red-50 border border-red-200 text-red-700 text-xs rounded-md flex items-start space-x-2">
          <AlertTriangle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Form */}
      <form onSubmit={handleSubmit} className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs p-6 md:p-8 space-y-6">
        {/* Category */}
        <div>
          <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
            {t('category_label')} <span className="text-red-500">*</span>
          </label>
          <select
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
            disabled={loadingInitial}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded bg-white focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden"
            required
          >
            <option value="">{t('category_placeholder')}</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.name} — {cat.department_name ? `Dept: ${cat.department_name}` : 'Super Admin Review'} (SLA: {cat.default_sla_hours}h)
              </option>
            ))}
          </select>
          <p className="mt-1 text-xs text-slate-500">
            Rule-based routing assigns this grievance deterministically according to municipal regulations.
          </p>
        </div>

        {/* Title */}
        <div>
          <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
            {t('title_label')} <span className="text-red-500">*</span>
          </label>
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={t('title_placeholder')}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden"
            required
          />
        </div>

        {/* Description */}
        <div>
          <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
            {t('desc_label')} <span className="text-red-500">*</span>
          </label>
          <textarea
            rows={4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={t('desc_placeholder')}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E] outline-hidden"
            required
          />
        </div>

        {/* Location Section */}
        <div className="border-t border-slate-200 pt-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">{t('loc_heading')}</h3>
              <p className="text-xs text-slate-500">{t('loc_desc')}</p>
            </div>
            <button
              type="button"
              onClick={handleUseDeviceLocation}
              className="flex items-center space-x-1.5 text-xs px-3 py-1.5 bg-[#F1F5F9] hover:bg-[#E2E8F0] text-slate-800 font-medium rounded border border-slate-300 transition-colors"
            >
              <MapPin className="w-3.5 h-3.5 text-blue-700" />
              <span>{t('gps_btn')}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                {t('lat_label')}
              </label>
              <input
                type="number"
                step="any"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
                placeholder="27.712000"
                className="w-full px-3 py-1.5 text-xs border border-slate-300 rounded bg-slate-50/50"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                {t('lng_label')}
              </label>
              <input
                type="number"
                step="any"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
                placeholder="85.324000"
                className="w-full px-3 py-1.5 text-xs border border-slate-300 rounded bg-slate-50/50"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                {t('manual_ward_label')}
              </label>
              <select
                value={manualWardId}
                onChange={(e) => setManualWardId(e.target.value)}
                className="w-full px-3 py-1.5 text-xs border border-slate-300 rounded bg-white"
              >
                <option value="">{t('manual_ward_placeholder')}</option>
                {wards.map((w) => (
                  <option key={w.id} value={w.id}>
                    Ward {w.number}: {w.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <p className="mt-2 text-xs text-slate-500 italic">
            * PostGIS executes point-in-polygon verification against municipal ward boundaries. Discrepancies trigger manual review.
          </p>
        </div>

        {/* Attachments Section */}
        <div className="border-t border-slate-200 pt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              {t('image_label')}
            </label>
            <div className="relative border border-dashed border-slate-300 rounded p-3 text-center hover:bg-slate-50 transition-colors">
              <input
                type="file"
                accept="image/*"
                onChange={(e) => setImageFile(e.target.files[0] || null)}
                className="absolute inset-0 opacity-0 cursor-pointer w-full h-full"
              />
              <Upload className="w-5 h-5 mx-auto text-slate-400 mb-1" />
              <div className="text-xs text-slate-600 truncate">
                {imageFile ? imageFile.name : 'Click or drop photo evidence'}
              </div>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              {t('voice_label')}
            </label>
            <div className="relative border border-dashed border-slate-300 rounded p-3 text-center hover:bg-slate-50 transition-colors">
              <input
                type="file"
                accept="audio/*"
                onChange={(e) => setVoiceFile(e.target.files[0] || null)}
                className="absolute inset-0 opacity-0 cursor-pointer w-full h-full"
              />
              <Mic className="w-5 h-5 mx-auto text-slate-400 mb-1" />
              <div className="text-xs text-slate-600 truncate">
                {voiceFile ? voiceFile.name : 'Click to attach audio recording'}
              </div>
            </div>
          </div>
        </div>

        {/* Submit Action */}
        <div className="pt-2">
          <button
            type="submit"
            disabled={submitting}
            className="w-full py-3 px-6 bg-[#14273E] hover:bg-[#0E1E31] text-white text-sm font-semibold rounded shadow-sm transition-colors disabled:opacity-50"
          >
            {submitting ? t('submitting') : t('submit_btn')}
          </button>
        </div>
      </form>
    </div>
  );
}
