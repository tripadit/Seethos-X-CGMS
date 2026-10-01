import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../api';
import { useI18n } from '../i18n';
import GrievanceMap from './GrievanceMap';
import {
  MapPin,
  Upload,
  Mic,
  AlertTriangle,
  CheckCircle2,
  Copy,
  ArrowRight,
  ShieldAlert,
  Layers,
  Lock,
  User,
  Phone
} from 'lucide-react';

export default function SubmitGrievance({ onNavigateToTrack, citizen, onOpenAuth }) {
  const { t, lang } = useI18n();

  const [categories, setCategories] = useState([]);
  const [wards, setWards] = useState([]);
  const [loadingInitial, setLoadingInitial] = useState(true);

  // Form State
  const [fullName, setFullName] = useState(citizen?.full_name || '');
  const [categoryId, setCategoryId] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [manualWardId, setManualWardId] = useState('');
  const [isLocationInside, setIsLocationInside] = useState(true);
  const [imageFile, setImageFile] = useState(null);
  const [voiceFile, setVoiceFile] = useState(null);

  useEffect(() => {
    if (citizen?.full_name) {
      setFullName(citizen.full_name);
    }
  }, [citizen]);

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

  const handleLocationSelect = useCallback(({ latitude, longitude, detectedWard, isInside }) => {
    setLatitude(latitude);
    setLongitude(longitude);
    setIsLocationInside(isInside);
    if (detectedWard && wards.length > 0) {
      const matchingWard = wards.find(w => w.number === detectedWard);
      if (matchingWard) {
        setManualWardId(matchingWard.id);
      }
    }
  }, [wards]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!citizen) {
      onOpenAuth();
      return;
    }

    if (!fullName || !fullName.trim()) {
      setError(lang === 'ne' ? 'कृपया आफ्नो पूरा नाम अनिवार्य रूपमा लेख्नुहोस्।' : 'Full Name is compulsory. Please enter your name.');
      return;
    }

    if (!categoryId || !title.trim() || !description.trim()) {
      setError(lang === 'ne' ? 'कृपया वर्ग, विषय र विस्तृत विवरण अनिवार्य रूपमा भर्नुहोस्।' : 'Please provide a category, title, and detailed description.');
      return;
    }

    if (!isLocationInside) {
      setError('The selected location is outside Budhanilkantha Municipality. Grievances can only be registered within Budhanilkantha municipal boundaries. / छनोट गरिएको स्थान बूढानीलकण्ठ नगरपालिका बाहिर छ।');
      return;
    }

    setSubmitting(true);
    const formData = new FormData();
    formData.append('full_name', fullName.trim());
    formData.append('category_id', categoryId);
    formData.append('title', title.trim());
    formData.append('description', description.trim());
    formData.append('language', lang);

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
    <div className="max-w-3xl mx-auto py-5 sm:py-8 px-3 sm:px-4">
      {/* Introduction Banner */}
      <div className="mb-6 sm:mb-8">
        <h2 className="text-xl sm:text-2xl md:text-3xl font-serif-civic font-bold text-[#14273E] tracking-tight mb-1.5 sm:mb-2">
          {t('form_heading')}
        </h2>
        <p className="text-sm text-slate-600 leading-relaxed">
          {t('form_desc')}
        </p>
      </div>

      {!citizen ? (
        <div className="mb-6 p-4 md:p-5 bg-amber-50 border-2 border-amber-300/80 rounded-lg flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-xs">
          <div className="flex items-start space-x-3 text-amber-950">
            <div className="p-2 bg-amber-100 rounded-full shrink-0 mt-0.5">
              <Lock className="w-5 h-5 text-amber-800" />
            </div>
            <div>
              <h4 className="text-sm font-bold text-amber-900">
                {lang === 'ne' ? 'नागरिक प्रमाणीकरण आवश्यक (फारम केवल हेर्नका लागि)' : 'Citizen Verification Required (Form is View-Only)'}
              </h4>
              <p className="text-xs text-amber-800 mt-0.5 leading-relaxed">
                {lang === 'ne'
                  ? 'गुनासो फारम भर्न र पेश गर्न कृपया पहिले आफ्नो मोबाइल नम्बर र पूरा नामबाट लगइन गर्नुहोस्। फारम हाल केवल हेर्नका लागि मात्र उपलब्ध छ।'
                  : 'To fill out and submit a grievance, please log in using your mobile phone number and full name. The form below is currently view-only.'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onOpenAuth}
            className="shrink-0 px-4 py-2 bg-[#14273E] text-white text-xs font-bold rounded-md hover:bg-[#0E1E31] shadow transition-colors flex items-center justify-center space-x-1.5"
          >
            <User className="w-4 h-4" />
            <span>{lang === 'ne' ? 'मोबाइल नम्बरबाट लगइन गर्नुहोस्' : 'Log In With Phone'}</span>
          </button>
        </div>
      ) : (
        <div className="mb-6 p-3.5 bg-emerald-50 border border-emerald-300 rounded-lg flex items-center justify-between text-xs text-emerald-900 shadow-xs">
          <div className="flex items-center space-x-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>
              {lang === 'ne' ? 'प्रमाणित नागरिक:' : 'Logged in as:'}{' '}
              <strong className="font-semibold">{citizen.full_name || fullName || 'Citizen'}</strong> ({citizen.phone})
            </span>
          </div>
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200">
            {lang === 'ne' ? 'फारम भर्न खुला' : 'Ready to Submit'}
          </span>
        </div>
      )}

      {error && (
        <div className="mb-6 p-3.5 bg-red-50 border border-red-200 text-red-700 text-xs rounded-md flex items-start space-x-2">
          <AlertTriangle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Form (View-only when not logged in) */}
      <form onSubmit={handleSubmit} className="bg-white rounded-lg border border-[#D5D0C7] shadow-xs p-6 md:p-8 space-y-6">
        {/* Citizen Profile Details Section */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pb-4 border-b border-slate-200">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              {t('full_name_label')} <span className="text-red-500 font-bold">*</span>
            </label>
            <div className="relative">
              <User className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                disabled={!citizen}
                placeholder={
                  !citizen
                    ? (lang === 'ne' ? 'पूरा नाम (लगइन आवश्यक)' : 'Full Name (requires phone login)')
                    : t('full_name_placeholder')
                }
                className={`w-full pl-9 pr-3 py-2 text-sm border rounded outline-hidden transition-colors ${
                  !citizen
                    ? 'bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed select-none'
                    : 'bg-white border-slate-300 focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E]'
                }`}
                required
              />
            </div>
            <p className="mt-1 text-[11px] text-slate-500">
              {lang === 'ne' ? 'नागरिकको पूरा नाम अनिवार्य छ।' : 'Citizen full name is compulsory.'}
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              {t('phone_label')} <span className="text-red-500 font-bold">*</span>
            </label>
            <div className="relative">
              <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input
                type="tel"
                value={citizen?.phone || ''}
                disabled={true}
                placeholder={
                  !citizen
                    ? (lang === 'ne' ? '९८XXXXXXXX (लगइन आवश्यक)' : 'Phone (requires login)')
                    : citizen.phone
                }
                className="w-full pl-9 pr-3 py-2 text-sm border border-slate-200 rounded bg-slate-100 text-slate-500 cursor-not-allowed outline-hidden"
              />
            </div>
            <p className="mt-1 text-[11px] text-slate-500">
              {citizen
                ? (lang === 'ne' ? 'एसएमएस र अपडेटका लागि प्रमाणित नम्बर।' : 'Verified number for tracking SMS updates.')
                : (lang === 'ne' ? 'मोबाइल नम्बरबाट लगइन गरेपछि देखिनेछ।' : 'Auto-filled upon phone login.')}
            </p>
          </div>
        </div>

        {/* Category */}
        <div>
          <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
            {t('category_label')} <span className="text-red-500">*</span>
          </label>
          <select
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
            disabled={!citizen || loadingInitial}
            className={`w-full px-3 py-2 text-sm border rounded outline-hidden transition-colors ${
              !citizen
                ? 'bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed select-none'
                : 'bg-white border-slate-300 focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E]'
            }`}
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
            disabled={!citizen}
            placeholder={
              !citizen
                ? (lang === 'ne' ? 'विषय / शीर्षक (लगइनपछि भर्न मिल्ने)' : 'Title / Subject (Login required)')
                : t('title_placeholder')
            }
            className={`w-full px-3 py-2 text-sm border rounded outline-hidden transition-colors ${
              !citizen
                ? 'bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed select-none'
                : 'bg-white border-slate-300 focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E]'
            }`}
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
            disabled={!citizen}
            placeholder={
              !citizen
                ? (lang === 'ne' ? 'विस्तृत विवरण (लगइनपछि भर्न मिल्ने)' : 'Detailed Description (Login required)')
                : t('desc_placeholder')
            }
            className={`w-full px-3 py-2 text-sm border rounded outline-hidden transition-colors ${
              !citizen
                ? 'bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed select-none'
                : 'bg-white border-slate-300 focus:ring-1 focus:ring-[#14273E] focus:border-[#14273E]'
            }`}
            required
          />
        </div>

        {/* Interactive Map Section */}
        <div className="border-t border-slate-200 pt-5 space-y-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">{t('loc_heading')}</h3>
            <p className="text-xs text-slate-500">
              Drop a pin on the road map to identify the grievance location within Budhanilkantha Municipality. Ward boundaries and numbers are labelled.
            </p>
          </div>

          <div className="relative">
            <GrievanceMap
              interactive={Boolean(citizen)}
              initialLat={latitude || null}
              initialLng={longitude || null}
              onLocationSelect={handleLocationSelect}
            />
            {!citizen && (
              <div
                onClick={onOpenAuth}
                className="absolute inset-0 bg-slate-900/5 hover:bg-slate-900/10 cursor-pointer flex items-center justify-center rounded-lg transition-colors z-10"
                title={lang === 'ne' ? 'नक्सा प्रयोग गर्न लगइन गर्नुहोस्' : 'Log in to place map pin'}
              >
                <span className="bg-white/95 text-slate-800 text-xs font-semibold px-3.5 py-2 rounded-md shadow border border-slate-200 flex items-center space-x-2">
                  <Lock className="w-3.5 h-3.5 text-amber-700" />
                  <span>{lang === 'ne' ? 'नक्सामा स्थान छान्न पहिले लगइन गर्नुहोस्' : 'Log in with phone to select location on map'}</span>
                </span>
              </div>
            )}
          </div>
        </div>

        {/* Attachments Section */}
        <div className="border-t border-slate-200 pt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              {t('image_label')}
            </label>
            <div
              onClick={() => { if (!citizen) onOpenAuth(); }}
              className={`relative border border-dashed rounded p-3 text-center transition-colors ${
                !citizen
                  ? 'bg-slate-100 border-slate-200 cursor-not-allowed opacity-75'
                  : 'border-slate-300 hover:bg-slate-50 cursor-pointer'
              }`}
            >
              <input
                type="file"
                accept="image/*"
                disabled={!citizen}
                onChange={(e) => setImageFile(e.target.files[0] || null)}
                className={`absolute inset-0 opacity-0 w-full h-full ${!citizen ? 'cursor-not-allowed pointer-events-none' : 'cursor-pointer'}`}
              />
              <Upload className="w-5 h-5 mx-auto text-slate-400 mb-1" />
              <div className="text-xs text-slate-600 truncate">
                {!citizen
                  ? (lang === 'ne' ? 'तस्बिर संलग्न गर्न पहिले लगइन गर्नुहोस्' : 'Log in to attach photo proof')
                  : (imageFile ? imageFile.name : (lang === 'ne' ? 'तस्बिर प्रमाण छान्नुहोस्' : 'Click or drop photo evidence'))}
              </div>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
              {t('voice_label')}
            </label>
            <div
              onClick={() => { if (!citizen) onOpenAuth(); }}
              className={`relative border border-dashed rounded p-3 text-center transition-colors ${
                !citizen
                  ? 'bg-slate-100 border-slate-200 cursor-not-allowed opacity-75'
                  : 'border-slate-300 hover:bg-slate-50 cursor-pointer'
              }`}
            >
              <input
                type="file"
                accept="audio/*"
                disabled={!citizen}
                onChange={(e) => setVoiceFile(e.target.files[0] || null)}
                className={`absolute inset-0 opacity-0 w-full h-full ${!citizen ? 'cursor-not-allowed pointer-events-none' : 'cursor-pointer'}`}
              />
              <Mic className="w-5 h-5 mx-auto text-slate-400 mb-1" />
              <div className="text-xs text-slate-600 truncate">
                {!citizen
                  ? (lang === 'ne' ? 'अडियो रेकर्डिङका लागि पहिले लगइन गर्नुहोस्' : 'Log in to attach audio recording')
                  : (voiceFile ? voiceFile.name : (lang === 'ne' ? 'अडियो रेकर्डिङ छान्नुहोस्' : 'Click to attach audio recording'))}
              </div>
            </div>
          </div>
        </div>

        {/* Submit Action */}
        <div className="pt-2">
          {!citizen ? (
            <button
              type="button"
              onClick={onOpenAuth}
              className="w-full py-3.5 px-6 bg-slate-200 hover:bg-slate-300 text-slate-700 text-sm font-semibold rounded-md shadow-xs transition-colors flex items-center justify-center space-x-2 border border-slate-300 cursor-pointer"
            >
              <Lock className="w-4 h-4 text-amber-700" />
              <span>
                {lang === 'ne'
                  ? 'फारम भर्न र गुनासो दर्ता गर्न पहिले मोबाइल नम्बरबाट लगइन गर्नुहोस्'
                  : 'Log In With Phone to Fill & Submit Grievance'}
              </span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={submitting || !isLocationInside}
              className={`w-full py-3.5 px-6 text-white text-sm font-semibold rounded-md shadow-sm transition-colors ${
                !isLocationInside
                  ? 'bg-red-700/60 cursor-not-allowed opacity-60'
                  : 'bg-[#14273E] hover:bg-[#0E1E31] disabled:opacity-50 cursor-pointer'
              }`}
            >
              {!isLocationInside ? 'Location Outside Budhanilkantha / नगरपालिका बाहिर' : (submitting ? t('submitting') : t('submit_btn'))}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}
