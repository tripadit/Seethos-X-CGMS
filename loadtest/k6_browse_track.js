import http from 'k6/http';
import { check, sleep } from 'k6';

// k6 Load Test Scenario 1: 1,000 Concurrent VUs Browsing Categories, Wards, & Tracking Grievances
export const options = {
  stages: [
    { duration: '30s', target: 200 },   // Ramp-up to 200 VUs
    { duration: '1m', target: 1000 },   // Peak at 1,000 VUs
    { duration: '2m', target: 1000 },   // Sustain 1,000 VUs
    { duration: '30s', target: 0 },     // Ramp-down
  ],
  thresholds: {
    http_req_duration: ['p(95)<300'],   // 95% of requests must complete below 300ms
    http_req_failed: ['rate<0.01'],     // Error rate must be under 1%
  },
};

const BASE_URL = __ENV.TARGET_URL || 'http://127.0.0.1:8000';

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
  const params = {
    headers: {
      'Accept': 'application/json',
      'User-Agent': 'k6-loadtest-browser/1.0',
    },
  };

  // 1. Fetch Masterdata Categories (Redis-cached)
  const catRes = http.get(`${BASE_URL}/api/v1/masterdata/categories/`, params);
  check(catRes, {
    'categories status 200': (r) => r.status === 200,
    'categories loaded': (r) => r.body.length > 0,
  });

  sleep(1);

  // 2. Fetch Municipal Wards (PostGIS boundary geometry)
  const wardRes = http.get(`${BASE_URL}/api/v1/masterdata/wards/`, params);
  check(wardRes, {
    'wards status 200': (r) => r.status === 200,
  });

  sleep(1);

  // 3. Public Grievance Tracking Lookup (Read-only, sanitized)
  const sampleToken = 'CGMS-2026-07387C';
  const trackRes = http.get(`${BASE_URL}/api/v1/grievances/track/${sampleToken}/`, params);
  check(trackRes, {
    'track status valid (200 or 404)': (r) => r.status === 200 || r.status === 404,
  });

  sleep(2);
}
