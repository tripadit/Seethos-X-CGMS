import http from 'k6/http';
import { check, sleep } from 'k6';

// k6 Load Test Scenario 2: 200 Concurrent VUs Filing Grievances with Image Uploads
export const options = {
  stages: [
    { duration: '20s', target: 50 },    // Ramp-up to 50 VUs
    { duration: '1m', target: 200 },    // Peak at 200 concurrent filing VUs
    { duration: '1m30s', target: 200 }, // Sustain 200 VUs
    { duration: '20s', target: 0 },     // Ramp-down
  ],
  thresholds: {
    http_req_duration: ['p(95)<800'],   // 95% of submissions under 800ms
    http_req_failed: ['rate<0.02'],     // Error rate under 2%
  },
};

const BASE_URL = __ENV.TARGET_URL || 'http://127.0.0.1:8000';

// Minimal valid 1x1 JPEG image payload in bytes
const mockJpeg = http.file(
  open('./sample_mock.jpg', 'b'),
  'pothole_evidence.jpg',
  'image/jpeg'
);

export function setup() {
  const cfgRes = http.get(`${BASE_URL}/api/v1/config-status/`);
  if (cfgRes.status !== 200) {
    throw new Error(`[SAFETY GUARD REFUSAL] Cannot reach ${BASE_URL}/api/v1/config-status/ (status: ${cfgRes.status})`);
  }
  const cfg = cfgRes.json();
  if (cfg.db_name !== 'cgms_loadtest') {
    throw new Error(`[SAFETY GUARD REFUSAL] Target database is '${cfg.db_name}'. Load tests MUST run against 'cgms_loadtest' only!`);
  }
  if (!cfg.sms_mock) {
    throw new Error(`[SAFETY GUARD REFUSAL] Target server reports sms_mock=false. Load tests require mock SMS!`);
  }
  console.log(`[SAFETY GUARD PASS] Verified target database '${cfg.db_name}' with sms_mock=${cfg.sms_mock}`);
  return {};
}

export default function () {
  const vuId = __VU;
  const iterId = __ITER;
  const testPhone = `980000${String(vuId).padStart(4, '0')}`;

  // 1. Citizen OTP Request
  const otpReqRes = http.post(
    `${BASE_URL}/api/v1/auth/citizen/request-otp/`,
    JSON.stringify({ phone: testPhone }),
    { headers: { 'Content-Type': 'application/json' } }
  );

  check(otpReqRes, {
    'otp requested (200)': (r) => r.status === 200,
  });

  if (otpReqRes.status !== 200) {
    sleep(2);
    return;
  }

  const debugOtp = otpReqRes.json('debug_otp') || '123456';
  const verifyRes = http.post(
    `${BASE_URL}/api/v1/auth/citizen/verify-otp/`,
    JSON.stringify({ phone: testPhone, code: debugOtp }),
    { headers: { 'Content-Type': 'application/json' } }
  );

  check(verifyRes, {
    'otp verified (200)': (r) => r.status === 200,
  });

  const token = verifyRes.json('tokens.access');
  if (!token) {
    sleep(2);
    return;
  }

  // 2. Submit Grievance (Multipart Form Data with evidence image)
  const payload = {
    category_id: '1',
    title: `Load Test Pothole Grievance VU ${vuId} #${iterId}`,
    description: `Automated load test grievance description submitted by simulated VU ${vuId} during k6 stress test.`,
    latitude: '27.7781',
    longitude: '85.3582',
    language: 'en',
    image: mockJpeg,
  };

  const submitRes = http.post(`${BASE_URL}/api/v1/grievances/submit/`, payload, {
    headers: {
      'User-Agent': 'k6-loadtest-citizen/1.0',
      'Authorization': `Bearer ${token}`,
    },
  });

  check(submitRes, {
    'complaint submitted (201)': (r) => r.status === 201,
  });

  sleep(3);
}
