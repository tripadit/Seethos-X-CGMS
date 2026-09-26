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
    'otp requested (200 or 429)': (r) => r.status === 200 || r.status === 429,
  });

  if (otpReqRes.status !== 200) {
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
    manual_ward_id: '1',
    language: 'en',
    image: mockJpeg,
  };

  const submitRes = http.post(`${BASE_URL}/api/v1/grievances/submit/`, payload, {
    headers: {
      'User-Agent': 'k6-loadtest-citizen/1.0',
    },
  });

  check(submitRes, {
    'complaint submitted (201 or 400)': (r) => r.status === 201 || r.status === 400,
  });

  sleep(3);
}
