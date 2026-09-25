import { createContext, useContext, useState } from 'react';

export const translations = {
  en: {
    portal_title: "Budhanilkantha Municipality",
    portal_subtitle: "Citizen Grievance Management System",
    tagline: "Transparent, rule-based grievance resolution for every ward.",
    nav_submit: "File Grievance",
    nav_track: "Track Grievance",
    nav_login: "Citizen Login",
    nav_logout: "Sign Out",
    welcome: "Welcome",
    
    // Auth modal
    auth_title: "Citizen Authentication",
    auth_desc: "Enter your mobile phone number to receive a one-time verification code.",
    phone_label: "Mobile Number",
    phone_placeholder: "e.g. 9812345678",
    send_otp_btn: "Send Verification Code",
    otp_label: "Enter 6-digit OTP",
    full_name_label: "Your Full Name",
    full_name_placeholder: "e.g. Ram Bahadur Shrestha",
    verify_otp_btn: "Verify & Enter",
    operator_notice: "You'll receive WhatsApp updates from CGMS by Seethos Inc.",
    consent_checkbox: "I agree to receive updates about my complaints on WhatsApp and SMS.",
    consent_required_error: "You must agree to receive updates on WhatsApp and SMS to continue.",
    
    // Submit form
    form_heading: "Submit a Grievance",
    form_desc: "Your grievance is routed deterministically to the responsible municipal department and tracked under SLA.",
    category_label: "Grievance Category",
    category_placeholder: "Select category...",
    title_label: "Subject / Title",
    title_placeholder: "Brief summary of the issue (e.g. Deep pothole causing road blockade)",
    desc_label: "Detailed Description",
    desc_placeholder: "Describe the situation, location landmarks, and hazard severity...",
    loc_heading: "Location & Ward Detection",
    loc_desc: "Provide your GPS coordinates for automatic PostGIS polygon ward detection, or choose your ward manually.",
    gps_btn: "Use Device Location",
    gps_detected: "GPS Pin Set",
    lat_label: "Latitude",
    lng_label: "Longitude",
    manual_ward_label: "Select Ward Manually",
    manual_ward_placeholder: "Select ward number...",
    image_label: "Attach Photo Proof (Optional)",
    voice_label: "Attach Audio Note (Optional)",
    submit_btn: "Submit Grievance",
    submitting: "Submitting...",

    // Tracking
    track_heading: "Track Grievance",
    track_desc: "Enter your tracking token to review live resolution progress, SLA timers, and department updates.",
    token_placeholder: "e.g. CGMS-2026-A8K92F",
    track_btn: "Track Status",
    timeline_title: "Resolution Timeline",
    dept_updates_title: "Plain-Language Status Updates",
    no_updates_yet: "No departmental updates submitted yet. Investigation is in progress.",
    resolution_proof_title: "Resolution Evidence",
    reopen_title: "Reopen Grievance",
    reopen_desc: "Dissatisfied with the resolution? You can reopen this grievance within the 7-day administrative window.",
    reopen_btn: "Reopen This Grievance",
    feedback_title: "Citizen Satisfaction Rating",
    feedback_desc: "Please rate the quality and timeliness of this municipal resolution.",
    rate_btn: "Submit Rating",
  },
  ne: {
    portal_title: "बूढानीलकण्ठ नगरपालिका",
    portal_subtitle: "नागरिक गुनासो व्यवस्थापन प्रणाली",
    tagline: "प्रत्येक वडाका लागि पारदर्शी र नियममा आधारित गुनासो समाधान।",
    nav_submit: "गुनासो दर्ता",
    nav_track: "स्थिति ट्र्याक",
    nav_login: "नागरिक लगइन",
    nav_logout: "बाहिरिनुहोस्",
    welcome: "स्वागत छ",

    // Auth modal
    auth_title: "नागरिक प्रमाणीकरण",
    auth_desc: "एक पटकको प्रमाणीकरण कोड प्राप्त गर्न आफ्नो मोबाइल नम्बर प्रविष्ट गर्नुहोस्।",
    phone_label: "मोबाइल नम्बर",
    phone_placeholder: "उदा: ९८१२३४५६७८",
    send_otp_btn: "कोड पठाउनुहोस्",
    otp_label: "६-अंकको OTP कोड",
    full_name_label: "पुरा नाम",
    full_name_placeholder: "उदा: राम बहादुर श्रेष्ठ",
    verify_otp_btn: "प्रमाणित गर्नुहोस्",
    operator_notice: "तपाईंले CGMS by Seethos Inc. बाट WhatsApp अपडेटहरू प्राप्त गर्नुहुनेछ।",
    consent_checkbox: "म मेरो गुनासो सम्बन्धी जानकारी WhatsApp र SMS मार्फत प्राप्त गर्न सहमत छु।",
    consent_required_error: "गुनासो सम्बन्धी अपडेटहरू प्राप्त गर्न सहमति जनाउनु अनिवार्य छ।",

    // Submit form
    form_heading: "नयाँ गुनासो दर्ता गर्नुहोस्",
    form_desc: "तपाईंको गुनासो सम्बन्धित विभागीय शाखामा सिधै प्रेषित हुन्छ र तोकिएको समयभित्र सम्बोधन गरिन्छ।",
    category_label: "गुनासोको वर्ग",
    category_placeholder: "वर्ग छान्नुहोस्...",
    title_label: "विषय / शीर्षक",
    title_placeholder: "समस्याको संक्षिप्त विवरण (उदा: सडकमा ठूलो खाल्डो)",
    desc_label: "विस्तृत विवरण",
    desc_placeholder: "समस्याको स्थान, अवस्था र विवरण खुलाउनुहोस्...",
    loc_heading: "स्थान र वडा पहिचान",
    loc_desc: "सटीक वडा पहिचानका लागि आफ्नो GPS स्थान साझा गर्नुहोस् वा म्यानुअल रूपमा वडा छान्नुहोस्।",
    gps_btn: "हालको स्थान प्रयोग गर्नुहोस्",
    gps_detected: "GPS स्थान प्राप्त भयो",
    lat_label: "अक्षांश (Latitude)",
    lng_label: "देशान्तर (Longitude)",
    manual_ward_label: "वडा नम्बर छान्नुहोस्",
    manual_ward_placeholder: "वडा छान्नुहोस्...",
    image_label: "तस्बिर प्रमाण (ऐच्छिक)",
    voice_label: "अडियो रेकर्डिङ (ऐच्छिक)",
    submit_btn: "गुनासो पेश गर्नुहोस्",
    submitting: "पेश हुँदैछ...",

    // Tracking
    track_heading: "गुनासोको अवस्था ट्र्याक गर्नुहोस्",
    track_desc: "आफ्नो ट्र्याकिङ टोकन प्रविष्ट गरी प्रगति र विभागीय अपडेटहरू हेर्नुहोस्।",
    token_placeholder: "उदा: CGMS-2026-A8K92F",
    track_btn: "ट्र्याक गर्नुहोस्",
    timeline_title: "समाधान प्रगति रेखा",
    dept_updates_title: "विभागीय जानकारी तथा स्थिति",
    no_updates_yet: "हालसम्म कुनै विभागीय अपडेट छैन। अनुगमन कार्य जारी छ।",
    resolution_proof_title: "समाधानको प्रमाण",
    reopen_title: "गुनासो पुनः खोल्नुहोस्",
    reopen_desc: "समाधान सन्तोषजनक नभएमा ७ दिनभित्र यो गुनासो पुनः सक्रिय गर्न सक्नुहुन्छ।",
    reopen_btn: "पुनः खोल्नुहोस्",
    feedback_title: "नागरिक सन्तुष्टि मूल्याङ्कन",
    feedback_desc: "कृपया यो कार्यसम्पादनको गुणस्तर मूल्याङ्कन गर्नुहोस्।",
    rate_btn: "मूल्याङ्कन पठाउनुहोस्",
  }
};

const I18nContext = createContext();

export const I18nProvider = ({ children }) => {
  const [lang, setLang] = useState('en');

  const t = (key) => {
    return translations[lang]?.[key] || translations['en']?.[key] || key;
  };

  const toggleLang = () => {
    setLang((prev) => (prev === 'en' ? 'ne' : 'en'));
  };

  return (
    <I18nContext.Provider value={{ lang, setLang, toggleLang, t }}>
      {children}
    </I18nContext.Provider>
  );
};

export const useI18n = () => useContext(I18nContext);
