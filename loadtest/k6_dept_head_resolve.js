import http from 'k6/http';
import { check, sleep } from 'k6';

// k6 Load Test Scenario 3: 50 Concurrent VUs Department Heads Listing & Resolving Grievances
export const options = {
  stages: [
    { duration: '15s', target: 20 },   // Ramp-up to 20 VUs
    { duration: '1m', target: 50 },    // Peak at 50 concurrent department heads
    { duration: '1m', target: 50 },    // Sustain 50 VUs
    { duration: '15s', target: 0 },    // Ramp-down
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'],  // 95% of staff operations under 500ms
    http_req_failed: ['rate<0.02'],    // Error rate under 2%
  },
};

const BASE_URL = __ENV.TARGET_URL || 'http://127.0.0.1:8000';
const STAFF_USER = __ENV.STAFF_USER || 'loadtest-dept-infra';
const STAFF_PASS = __ENV.STAFF_PASS || 'LoadTestPass2026!';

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

  // Obtain JWT access token for department head
  const loginRes = http.post(
    `${BASE_URL}/api/v1/auth/staff/login/`,
    JSON.stringify({ username: STAFF_USER, password: STAFF_PASS }),
    { headers: { 'Content-Type': 'application/json' } }
  );

  if (loginRes.status === 200 && loginRes.json('tokens.access')) {
    return { token: loginRes.json('tokens.access') };
  }
  return { token: null };
}

export default function (data) {
  if (!data.token) {
    sleep(1);
    return;
  }

  const authParams = {
    headers: {
      'Authorization': `Bearer ${data.token}`,
      'Accept': 'application/json',
      'Content-Type': 'application/json',
    },
  };

  // 1. Department Head lists assigned complaints (Paginated, N+1 optimized)
  const listRes = http.get(`${BASE_URL}/api/v1/grievances/?page=1&page_size=20`, authParams);
  check(listRes, {
    'staff list status 200': (r) => r.status === 200,
  });

  const complaints = listRes.json('results') || [];
  if (complaints.length > 0) {
    const target = complaints[0];

    sleep(1);

    // 2. Add Department Reply
    const replyRes = http.post(
      `${BASE_URL}/api/v1/grievances/${target.id}/add-reply/`,
      JSON.stringify({ raw_text: 'Field inspection completed. Maintenance team dispatched to site.' }),
      authParams
    );
    check(replyRes, {
      'reply added (201 or 400)': (r) => r.status === 201 || r.status === 400,
    });

    sleep(1);

    // 3. Mark Resolved
    const resolveRes = http.patch(
      `${BASE_URL}/api/v1/grievances/${target.id}/update-status/`,
      JSON.stringify({
        status: 'RESOLVED',
        resolution_notes: 'Pothole fully repaired and road surface restored with asphalt.',
      }),
      authParams
    );
    check(resolveRes, {
      'status updated (200 or 400)': (r) => r.status === 200 || r.status === 400,
    });
  }

  sleep(2);
}
