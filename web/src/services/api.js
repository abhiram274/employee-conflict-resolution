const BASE_URL = import.meta.env.VITE_API_URL || '';

const TOKEN_STORAGE_KEY = 'resolvai_jwt_token';
const USER_STORAGE_KEY = 'resolvai_auth_user';

export function getStoredToken() {
  return sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function getStoredUser() {
  const raw = sessionStorage.getItem(USER_STORAGE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function setAuthSession(token, user) {
  sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  sessionStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
}

export function clearAuthSession() {
  sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  sessionStorage.removeItem(USER_STORAGE_KEY);
}

function authHeaders(extra = {}) {
  const token = getStoredToken();
  const headers = { ...extra };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
}

async function parseError(res, fallbackMsg) {
  const data = await res.json().catch(() => ({}));
  return data.detail || `${fallbackMsg} (${res.status})`;
}

export async function fetchHealth() {
  const res = await fetch(`${BASE_URL}/health`);
  if (!res.ok) {
    throw new Error(`Health check failed: ${res.statusText}`);
  }
  return res.json();
}

export async function fetchDemoUsers() {
  const res = await fetch(`${BASE_URL}/auth/demo-users`);
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to fetch demo users'));
  }
  return res.json();
}

export async function login(email, password) {
  const res = await fetch(`${BASE_URL}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Login failed'));
  }
  const data = await res.json();
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function requestPasswordReset(email) {
  const res = await fetch(`${BASE_URL}/auth/forgot-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email })
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to request password reset'));
  }
  return res.json();
}

export async function submitPasswordReset(token, newPassword) {
  const res = await fetch(`${BASE_URL}/auth/reset-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, new_password: newPassword })
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to reset password'));
  }
  return res.json();
}

export async function adminFetchCompanies() {
  const res = await fetch(`${BASE_URL}/auth/admin/companies`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to fetch companies'));
  }
  return res.json();
}

export async function adminCreateCompany(payload) {
  const res = await fetch(`${BASE_URL}/auth/admin/companies`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload)
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to create company'));
  }
  return res.json();
}

export async function adminFetchUsers(companyId = '') {
  const qs = companyId ? `?company_id=${encodeURIComponent(companyId)}` : '';
  const res = await fetch(`${BASE_URL}/auth/admin/users${qs}`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to fetch users'));
  }
  return res.json();
}

export async function adminCreateUser(payload) {
  const res = await fetch(`${BASE_URL}/auth/admin/users`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload)
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to create user'));
  }
  return res.json();
}

export async function adminDeleteUser(userId) {
  const res = await fetch(`${BASE_URL}/auth/admin/users/${encodeURIComponent(userId)}`, {
    method: 'DELETE',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to remove user'));
  }
  return res.json();
}

export async function signupEmployee(payload) {
  const res = await fetch(`${BASE_URL}/auth/signup-employee`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Employee signup failed'));
  }
  const data = await res.json();
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function fetchCompanyEmployees() {
  const res = await fetch(`${BASE_URL}/auth/company/employees`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to fetch company employees'));
  }
  return res.json();
}

export async function createCompanyEmployee(payload) {
  const res = await fetch(`${BASE_URL}/auth/company/employees`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload)
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to add employee'));
  }
  return res.json();
}

export async function deleteCompanyEmployee(employeeId) {
  const res = await fetch(`${BASE_URL}/auth/company/employees/${encodeURIComponent(employeeId)}`, {
    method: 'DELETE',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to remove employee'));
  }
  return res.json();
}

export async function activatePolicyVersion(versionId) {
  const res = await fetch(`${BASE_URL}/policy/versions/${encodeURIComponent(versionId)}/activate`, {
    method: 'POST',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to activate policy version'));
  }
  return res.json();
}

export async function deletePolicyVersion(versionId) {
  const res = await fetch(`${BASE_URL}/policy/versions/${encodeURIComponent(versionId)}`, {
    method: 'DELETE',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to delete policy version'));
  }
  return res.json();
}

export async function fetchMe() {
  const res = await fetch(`${BASE_URL}/auth/me`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Session invalid'));
  }
  return res.json();
}

export async function searchPolicy(query, k = 5) {
  const url = `${BASE_URL}/policy/search?q=${encodeURIComponent(query)}&k=${k}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Policy search failed'));
  }
  return res.json();
}

export async function fetchPolicyVersions() {
  const res = await fetch(`${BASE_URL}/policy/versions`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to fetch policy versions'));
  }
  return res.json();
}

export async function requestHumanReview(employeeId, conversationId, reason) {
  const res = await fetch(`${BASE_URL}/chat/audit-review`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      employee_id: employeeId,
      conversation_id: conversationId,
      reason: reason
    })
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Audit review request failed'));
  }
  return res.json();
}

export async function uploadPolicyDocument(file, label) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('label', label);

  const res = await fetch(`${BASE_URL}/policy/upload`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Upload failed'));
  }
  return res.json();
}

export async function fetchTickets(queue = 'pending') {
  const res = await fetch(`${BASE_URL}/tickets?queue=${encodeURIComponent(queue)}`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load tickets'));
  }
  return res.json();
}

export async function fetchTicketDetail(ticketId) {
  const res = await fetch(`${BASE_URL}/tickets/${encodeURIComponent(ticketId)}`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load ticket detail'));
  }
  return res.json();
}

export async function submitHRDecision(ticketId, decision, notes, modifiedRecommendation = null) {
  const res = await fetch(`${BASE_URL}/tickets/${encodeURIComponent(ticketId)}/decision`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      decision,
      notes,
      modified_recommendation: modifiedRecommendation
    })
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to record HR decision'));
  }
  return res.json();
}

export async function resolveTicket(ticketId, resolutionNotes = '') {
  const res = await fetch(`${BASE_URL}/tickets/${encodeURIComponent(ticketId)}/resolve`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ resolution_notes: resolutionNotes })
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to resolve ticket'));
  }
  return res.json();
}

export async function executeTicketAction(ticketId, action, details = '') {
  const res = await fetch(`${BASE_URL}/tickets/${encodeURIComponent(ticketId)}/actions`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ action, details })
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to execute downstream action'));
  }
  return res.json();
}

export async function uploadEvidenceFile(file) {
  const formData = new FormData();
  formData.append('file', file);
  const res = await fetch(`${BASE_URL}/chat/upload-evidence`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Evidence upload failed'));
  }
  return res.json();
}

export async function downloadEvidenceFile(ticketId, fileObj) {
  const url = `${BASE_URL}/tickets/${encodeURIComponent(ticketId)}/files/${encodeURIComponent(fileObj.id)}`;
  const res = await fetch(url, { headers: authHeaders() });
  if (!res.ok) {
    throw new Error(await parseError(res, 'File download failed'));
  }
  const blob = await res.blob();
  const blobUrl = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = fileObj.original_name || fileObj.filename || 'evidence';
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

export async function fetchAnalyticsSummary() {
  const res = await fetch(`${BASE_URL}/analytics/summary`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load analytics summary'));
  }
  return res.json();
}

export async function fetchLeadershipDashboard() {
  const res = await fetch(`${BASE_URL}/analytics/dashboard`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load leadership dashboard'));
  }
  return res.json();
}

export async function fetchBiasReport() {
  const res = await fetch(`${BASE_URL}/analytics/bias-report`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load bias monitoring report'));
  }
  return res.json();
}

export async function triggerEscalationSweep() {
  const res = await fetch(`${BASE_URL}/tickets/escalation-sweep`, {
    method: 'POST',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to run SLA escalation sweep'));
  }
  return res.json();
}

export async function fetchHumanReviewRequests() {
  const res = await fetch(`${BASE_URL}/tickets/human-review-requests`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load human review requests'));
  }
  return res.json();
}

export async function acknowledgeHumanReviewRequest(requestEventId, notes = '') {
  const res = await fetch(
    `${BASE_URL}/tickets/human-review-requests/${encodeURIComponent(requestEventId)}/acknowledge`,
    {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ notes })
    }
  );
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to acknowledge appeal request'));
  }
  return res.json();
}

export async function fetchMyConversations() {
  const res = await fetch(`${BASE_URL}/conversations`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load conversations'));
  }
  return res.json();
}

export async function createConversation() {
  const res = await fetch(`${BASE_URL}/conversations`, {
    method: 'POST',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to create conversation'));
  }
  return res.json();
}

export async function fetchConversationById(conversationId) {
  const res = await fetch(`${BASE_URL}/conversations/${encodeURIComponent(conversationId)}`, {
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to load conversation'));
  }
  return res.json();
}

export async function deleteConversation(conversationId) {
  const res = await fetch(`${BASE_URL}/conversations/${encodeURIComponent(conversationId)}`, {
    method: 'DELETE',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to delete conversation'));
  }
  return res.json();
}

export async function submitConversationTicket(conversationId) {
  const res = await fetch(`${BASE_URL}/conversations/${encodeURIComponent(conversationId)}/submit-ticket`, {
    method: 'POST',
    headers: authHeaders()
  });
  if (!res.ok) {
    throw new Error(await parseError(res, 'Failed to submit HR ticket'));
  }
  return res.json();
}

export function getWebSocketUrl() {
  const token = getStoredToken();
  let baseWs;
  if (import.meta.env.VITE_WS_URL) {
    baseWs = import.meta.env.VITE_WS_URL;
  } else {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    baseWs = `${protocol}//${host}/ws/chat`;
  }
  if (!token) return baseWs;
  const sep = baseWs.includes('?') ? '&' : '?';
  return `${baseWs}${sep}token=${encodeURIComponent(token)}`;
}
