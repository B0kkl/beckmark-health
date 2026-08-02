"use strict";

const API_URL_KEY = "beckmark_api_base_url";
const TOKEN_KEY = "beckmark_access_token";
const SESSION_KEY = "beckmark_session_user";
const DEFAULT_API_URL = (
  window.BECKMARK_CONFIG?.API_BASE_URL
  || "http://127.0.0.1:8000/api/v1"
).replace(/\/$/, "");

localStorage.removeItem(API_URL_KEY);
let apiBaseUrl = DEFAULT_API_URL;
let token = localStorage.getItem(TOKEN_KEY) || "";
let session = safeJson(localStorage.getItem(SESSION_KEY));
let route = session ? homeRoute(session.role) : "welcome";
let selectedPatientId = null;
let selectedVisitId = null;
let selectedPrescriptionId = null;
let selectedReceiptId = null;
let mobileDrawerOpen = false;
let loading = false;
let apiOnline = false;
let installPrompt = null;

const cache = {
  facilities: [],
  patients: [],
  patient: null,
  visits: [],
  visit: null,
  doctors: [],
  appointments: [],
  passports: [],
  medicines: [],
  inventory: [],
  receipts: [],
  receipt: null,
  pharmacy: null,
  pharmacyQueue: [],
  audit: [],
  emergency: null,
  staff: [],
  managedFacility: null,
};

function safeJson(value) {
  try { return value ? JSON.parse(value) : null; } catch { return null; }
}
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" }[c]));
}
function initials(name) {
  return String(name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((x) => x[0]).join("").toUpperCase();
}
function titleCase(value) {
  return String(value || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
function fmtDate(value, withTime = false) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return escapeHtml(value);
  return d.toLocaleString(undefined, withTime ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" });
}
function money(value) {
  return `MK ${Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
function listText(values) {
  return Array.isArray(values) && values.length ? values.join(", ") : "None recorded";
}
function splitCsv(value) {
  return String(value || "").split(",").map((x) => x.trim()).filter(Boolean);
}
function homeRoute(role) {
  return { patient: "patient-dashboard", nurse: "nurse-dashboard", doctor: "doctor-dashboard", pharmacist: "pharmacy-dashboard" }[role] || "welcome";
}
function currentFacility() {
  return cache.facilities.find((f) => f.id === session?.facility_id);
}
function statusBadge(status) {
  const colors = {
    completed: "green", paid_and_dispensed: "green", dispensed: "green", issued: "green", approved: "green", normal: "green", resulted: "green",
    urgent: "red", critical: "red", rejected: "red", hospital_stock_unavailable: "red", patient_advised_external: "red",
    pending: "amber", requested: "amber", awaiting_pharmacy: "amber", pending_approval: "amber", awaiting_extra_test_approval: "amber", partially_dispensed: "amber", abnormal: "amber",
    sent_to_nurse: "blue", nursing_in_progress: "blue", results_ready: "blue", returned_to_doctor: "blue", doctor_review: "blue", ordered: "blue",
    draft: "gray", expired: "gray", not_applicable: "gray", cancelled: "gray",
  };
  return `<span class="badge badge-${colors[status] || "blue"}">${escapeHtml(titleCase(status))}</span>`;
}
function toast(message, error = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = message;
  el.className = `toast show${error ? " error" : ""}`;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.className = "toast"; }, 3400);
}
function storeSession(user, newToken) {
  session = user;
  token = newToken;
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
}
function clearSession() {
  session = null;
  token = "";
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(SESSION_KEY);
  Object.keys(cache).forEach((key) => { cache[key] = Array.isArray(cache[key]) ? [] : null; });
}

async function apiFetch(path, options = {}) {
  const headers = {
    Accept: "application/json",
    ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
    ...(options.headers || {}),
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  let response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, { ...options, headers });
    apiOnline = true;
  } catch {
    apiOnline = false;
    throw new Error("The service is temporarily unavailable. Check your connection and try again.");
  }
  if (response.status === 401 && token) {
    clearSession();
    route = "welcome";
    render();
    throw new Error("Your session expired. Please log in again.");
  }
  if (!response.ok) {
    let detail;
    try { detail = (await response.json()).detail; } catch { detail = `Request failed (${response.status})`; }
    if (typeof detail === "object") detail = detail.message || JSON.stringify(detail);
    throw new Error(detail || `Request failed (${response.status})`);
  }
  if (response.status === 204) return null;
  return response.json();
}
function apiJson(path, method, payload) {
  return apiFetch(path, { method, body: JSON.stringify(payload) });
}
async function action(fn) {
  loading = true;
  render();
  try { await fn(); } catch (error) { toast(error.message, true); }
  loading = false;
  render();
}
async function verifyBackend() {
  try { await fetch(`${apiBaseUrl}/live`); apiOnline = true; } catch { apiOnline = false; }
  render();
}
async function loadFacilities() {
  if (session && !cache.facilities.length) cache.facilities = await apiFetch("/facilities");
}
async function bootstrap() {
  if (token) {
    try {
      session = await apiFetch("/auth/me");
      localStorage.setItem(SESSION_KEY, JSON.stringify(session));
      await loadFacilities();
      route = session.must_change_password ? "change-password" : homeRoute(session.role);
      await loadRouteData();
    } catch (error) {
      clearSession();
      route = "welcome";
      toast(error.message, true);
    }
  }
  render();
  verifyBackend();
}
async function navigate(next, opts = {}) {
  route = next;
  mobileDrawerOpen = false;
  if (opts.patientId) selectedPatientId = opts.patientId;
  if (opts.visitId) selectedVisitId = opts.visitId;
  if (opts.prescriptionId) selectedPrescriptionId = opts.prescriptionId;
  if (opts.receiptId) selectedReceiptId = opts.receiptId;
  window.scrollTo({ top: 0, behavior: "smooth" });
  loading = true;
  render();
  try { await loadRouteData(); } catch (error) { toast(error.message, true); }
  loading = false;
  render();
}

async function loadRouteData() {
  if (!session) return;
  await loadFacilities();
  if (route === "patient-dashboard") {
    cache.patient = await apiFetch("/patients/me");
    cache.visits = await apiFetch("/visits");
    cache.appointments = await apiFetch("/appointments");
    cache.passports = await apiFetch("/passports");
  }
  if (["patient-visits", "records"].includes(route)) {
    cache.patient = await apiFetch("/patients/me");
    cache.visits = await apiFetch("/visits");
  }
  if (["patient-profile", "health-passport"].includes(route)) {
    cache.patient = await apiFetch("/patients/me");
    if (route === "health-passport") cache.passports = await apiFetch("/passports");
  }
  if (["nurse-dashboard", "doctor-dashboard", "patients"].includes(route)) {
    cache.patients = await apiFetch("/patients");
    cache.visits = await apiFetch("/visits");
  }
  if (route === "visit-list") cache.visits = await apiFetch("/visits");
  if (["patient-workspace", "open-visit"].includes(route) && selectedPatientId) {
    cache.patient = await apiFetch(`/patients/${encodeURIComponent(selectedPatientId)}`);
    cache.visits = await apiFetch(`/visits?patient_public_id=${encodeURIComponent(selectedPatientId)}`);
    if (route === "open-visit" && session.role === "doctor") {
      cache.medicines = await apiFetch("/medicines");
    }
  }
  if (route === "visit-detail" && selectedVisitId) {
    cache.visit = await apiFetch(`/visits/${encodeURIComponent(selectedVisitId)}`);
    selectedPatientId = cache.visit.patient_public_id;
    if (session.role === "doctor") {
      cache.medicines = await apiFetch("/medicines");
      cache.doctors = await apiFetch("/staff/doctors");
    }
  }
  if (["appointment-status", "appointments"].includes(route)) cache.appointments = await apiFetch("/appointments");
  if (route === "passport-requests") cache.passports = await apiFetch("/passports");
  if (route === "pharmacy-dashboard") {
    cache.pharmacyQueue = await apiFetch("/pharmacy/queue");
    cache.receipts = await apiFetch("/pharmacy/receipts");
    cache.inventory = await apiFetch("/inventory");
  }
  if (route === "inventory") cache.inventory = await apiFetch("/inventory");
  if (route === "receipts") cache.receipts = await apiFetch("/pharmacy/receipts");
  if (route === "receipt-detail" && selectedReceiptId) cache.receipt = await apiFetch(`/pharmacy/receipts/${encodeURIComponent(selectedReceiptId)}`);
  if (route === "audit") cache.audit = await apiFetch("/audit?limit=150");
  if (route === "staff-management") {
    cache.staff = await apiFetch("/staff");
    cache.managedFacility = await apiFetch("/facilities/mine");
  }
}

const navByRole = {
  patient: [
    ["patient-dashboard", "H", "Home"], ["patient-visits", "V", "My visits"], ["health-passport", "HP", "Health passport"],
    ["book-appointment", "A", "Book appointment"], ["appointment-status", "S", "Appointment status"], ["patient-profile", "P", "My profile"], ["account", "U", "Account & logout"],
  ],
  nurse: [
    ["nurse-dashboard", "H", "Overview"], ["visit-list", "V", "Nursing visit queue"], ["patients", "P", "Patients"], ["register-patient", "+", "Register patient"],
    ["passport-requests", "HP", "Passport requests"], ["emergency-search", "E", "Emergency access"], ["account", "U", "Account & logout"],
  ],
  doctor: [
    ["doctor-dashboard", "H", "Overview"], ["visit-list", "V", "My visit queue"], ["patients", "P", "Patients / open visit"], ["register-patient", "+", "Register patient"],
    ["passport-requests", "HP", "Passport requests"], ["appointments", "A", "Appointments"], ["emergency-search", "E", "Emergency access"], ["audit", "L", "Audit log"], ["account", "U", "Account & logout"],
  ],
  pharmacist: [
    ["pharmacy-dashboard", "H", "Pharmacy overview"], ["pharmacy-search", "S", "Search prescription"], ["inventory", "I", "Medicine inventory"], ["receipts", "R", "Receipts"], ["account", "U", "Account & logout"],
  ],
};
function navItems() { return navByRole[session?.role] || []; }
function routeMeta() {
  const map = {
    "patient-dashboard": ["Patient dashboard", "Your connected hospital visit records"],
    "patient-visits": ["My hospital visits", "Doctor, nurse, prescription and pharmacy stages on one record"],
    "health-passport": ["Health passport", "Request and download a verified emergency summary"],
    "book-appointment": ["Book appointment", "Submit a consultation request"],
    "appointment-status": ["Appointment status", "Track your requests"],
    "patient-profile": ["My clinical profile", "Identity and emergency information"],
    "nurse-dashboard": ["Nursing dashboard", "Complete doctor-ordered tests on the same visit record"],
    "doctor-dashboard": ["Doctor dashboard", "Open visits, review results and prescribe"],
    "visit-list": [session?.role === "nurse" ? "Nursing visit queue" : "Doctor visit queue", "Every action remains connected to one visit number"],
    patients: ["Patient directory", "Open a patient and begin or continue a visit"],
    "register-patient": ["Register patient", "Create the patient account before clinical work"],
    "patient-workspace": ["Patient workspace", "Visit history and authorized actions"],
    "open-visit": ["Open new visit", "Doctor records symptoms and sends instructions to nursing"],
    "visit-detail": ["Connected visit record", "Doctor → Nurse → Doctor → Pharmacy"],
    "passport-requests": ["Health passport requests", "Request, review and issue passports"],
    appointments: ["Appointments", "Doctor approval queue"],
    "emergency-search": ["Emergency access", "Audited minimum-data access"],
    "emergency-summary": ["Minimum emergency summary", "Emergency information only"],
    audit: ["Audit log", "Access and workflow history"],
    "pharmacy-dashboard": ["Pharmacy dashboard", "Payments, dispensing, receipts and medicine stock"],
    "pharmacy-search": ["Prescription lookup", "Exact patient identity search"],
    "pharmacy-patient": ["Dispensing workspace", "Only current prescription information is shown"],
    inventory: ["Medicine inventory", "Restock and update unit prices"],
    receipts: ["Pharmacy receipts", "Paid medicine transactions"],
    "receipt-detail": ["Receipt", "Printable transaction details"],
    "staff-management": ["Facility & staff", "Manage your facility profile and staff accounts"],
    "change-password": ["Change password", "Create a private password before continuing"],
    account: ["My account", "Profile and session settings"],
  };
  return map[route] || ["Beckmark Health", "Clinical platform"];
}

function render() {
  const app = document.getElementById("app");
  if (!app) return;
  app.innerHTML = session ? renderShell() : renderPublic();
  bindEvents();
}
function renderPublic() {
  if (route.startsWith("login-")) return renderLogin(route.slice(6));
  return `<main class="public-shell"><section class="welcome-panel"><div class="welcome-brand"><div class="brand-mark">+</div><div><strong>Beckmark Health</strong><span>Connected clinical visit platform</span></div></div><div class="welcome-copy"><span class="eyebrow">Hospital workflow demonstration</span><h1>One patient visit.<br />One connected record.</h1><p>Doctors open visits, nurses complete approved tests, doctors prescribe, and pharmacists dispense selected quantities with receipts and inventory control.</p></div><div class="role-grid">${roleCard("patient", "P", "Patient", "View completed visits, prescriptions and receipts")}${roleCard("nurse", "N", "Nurse", "Perform ordered work and return results")}${roleCard("doctor", "D", "Doctor", "Open visits, review and prescribe")}${roleCard("pharmacist", "Rx", "Pharmacist", "Receive payment and dispense medicines")}</div><div class="api-status ${apiOnline ? "online" : "offline"}"><span class="api-dot"></span>${apiOnline ? "Backend connected" : "Backend not reachable"}</div></section></main>`;
}
function roleCard(roleName, icon, title, desc) {
  return `<button class="role-option" data-login-role="${roleName}"><span class="role-icon">${icon}</span><strong>${title}</strong><small>${desc}</small></button>`;
}
function renderLogin(roleName) {
  const labels = { patient: "Patient", nurse: "Nurse", doctor: "Doctor", pharmacist: "Pharmacist" };
  const creds = { patient: "austin / demo123", nurse: "nurse.mary / nurse123", doctor: "dr.kunje / doctor123", pharmacist: "pharm.linda / pharm123" };
  return `<main class="public-shell"><section class="login-card"><button class="back-link" data-go="welcome">← Back to roles</button><div class="login-heading"><div class="brand-mark">+</div><span>${labels[roleName]} portal</span><h1>Sign in to Beckmark Health</h1><p>The backend verifies the account role.</p></div><form id="loginForm" data-role="${roleName}"><div class="form-group"><label>Username</label><input class="input" name="username" autocomplete="username" required /></div><div class="form-group"><label>Password</label><input class="input" type="password" name="password" autocomplete="current-password" required /></div><button class="button button-primary button-block button-large">Log in</button></form><div class="login-helper">Demo: <code>${creds[roleName]}</code><br />API: ${escapeHtml(apiBaseUrl)}</div></section></main>`;
}
function renderShell() {
  const [title, subtitle] = routeMeta();
  return `<div class="app-frame"><aside class="sidebar"><div class="brand"><div class="brand-mark">+</div><div class="brand-copy"><strong>Beckmark Health</strong><span>Connected visit system</span></div></div><div class="user-panel"><div class="role">${escapeHtml(session.role)}</div><div class="name">${escapeHtml(session.full_name)}</div><div class="facility">${escapeHtml(currentFacility()?.name || "Facility not loaded")}</div></div><div class="nav-section-title">Workspace</div><nav class="nav-list">${navItems().map(([r, i, l]) => `<button class="nav-button ${route === r ? "active" : ""}" data-go="${r}"><span class="nav-icon">${i}</span>${escapeHtml(l)}</button>`).join("")}</nav><div class="sidebar-footer"><div class="api-status ${apiOnline ? "online" : "offline"}"><span class="api-dot"></span>${apiOnline ? "Backend connected" : "Backend unavailable"}</div><button class="logout-button" data-action="logout" style="margin-top:12px">Log out</button></div></aside><main class="main-shell"><header class="top-header"><button class="icon-button mobile-menu" data-action="mobile-menu">☰</button><div class="header-left"><h1>${escapeHtml(title)}</h1><p>${escapeHtml(subtitle)}</p></div><div class="header-actions"><button class="button button-ghost" data-action="refresh">Refresh</button></div></header><div class="content-area"><div class="demo-banner"><strong>Development environment:</strong> Use synthetic patient data only.</div>${loading ? renderLoading() : renderRoute()}</div></main>${mobileDrawerOpen ? renderDrawer() : ""}</div>`;
}
function renderDrawer() {
  return `<div class="mobile-drawer-backdrop" data-action="close-mobile-menu"><aside class="mobile-drawer" onclick="event.stopPropagation()"><div class="mobile-drawer-header"><strong>Beckmark Health</strong><button class="mobile-drawer-close" data-action="close-mobile-menu">×</button></div>${navItems().map(([r, i, l]) => `<button class="nav-button ${route === r ? "active" : ""}" data-go="${r}"><span class="nav-icon">${i}</span>${escapeHtml(l)}</button>`).join("")}</aside></div>`;
}
function renderLoading() {
  return `<div class="card loading-shell"><div><div class="spinner"></div><strong>Loading backend data</strong><p>Please keep FastAPI running.</p></div></div>`;
}
function renderRoute() {
  const routes = {
    "patient-dashboard": renderPatientDashboard,
    "patient-visits": renderPatientVisits,
    records: renderPatientVisits,
    "health-passport": renderPassport,
    "book-appointment": renderBookAppointment,
    "appointment-status": renderAppointmentStatus,
    "patient-profile": renderPatientProfile,
    "nurse-dashboard": renderNurseDashboard,
    "doctor-dashboard": renderDoctorDashboard,
    "visit-list": renderVisitQueue,
    patients: renderPatients,
    "register-patient": renderRegisterPatient,
    "patient-workspace": renderPatientWorkspace,
    "open-visit": renderOpenVisit,
    "visit-detail": renderVisitDetail,
    "passport-requests": renderPassportRequests,
    appointments: renderAppointments,
    "emergency-search": renderEmergencySearch,
    "emergency-summary": renderEmergencySummary,
    audit: renderAudit,
    "pharmacy-dashboard": renderPharmacyDashboard,
    "pharmacy-search": renderPharmacySearch,
    "pharmacy-patient": renderPharmacyPatient,
    inventory: renderInventory,
    receipts: renderReceipts,
    "receipt-detail": renderReceipt,
    account: renderAccount,
  };
  return (routes[route] || (() => emptyState("?", "Page unavailable", "This route is not available.")))();
}

function emptyState(icon, title, message, target, label) {
  return `<div class="card empty-state"><div class="empty-icon">${icon}</div><strong>${escapeHtml(title)}</strong><p>${escapeHtml(message)}</p>${target ? `<button class="button button-primary" style="margin-top:16px" data-go="${target}">${escapeHtml(label)}</button>` : ""}</div>`;
}
function patientHeader(p) {
  return `<article class="card"><div class="profile-hero"><div class="profile-avatar">${initials(p.full_name)}</div><div><h2>${escapeHtml(p.full_name)}</h2><p>${escapeHtml(p.public_id)} · ${escapeHtml(p.national_id)}<br />${escapeHtml(p.phone)}</p></div></div></article>`;
}
function visitList(visits, emptyMessage = "No visit records are available.") {
  if (!visits?.length) return emptyState("V", "No connected visits", emptyMessage);
  return `<div class="card"><div class="list">${visits.map((v) => `<article class="list-item"><div class="list-main"><div class="avatar">V</div><div><div class="list-title">${escapeHtml(v.public_id)} · ${escapeHtml(v.patient_name)}</div><div class="list-meta">${fmtDate(v.opened_at, true)} · ${escapeHtml(v.chief_complaint)}<br />Doctor: ${escapeHtml(v.assigned_doctor.full_name)}${v.assigned_nurse ? ` · Nurse: ${escapeHtml(v.assigned_nurse.full_name)}` : ""}</div></div></div><div class="list-actions">${statusBadge(v.status)}<button class="button button-secondary" data-visit="${v.public_id}">Open visit</button></div></article>`).join("")}</div></div>`;
}
function recordList(records) {
  if (!records?.length) return emptyState("R", "No visit notes", "No nursing or doctor notes have been entered on this visit.");
  return `<div class="card"><div class="list">${records.map((r) => `<article class="list-item"><div class="list-main"><div class="avatar">${escapeHtml(r.record_type.slice(0, 2).toUpperCase())}</div><div><div class="list-title">${escapeHtml(r.title)}</div><div class="list-meta">${titleCase(r.record_type)} · ${fmtDate(r.occurred_at, true)} · ${escapeHtml(r.author.full_name)}<br />${escapeHtml(r.details)}</div>${Object.keys(r.structured_data || {}).length ? `<div class="structured-data">${Object.entries(r.structured_data).map(([k, v]) => `<span><strong>${escapeHtml(titleCase(k))}</strong> ${escapeHtml(v)}</span>`).join("")}</div>` : ""}${r.attachment_reference ? `<div class="list-meta">Reference: ${escapeHtml(r.attachment_reference)}</div>` : ""}</div></div>${statusBadge(r.result_status)}</article>`).join("")}</div></div>`;
}
function prescriptionList(items, { pharmacy = false } = {}) {
  if (!items?.length) return emptyState("Rx", "No prescriptions", "No prescription is currently available.");
  return `<div class="card"><div class="list">${items.map((rx) => `<article class="list-item prescription-row"><div class="list-main"><div class="avatar">Rx</div><div><div class="list-title">${escapeHtml(rx.public_id)} · Visit ${escapeHtml(rx.visit_public_id || "Unlinked")}</div><div class="list-meta">${escapeHtml(rx.diagnosis)} · ${fmtDate(rx.created_at, true)} · ${escapeHtml(rx.doctor.full_name)}<br />${escapeHtml(rx.clinical_note)}</div><div class="prescription-items">${rx.items.map((item) => `<div class="prescription-item"><strong>${escapeHtml(item.medicine_name)}</strong> — ${escapeHtml(item.dosage)}, ${escapeHtml(item.frequency)}, ${escapeHtml(item.duration)}<br />Prescribed ${item.quantity} · Hospital supplied ${item.quantity_dispensed}${item.quantity_external ? ` · External purchase ${item.quantity_external}` : ` · Pending ${item.quantity_pending ?? item.quantity_remaining}`} · ${statusBadge(item.status)}${item.unavailable_note ? `<div class="status-note">${escapeHtml(item.unavailable_note)}</div>` : ""}</div>`).join("")}</div>${rx.status_note ? `<div class="status-note">${escapeHtml(rx.status_note)}</div>` : ""}</div></div><div class="list-actions">${statusBadge(rx.status)}${(rx.receipt_public_ids || []).map((id) => `<button class="button button-secondary" data-receipt="${id}">Receipt ${escapeHtml(id)}</button>`).join("")}${pharmacy && ["awaiting_pharmacy", "partially_dispensed"].includes(rx.status) ? `<button class="button button-primary" data-select-rx="${rx.public_id}">Process</button>` : ""}</div></article>`).join("")}</div></div>`;
}
function testOrderList(orders) {
  if (!orders?.length) return emptyState("T", "No tests ordered", "The doctor did not order a test for this visit.");
  return `<div class="test-order-grid">${orders.map((o) => `<article class="card test-order-card"><div class="test-order-head"><div><span>${escapeHtml(titleCase(o.order_type))}</span><h3>${escapeHtml(o.test_name)}</h3></div>${statusBadge(o.status)}</div><p>${escapeHtml(o.instructions || "No extra instructions")}</p><div class="test-meta">Requested by ${escapeHtml(o.requested_by.full_name)} · ${fmtDate(o.requested_at, true)}</div>${o.approval_note ? `<div class="info-callout">Doctor note: ${escapeHtml(o.approval_note)}</div>` : ""}${o.result ? `<div class="test-result"><strong>Result</strong><p>${escapeHtml(o.result)}</p>${statusBadge(o.result_status)}${o.nurse_notes ? `<small>${escapeHtml(o.nurse_notes)}</small>` : ""}${o.attachment_reference ? `<small>Reference: ${escapeHtml(o.attachment_reference)}</small>` : ""}</div>` : ""}</article>`).join("")}</div>`;
}

function renderPatientDashboard() {
  const p = cache.patient;
  const latest = cache.visits[0];
  const passport = cache.passports[0];
  return `${patientHeader(p)}<div class="grid grid-3 stats-grid"><article class="card stat-card"><div class="stat-label">Hospital visits</div><div class="stat-value">${cache.visits.length}</div><div class="stat-caption">Connected encounter records</div></article><article class="card stat-card"><div class="stat-label">Latest visit</div><div class="stat-value" style="font-size:18px">${latest ? titleCase(latest.status) : "None"}</div><div class="stat-caption">${latest ? latest.public_id : "No visit opened"}</div></article><article class="card stat-card"><div class="stat-label">Passport</div><div class="stat-value" style="font-size:18px">${passport ? titleCase(passport.status) : "Not requested"}</div><div class="stat-caption">${passport?.verification_code || "Request when needed"}</div></article></div><div class="action-grid section"><button class="action-card" data-go="patient-visits"><span class="action-icon">V</span><strong>View visit records</strong><span>Symptoms, tests, diagnosis, prescription and payment.</span></button><button class="action-card" data-go="book-appointment"><span class="action-icon">A</span><strong>Request appointment</strong><span>Submit a consultation request.</span></button><button class="action-card" data-go="health-passport"><span class="action-icon">HP</span><strong>Health passport</strong><span>Request or download verified emergency details.</span></button></div>`;
}
function renderPatientVisits() {
  return `<div class="section-heading"><div><h2>Connected visit history</h2><p>Each visit keeps the doctor, nurse, tests, findings, prescription and pharmacy outcome together.</p></div><button class="button button-secondary" data-action="download-report">Download health report</button></div>${visitList(cache.visits, "A doctor has not opened a visit record yet.")}`;
}
function renderPatientProfile() {
  const p = cache.patient;
  return `${patientHeader(p)}<div class="grid grid-3 section"><article class="card clinical-card"><h3>Allergies</h3><p>${escapeHtml(listText(p.allergies))}</p></article><article class="card clinical-card"><h3>Chronic conditions</h3><p>${escapeHtml(listText(p.chronic_conditions))}</p></article><article class="card clinical-card"><h3>Current medicines</h3><p>${escapeHtml(listText(p.current_medications))}</p></article></div><article class="card section"><table class="summary-table"><tr><th>Date of birth</th><td>${fmtDate(p.birthday)}</td></tr><tr><th>Blood type</th><td>${escapeHtml(p.blood_type || "Not recorded")}</td></tr><tr><th>Last diagnosis</th><td>${escapeHtml(p.last_diagnosis || "Not recorded")}</td></tr><tr><th>Emergency contact</th><td>${escapeHtml(p.emergency_contact || "Not recorded")}</td></tr></table></article>`;
}
function renderPassport() {
  const p = cache.patient;
  const hp = cache.passports[0];
  return `<div class="passport-layout"><article class="passport-card ${hp?.status || "not-generated"}"><div class="passport-top"><div><span>BECKMARK HEALTH</span><h2>Health Passport</h2></div><div class="passport-status">${escapeHtml(hp ? titleCase(hp.status) : "Not requested")}</div></div><div class="passport-person"><div class="passport-avatar">${initials(p.full_name)}</div><div><h3>${escapeHtml(p.full_name)}</h3><p>${escapeHtml(p.public_id)} · ${escapeHtml(p.national_id)}</p></div><div class="blood-chip"><span>Blood</span><strong>${escapeHtml(p.blood_type || "—")}</strong></div></div><div class="passport-grid"><div><span>Allergies</span><strong>${escapeHtml(listText(p.allergies))}</strong></div><div><span>Chronic conditions</span><strong>${escapeHtml(listText(p.chronic_conditions))}</strong></div><div><span>Current medicines</span><strong>${escapeHtml(listText(p.current_medications))}</strong></div><div><span>Emergency contact</span><strong>${escapeHtml(p.emergency_contact || "Not recorded")}</strong></div></div><div class="passport-footer"><div><span>Verification code</span><strong>${escapeHtml(hp?.verification_code || "Pending clinical issue")}</strong></div><div><span>Expires</span><strong>${fmtDate(hp?.expires_at)}</strong></div></div></article><article class="card passport-controls"><div class="card-header"><div><h2>Passport actions</h2><p>Doctor verification is required.</p></div></div><div class="card-body stack-actions">${!hp || !["requested", "issued"].includes(hp.status) ? `<button class="button button-primary" data-action="request-passport">Request verified passport</button>` : ""}${hp?.status === "requested" ? `<div class="info-callout">Request recorded. A doctor can issue it.</div>` : ""}${hp?.status === "issued" ? `<button class="button button-primary" data-action="download-passport">Download passport PDF</button><button class="button button-secondary" data-action="request-passport">Request renewal</button>` : ""}<button class="button button-ghost" data-action="download-report">Download complete health report</button></div></article></div>`;
}
function renderBookAppointment() {
  return `<article class="card form-card"><div class="card-header"><div><h2>Appointment request</h2><p>The doctor can approve the request.</p></div></div><form id="appointmentForm" class="card-body"><div class="form-grid"><div class="form-group"><label>Requested date</label><input class="input" type="date" name="requested_date" required /></div><div class="form-group"><label>Priority</label><select class="select" name="urgent"><option value="false">Routine</option><option value="true">Urgent</option></select></div><div class="form-group full"><label>Reason</label><textarea class="textarea" name="reason" minlength="5" required></textarea></div></div><div class="form-actions"><button class="button button-primary">Send request</button></div></form></article>`;
}
function renderAppointmentStatus() {
  if (!cache.appointments.length) return emptyState("A", "No appointment requests", "Submit an appointment request.", "book-appointment", "Book appointment");
  return `<div class="card"><div class="list">${cache.appointments.map((a) => `<article class="list-item"><div class="list-main"><div class="avatar">A</div><div><div class="list-title">${escapeHtml(a.public_id)} · ${fmtDate(a.requested_date)}</div><div class="list-meta">${escapeHtml(a.reason)}${a.assigned_doctor_name ? `<br />Doctor: ${escapeHtml(a.assigned_doctor_name)}` : ""}</div></div></div>${statusBadge(a.status)}</article>`).join("")}</div></div>`;
}

function dashboardForStaff(label) {
  const active = cache.visits.filter((v) => v.status !== "completed").length;
  return `<div class="grid grid-3"><article class="card stat-card"><div class="stat-label">Patients</div><div class="stat-value">${cache.patients.length}</div><div class="stat-caption">Registered profiles</div></article><article class="card stat-card"><div class="stat-label">Active visit records</div><div class="stat-value">${active}</div><div class="stat-caption">Assigned or available queue</div></article><article class="card stat-card"><div class="stat-label">Role</div><div class="stat-value" style="font-size:20px">${label}</div><div class="stat-caption">Your assigned workspace</div></article></div><div class="action-grid section"><button class="action-card" data-go="visit-list"><span class="action-icon">V</span><strong>Open visit queue</strong><span>Continue connected patient records.</span></button><button class="action-card" data-go="patients"><span class="action-icon">P</span><strong>Patient directory</strong><span>${session.role === "doctor" ? "Open a new visit." : "Find a patient and visit."}</span></button><button class="action-card" data-go="emergency-search"><span class="action-icon">E</span><strong>Emergency access</strong><span>Audited minimum-data access.</span></button></div>`;
}
function renderNurseDashboard() { return dashboardForStaff("Nurse"); }
function renderDoctorDashboard() { return dashboardForStaff("Doctor"); }
function renderVisitQueue() {
  const title = session.role === "nurse" ? "Visits sent to nursing" : "Visits assigned to you";
  return `<div class="section-heading"><div><h2>${title}</h2><p>Open a visit to continue the same record.</p></div></div>${visitList(cache.visits)}`;
}
function patientRows(rows) {
  if (!rows.length) return `<div class="empty-state">No matching patients.</div>`;
  return rows.map((p) => `<article class="list-item"><div class="list-main"><div class="avatar">${initials(p.full_name)}</div><div><div class="list-title">${escapeHtml(p.full_name)}</div><div class="list-meta">${escapeHtml(p.public_id)} · ${escapeHtml(p.national_id)} · ${escapeHtml(p.phone)}</div></div></div><button class="button button-secondary" data-patient="${p.public_id}">Open</button></article>`).join("");
}
function renderPatients() {
  return `<article class="card"><div class="card-header"><div><h2>Patient directory</h2><p>${cache.patients.length} registered records</p></div></div><div class="card-body"><div class="search-row"><input id="patientFilter" class="input" placeholder="Search name, Patient ID or National ID" /></div></div><div id="patientResults" class="list">${patientRows(cache.patients)}</div></article>`;
}
function renderRegisterPatient() {
  return `<article class="card form-card"><div class="card-header"><div><h2>Register patient</h2><p>Only nurses and doctors can create patient accounts.</p></div></div><form id="registerPatientForm" class="card-body"><div class="form-grid"><div class="form-group"><label>Full name</label><input class="input" name="full_name" required /></div><div class="form-group"><label>National ID</label><input class="input" name="national_id" required /></div><div class="form-group"><label>Date of birth</label><input class="input" type="date" name="birthday" required /></div><div class="form-group"><label>Phone</label><input class="input" name="phone" required /></div><div class="form-group"><label>Portal username</label><input class="input" name="username" required /></div><div class="form-group"><label>Temporary password</label><input class="input" type="password" name="temporary_password" minlength="8" required /></div><div class="form-group"><label>Blood type</label><input class="input" name="blood_type" /></div><div class="form-group"><label>Emergency contact</label><input class="input" name="emergency_contact" /></div><div class="form-group full"><label>Allergies (comma-separated)</label><input class="input" name="allergies" /></div><div class="form-group full"><label>Chronic conditions (comma-separated)</label><input class="input" name="chronic_conditions" /></div><div class="form-group full"><label>Current medicines (comma-separated)</label><input class="input" name="current_medications" /></div></div><div class="form-actions"><button class="button button-primary">Register patient</button></div></form></article>`;
}
function renderPatientWorkspace() {
  const p = cache.patient;
  return `${patientHeader(p)}<div class="document-toolbar section"><div><strong>Connected visit actions</strong><span>${session.role === "doctor" ? "Open a visit before sending work to nursing." : "Open an existing visit from the list."}</span></div><div class="document-actions">${session.role === "doctor" ? `<button class="button button-primary" data-go="open-visit">Open new visit</button>` : ""}<button class="button button-secondary" data-action="staff-request-passport">Request passport</button><button class="button button-ghost" data-action="download-report">Download report</button></div></div><div class="grid grid-3 section"><article class="card clinical-card"><h3>Allergies</h3><p>${escapeHtml(listText(p.allergies))}</p></article><article class="card clinical-card"><h3>Conditions</h3><p>${escapeHtml(listText(p.chronic_conditions))}</p></article><article class="card clinical-card"><h3>Current medicines</h3><p>${escapeHtml(listText(p.current_medications))}</p></article></div><div class="section-heading section"><div><h2>Patient visit records</h2><p>Open a visit to add or review current data.</p></div></div>${visitList(cache.visits, "No active visit is assigned to your role for this patient.")}`;
}
function medicineFieldsHtml() {
  const options = cache.medicines.map((m) => `<option value="${m.public_id}">${escapeHtml(m.name)} - Stock ${m.stock} - ${money(m.unit_price)}</option>`).join("");
  const medicineLine = (index, optional = false) => `<div class="medicine-line"><div class="form-group full-mobile"><label>Medicine ${index}${optional ? " (optional)" : ""}</label><select class="select" name="inventory_public_id_${index}" ${optional ? "" : "required"}><option value="">${optional ? "No additional medicine" : "Select medicine"}</option>${options}</select></div><div class="form-group"><label>Dosage</label><input class="input" name="dosage_${index}" placeholder="Example: 1 tablet" ${optional ? "" : "required"} /></div><div class="form-group"><label>Frequency</label><input class="input" name="frequency_${index}" placeholder="Example: Every 8 hours" ${optional ? "" : "required"} /></div><div class="form-group"><label>Duration amount</label><input class="input" type="number" min="1" name="duration_value_${index}" placeholder="3" ${optional ? "" : "required"} /></div><div class="form-group"><label>Duration unit</label><select class="select" name="duration_unit_${index}"><option value="hours">Hours</option><option value="days" selected>Days</option><option value="weeks">Weeks</option></select></div><div class="form-group"><label>Or stop date</label><input class="input" type="date" name="duration_date_${index}" /></div><div class="form-group"><label>Quantity</label><input class="input" type="number" min="1" name="quantity_${index}" ${optional ? "" : "required"} /></div></div>`;
  return `${medicineLine(1)}<details class="optional-panel"><summary>Add another medicine</summary>${medicineLine(2, true)}</details>`;
}

function renderOpenVisit() {
  const p = cache.patient;
  return `${patientHeader(p)}<article class="card form-card section"><div class="card-header"><div><h2>Start today's visit</h2><p>Record what the patient is feeling, then choose the next step.</p></div></div><form id="openVisitForm" class="card-body"><div class="form-grid"><div class="form-group full"><label>Symptoms / patient complaint</label><textarea class="textarea" name="symptoms_text" placeholder="Example: Loss of appetite, headache and weakness" required></textarea></div><div class="form-group full"><label>Next step</label><select id="visitNextStep" class="select" name="next_step"><option value="nurse">Send to nurse for tests or observations</option><option value="pharmacy">Send directly to pharmacy</option></select></div></div><section id="nursePathPanel"><div class="form-grid"><div class="form-group full"><label>Instructions to nurse</label><textarea class="textarea" name="nurse_instructions" placeholder="Record vital signs, perform the listed tests, then return the visit to me." required></textarea></div></div><details class="optional-panel" open><summary>Tests or scans to perform</summary><p class="form-help">Leave the test names empty when only nursing observations are required.</p><div class="order-entry-grid"><div class="form-group"><label>First order type</label><select class="select" name="order_type_1"><option value="vitals">Vital signs</option><option value="lab_test">Laboratory test</option><option value="imaging">Scan / imaging</option><option value="procedure">Procedure</option><option value="other">Other</option></select></div><div class="form-group"><label>Test / task name</label><input class="input" name="test_name_1" placeholder="Malaria rapid diagnostic test" /></div><div class="form-group full"><label>Instructions</label><input class="input" name="instructions_1" /></div><div class="form-group"><label>Second order type</label><select class="select" name="order_type_2"><option value="">No second order</option><option value="vitals">Vital signs</option><option value="lab_test">Laboratory test</option><option value="imaging">Scan / imaging</option><option value="procedure">Procedure</option><option value="other">Other</option></select></div><div class="form-group"><label>Test / task name</label><input class="input" name="test_name_2" /></div><div class="form-group full"><label>Instructions</label><input class="input" name="instructions_2" /></div></div></details></section><section id="pharmacyPathPanel" hidden><div class="info-callout">Use this path when the patient can be treated without nursing tests or scans.</div><div class="form-grid"><div class="form-group full"><label>Treatment plan (optional)</label><textarea class="textarea" name="direct_treatment_plan" placeholder="Optional treatment note"></textarea></div><div class="form-group full"><label>Follow-up instructions</label><input class="input" name="direct_follow_up" placeholder="Optional" /></div></div>${medicineFieldsHtml()}</section><div class="form-actions"><button id="openVisitSubmit" class="button button-primary">Open visit and send to nurse</button></div></form></article>`;
}

function visitProgress(status) {
  const steps = ["sent_to_nurse", "nursing_in_progress", "returned_to_doctor", "doctor_review", "awaiting_pharmacy", "completed"];
  const specialMap = { awaiting_extra_test_approval: "nursing_in_progress", results_ready: "nursing_in_progress", partially_dispensed: "awaiting_pharmacy" };
  const normalized = specialMap[status] || status;
  const current = Math.max(0, steps.indexOf(normalized));
  return `<div class="visit-progress">${steps.map((step, index) => `<div class="visit-step ${index <= current ? "done" : ""} ${step === normalized ? "current" : ""}"><span>${index + 1}</span><small>${escapeHtml(titleCase(step))}</small></div>`).join("")}</div>`;
}
function renderVisitDetail() {
  const v = cache.visit;
  if (!v) return renderLoading();
  return `<div class="section-stack"><article class="card visit-summary-card"><div class="visit-title-row"><div><span class="eyebrow">${escapeHtml(v.public_id)}</span><h2>${escapeHtml(v.patient_name)}</h2><p>${escapeHtml(listText(v.symptoms))}</p></div>${statusBadge(v.status)}</div>${visitProgress(v.status)}<div class="grid grid-3"><div><span class="field-label">Assigned doctor</span><strong>${escapeHtml(v.assigned_doctor.full_name)}</strong></div><div><span class="field-label">Assigned nurse</span><strong>${escapeHtml(v.assigned_nurse?.full_name || "Not yet claimed")}</strong></div><div><span class="field-label">Opened</span><strong>${fmtDate(v.opened_at, true)}</strong></div></div></article><article class="card"><div class="card-header"><div><h2>Doctor's opening record</h2><p>Symptoms and instructions that started this visit.</p></div></div><div class="card-body"><table class="summary-table"><tr><th>Symptoms</th><td>${escapeHtml(listText(v.symptoms))}</td></tr>${v.nurse_instructions ? `<tr><th>Nurse instructions</th><td>${escapeHtml(v.nurse_instructions)}</td></tr>` : ""}${v.transfer_note ? `<tr><th>Doctor transfer</th><td>${escapeHtml(v.transfer_note)}</td></tr>` : ""}</table></div></article><div><div class="section-heading"><div><h2>Ordered tests and results</h2><p>Nurse-added tests require assigned doctor approval.</p></div></div>${testOrderList(v.test_orders)}</div>${session.role === "nurse" ? renderNurseVisitActions(v) : ""}${session.role === "doctor" ? renderDoctorVisitActions(v) : ""}<div><div class="section-heading"><h2>Visit notes</h2></div>${recordList(v.records)}</div>${v.clinical_findings ? `<article class="card"><div class="card-header"><div><h2>Doctor findings</h2><p>Review and treatment recorded on this visit.</p></div></div><div class="card-body"><table class="summary-table"><tr><th>Clinical findings</th><td>${escapeHtml(v.clinical_findings)}</td></tr><tr><th>Treatment plan</th><td>${escapeHtml(v.treatment_plan || "Not required")}</td></tr><tr><th>Follow-up</th><td>${escapeHtml(v.follow_up || "Not recorded")}</td></tr></table></div></article>` : ""}<div><div class="section-heading"><h2>Prescription and pharmacy outcome</h2></div>${prescriptionList(v.prescriptions)}</div></div>`;
}
function renderNurseVisitActions(v) {
  const active = ["sent_to_nurse", "nursing_in_progress", "awaiting_extra_test_approval", "results_ready"].includes(v.status);
  if (!active) return `<div class="info-callout">This visit has left the nursing stage.</div>`;
  if (!v.assigned_nurse) {
    return `<section class="section"><article class="card nurse-start-card"><div><span class="eyebrow">${escapeHtml(v.public_id)}</span><h2>Start nursing work</h2><p>Accept this visit to record the doctor-ordered tests, vital signs and observations.</p></div><button class="button button-primary" data-action="claim-visit">Start this visit</button></article></section>`;
  }
  const unresolved = v.test_orders.filter((o) => ["ordered", "in_progress"].includes(o.status));
  const completed = v.test_orders.filter((o) => o.status === "resulted");
  const awaitingApproval = v.test_orders.filter((o) => o.status === "pending_approval");
  const tasks = unresolved.length ? unresolved.map((o, index) => `<fieldset class="nurse-task"><legend><span class="task-number">${index + 1}</span><span><strong>${escapeHtml(o.test_name)}</strong><small>${escapeHtml(titleCase(o.order_type))}${o.instructions ? ` · ${escapeHtml(o.instructions)}` : ""}</small></span></legend><div class="form-grid"><div class="form-group full"><label>Result / findings</label><textarea class="textarea compact" name="order_result_${o.public_id}" placeholder="Enter the result when completed"></textarea></div><div class="form-group"><label>Result status</label><select class="select" name="order_status_${o.public_id}"><option value="normal">Normal</option><option value="abnormal">Abnormal</option><option value="critical">Critical</option></select></div><div class="form-group"><label>Reference (optional)</label><input class="input" name="order_reference_${o.public_id}" placeholder="Lab or scan number" /></div><div class="form-group full"><label>Short note (optional)</label><input class="input" name="order_notes_${o.public_id}" /></div></div></fieldset>`).join("") : `<div class="success-callout">All approved tests have results.</div>`;
  const completedList = completed.length ? `<details class="compact-details"><summary>${completed.length} completed result${completed.length === 1 ? "" : "s"}</summary><div class="compact-result-list">${completed.map((o) => `<div><strong>${escapeHtml(o.test_name)}</strong><span>${escapeHtml(o.result || "Result saved")} · ${statusBadge(o.result_status)}</span></div>`).join("")}</div></details>` : "";
  const approvalNotice = awaitingApproval.length ? `<div class="warning-callout"><strong>Waiting for doctor approval</strong><span>${awaitingApproval.map((o) => escapeHtml(o.test_name)).join(", ")}. Results cannot be entered until approved.</span></div>` : "";
  return `<section class="section"><div class="section-heading"><div><h2>Today's nursing work</h2><p>Complete the page from top to bottom, then use one save button.</p></div>${statusBadge(v.status)}</div><form id="nursingWorkflowForm" class="nurse-workflow"><article class="card"><div class="card-header"><div><h3>1. Vital signs and observations</h3><p>Enter only what was measured today.</p></div></div><div class="card-body"><div class="vitals-grid"><div class="form-group"><label>Temperature °C</label><input class="input" type="number" step="0.1" name="temperature_c" /></div><div class="form-group"><label>Blood pressure</label><input class="input" name="blood_pressure" /></div><div class="form-group"><label>Pulse bpm</label><input class="input" type="number" name="pulse_bpm" /></div><div class="form-group"><label>Oxygen %</label><input class="input" type="number" name="oxygen_saturation" /></div></div><div class="form-group"><label>Nursing observations (optional)</label><textarea class="textarea compact" name="nursing_notes" placeholder="Patient condition, procedure given, or important observation"></textarea></div></div></article><article class="card"><div class="card-header"><div><h3>2. Doctor-ordered tests and scans</h3><p>${unresolved.length} item${unresolved.length === 1 ? "" : "s"} still require results.</p></div></div><div class="card-body nurse-task-list">${approvalNotice}${tasks}${completedList}</div></article><div class="single-action-bar"><div><strong>One-step completion</strong><span>Filled results are saved. When every approved test is complete, the visit automatically returns to the doctor.</span></div><button class="button button-primary">Save nursing work</button></div></form><details class="card compact-details section"><summary>Need a test the doctor did not order?</summary><form id="extraTestForm" class="card-body"><p class="form-help">Request approval first. The test will remain locked until the assigned doctor approves it.</p><div class="form-grid"><div class="form-group"><label>Type</label><select class="select" name="order_type"><option value="lab_test">Laboratory test</option><option value="imaging">Scan / imaging</option><option value="vitals">Vital signs</option><option value="procedure">Procedure</option><option value="other">Other</option></select></div><div class="form-group"><label>Test name (custom allowed)</label><input class="input" name="test_name" required /></div><div class="form-group full"><label>Reason</label><textarea class="textarea compact" name="reason" required></textarea></div></div><div class="form-actions"><button class="button button-secondary">Send approval request</button></div></form></details></section>`;
}
function renderDoctorVisitActions(v) {
  const pending = v.test_orders.filter((o) => o.status === "pending_approval");
  const pendingHtml = pending.length ? `<article class="card"><div class="card-header"><div><h3>Additional test approval</h3><p>Nurse requested a test that was not in the original instructions.</p></div></div><div class="list">${pending.map((o) => `<div class="list-item"><div class="list-main"><div class="avatar">T</div><div><div class="list-title">${escapeHtml(o.test_name)}</div><div class="list-meta">${escapeHtml(o.instructions || "No reason entered")} - Requested by ${escapeHtml(o.requested_by.full_name)}</div></div></div><div class="list-actions"><button class="button button-primary" data-approve-test="${o.public_id}">Approve</button><button class="button button-danger" data-reject-test="${o.public_id}">Reject</button></div></div>`).join("")}</div></article>` : "";
  const canReview = ["returned_to_doctor", "doctor_review"].includes(v.status) && !v.prescriptions.length;
  const reviewAndPrescription = canReview ? `<article class="card"><div class="card-header"><div><h3>Review findings and prescribe</h3><p>Record the important findings and send the medicine order to pharmacy from this page.</p></div></div><form id="doctorReviewPrescriptionForm" class="card-body"><div class="form-grid"><div class="form-group full"><label>Clinical findings after reviewing results</label><textarea class="textarea" name="clinical_findings" required>${escapeHtml(v.clinical_findings || "")}</textarea></div><div class="form-group full"><label>Treatment plan (optional)</label><textarea class="textarea" name="treatment_plan">${escapeHtml(v.treatment_plan || "")}</textarea></div><div class="form-group full"><label>Follow-up instructions</label><input class="input" name="follow_up" value="${escapeHtml(v.follow_up || "")}" /></div></div><div class="section-heading"><div><h3>Medicines</h3><p>Select medicines and duration, then send this visit to pharmacy.</p></div></div>${medicineFieldsHtml()}<div class="form-actions"><button class="button button-primary" ${cache.medicines.length ? "" : "disabled"}>Send to pharmacy</button></div></form></article>` : "";
  const doctorOptions = cache.doctors.filter((d) => d.public_id !== session.public_id).map((d) => `<option value="${d.public_id}">${escapeHtml(d.full_name)}</option>`).join("");
  const transfer = !["completed", "awaiting_pharmacy", "partially_dispensed"].includes(v.status) && doctorOptions ? `<article class="card"><div class="card-header"><div><h3>Transfer to another doctor</h3><p>The current assigned doctor must approve the transfer.</p></div></div><form id="transferVisitForm" class="card-body"><div class="form-grid"><div class="form-group"><label>Target doctor</label><select class="select" name="target_doctor_public_id" required><option value="">Select doctor</option>${doctorOptions}</select></div><div class="form-group full"><label>Transfer reason</label><textarea class="textarea" name="reason" required></textarea></div></div><div class="form-actions"><button class="button button-secondary">Approve transfer</button></div></form></article>` : "";
  return `<section class="section"><div class="section-heading"><div><h2>Doctor actions</h2><p>Approve requested tests, review findings, prescribe, or approve a transfer.</p></div></div><div class="section-stack">${pendingHtml}${reviewAndPrescription}${transfer}</div></section>`;
}

function renderPassportRequests() {
  if (!cache.passports.length) return emptyState("HP", "No passport requests", "Patients or staff can create a request.");
  return `<div class="card"><div class="list">${cache.passports.map((h) => `<article class="list-item"><div class="list-main"><div class="avatar">HP</div><div><div class="list-title">${escapeHtml(h.public_id)} · Patient ${escapeHtml(h.patient_public_id)}</div><div class="list-meta">Requested by ${escapeHtml(h.requested_by_name)} · ${fmtDate(h.requested_at, true)}${h.verification_code ? `<br />Code: ${escapeHtml(h.verification_code)}` : ""}</div></div></div><div class="list-actions">${statusBadge(h.status)}${session.role === "doctor" && h.status === "requested" ? `<button class="button button-primary" data-issue-passport="${h.public_id}">Issue</button>` : ""}</div></article>`).join("")}</div></div>`;
}
function renderAppointments() {
  if (!cache.appointments.length) return emptyState("A", "No appointments", "No patient requests are waiting.");
  return `<div class="card"><div class="list">${cache.appointments.map((a) => `<article class="list-item"><div class="list-main"><div class="avatar">A</div><div><div class="list-title">${escapeHtml(a.patient_name)} · ${escapeHtml(a.public_id)}</div><div class="list-meta">Requested ${fmtDate(a.requested_date)}<br />${escapeHtml(a.reason)}</div></div></div><div class="list-actions">${statusBadge(a.status)}${session.role === "doctor" && ["pending", "urgent"].includes(a.status) ? `<button class="button button-primary" data-approve-appointment="${a.public_id}">Approve</button><button class="button button-ghost" data-reject-appointment="${a.public_id}">Reject</button>` : ""}</div></article>`).join("")}</div></div>`;
}
function renderEmergencySearch() {
  return `<article class="card form-card emergency-shell"><div class="emergency-header"><strong>Emergency Access</strong><p>Every successful access is recorded.</p></div><form id="emergencyForm" class="card-body"><div class="form-grid"><div class="form-group full"><label>Patient ID or National ID</label><input class="input" name="identifier" placeholder="P-1001 or MW-NID-20481" required /></div><div class="form-group"><label>Emergency category</label><select class="select" name="category"><option>Unconscious patient</option><option>Major trauma</option><option>Severe allergic reaction</option><option>Other emergency</option></select></div><div class="form-group full"><label>Clinical justification</label><textarea class="textarea" name="justification" minlength="10" required></textarea></div></div><div class="form-actions"><button class="button button-danger">Access minimum summary</button></div></form></article>`;
}
function renderEmergencySummary() {
  const e = cache.emergency;
  if (!e) return emptyState("E", "No emergency summary", "Use Emergency Access first.", "emergency-search", "Search");
  return `<article class="card emergency-summary"><div class="emergency-summary-head"><div><span>EMERGENCY SUMMARY</span><h2>${escapeHtml(e.full_name)}</h2><p>${escapeHtml(e.patient_public_id)}</p></div><div class="blood-chip"><span>Blood</span><strong>${escapeHtml(e.blood_type || "—")}</strong></div></div><div class="grid grid-2"><div class="summary-block"><span>Allergies</span><strong>${escapeHtml(listText(e.allergies))}</strong></div><div class="summary-block"><span>Current medicines</span><strong>${escapeHtml(listText(e.current_medications))}</strong></div><div class="summary-block"><span>Chronic conditions</span><strong>${escapeHtml(listText(e.chronic_conditions))}</strong></div><div class="summary-block"><span>Last diagnosis</span><strong>${escapeHtml(e.last_diagnosis || "Not recorded")}</strong></div><div class="summary-block full"><span>Emergency contact</span><strong>${escapeHtml(e.emergency_contact || "Not recorded")}</strong></div></div><div class="audit-stamp">Access recorded ${fmtDate(e.accessed_at, true)}</div></article>`;
}
function renderAudit() {
  if (!cache.audit.length) return emptyState("L", "No audit events", "No events have been recorded.");
  return `<div class="card"><div class="list">${cache.audit.map((a) => `<article class="list-item"><div class="list-main"><div class="avatar">${escapeHtml(a.actor_role.slice(0, 2).toUpperCase())}</div><div><div class="list-title">${escapeHtml(titleCase(a.action))}</div><div class="list-meta">${fmtDate(a.created_at, true)} · ${escapeHtml(a.actor_role)}<br />${escapeHtml(a.detail)}</div></div></div></article>`).join("")}</div></div>`;
}

function renderPharmacyDashboard() {
  const low = cache.inventory.filter((i) => i.stock <= i.reorder_level).length;
  const pending = cache.pharmacyQueue || [];
  const queueHtml = pending.length ? `<div class="card"><div class="list pharmacy-queue-list">${pending.map((entry, index) => { const rx = entry.prescription; return `<article class="list-item queue-row"><div class="queue-number">${index + 1}</div><div class="list-main"><div class="avatar">Rx</div><div><div class="list-title">${escapeHtml(entry.patient.full_name)} · ${escapeHtml(rx.public_id)}</div><div class="list-meta">${escapeHtml(entry.patient.public_id)} · Visit ${escapeHtml(rx.visit_public_id || "Unlinked")}<br />${rx.items.map((i) => `${escapeHtml(i.medicine_name)} (${i.quantity_pending ?? i.quantity_remaining} pending)`).join(" · ")}</div></div></div><div class="list-actions">${statusBadge(rx.status)}<button class="button button-primary" data-pharmacy-patient="${escapeHtml(entry.patient.public_id)}" data-prescription-id="${escapeHtml(rx.public_id)}">Serve patient</button></div></article>`; }).join("")}</div></div>` : emptyState("Rx", "No patients waiting", "New doctor prescriptions will appear here automatically.");
  return `<div class="grid grid-3"><article class="card stat-card"><div class="stat-label">Waiting for pharmacy</div><div class="stat-value">${pending.length}</div><div class="stat-caption">Unresolved prescriptions</div></article><article class="card stat-card"><div class="stat-label">Receipts today / history</div><div class="stat-value">${cache.receipts.length}</div><div class="stat-caption">Recorded payments</div></article><article class="card stat-card"><div class="stat-label">Low / out of stock</div><div class="stat-value">${low}</div><div class="stat-caption">At or below reorder level</div></article></div><div class="section-heading section"><div><h2>Patients waiting to pay or collect medicine</h2><p>Oldest prescriptions appear first. Search is only needed for a previous or specific patient.</p></div><button class="button button-secondary" data-go="pharmacy-search">Search patient</button></div>${queueHtml}<div class="action-grid section"><button class="action-card" data-go="inventory"><span class="action-icon">I</span><strong>Manage inventory</strong><span>Restock and update prices.</span></button><button class="action-card" data-go="receipts"><span class="action-icon">R</span><strong>View receipts</strong><span>Review medicine payments.</span></button></div>`;
}
function renderPharmacySearch() {
  return `<article class="card form-card"><div class="card-header"><div><h2>Restricted patient lookup</h2><p>Only current prescription information is returned.</p></div></div><form id="pharmacySearchForm" class="card-body"><div class="search-row"><input class="input" name="identifier" placeholder="Exact full name, Patient ID or National ID" required /><button class="button button-primary">Search</button></div></form></article>`;
}
function renderPharmacyPatient() {
  const result = cache.pharmacy;
  if (!result) return emptyState("Rx", "No patient selected", "Search for a prescription first.", "pharmacy-search", "Search");
  return `<div class="pharmacy-workspace"><article class="card minimum-identity"><div class="profile-hero"><div class="profile-avatar">${initials(result.patient.full_name)}</div><div><h2>${escapeHtml(result.patient.full_name)}</h2><p>${escapeHtml(result.patient.public_id)} · ${escapeHtml(result.patient.national_id)}<br />Born ${fmtDate(result.patient.birthday)}</p></div></div></article>${prescriptionList(result.prescriptions, { pharmacy: true })}<article class="card"><div class="card-header"><div><h2>Selected prescription action</h2><p>Enter only the quantities the patient is paying for now.</p></div></div><div id="dispensePanel" class="card-body">${selectedPrescriptionPanel(result.prescriptions)}</div></article></div>`;
}
function selectedPrescriptionPanel(items) {
  const rx = items.find((x) => x.public_id === selectedPrescriptionId) || items.find((x) => ["awaiting_pharmacy", "partially_dispensed"].includes(x.status));
  if (!rx) return `<div class="info-callout">No prescription is awaiting pharmacy action.</div>`;
  selectedPrescriptionId = rx.public_id;
  const unresolved = rx.items.filter((i) => i.quantity_remaining > 0 && i.status !== "patient_advised_external");
  return `<div class="pharmacy-clinical-minimum"><strong>Doctor prescription</strong><span>${escapeHtml(rx.public_id)} · Visit ${escapeHtml(rx.visit_public_id || "Unlinked")} · ${escapeHtml(rx.diagnosis)} · ${escapeHtml(rx.doctor.full_name)}</span></div><form id="dispenseForm"><input type="hidden" name="prescription_id" value="${escapeHtml(rx.public_id)}" /><div class="dispense-lines">${unresolved.map((item) => { const inventory = cache.inventory.find((inv) => inv.public_id === item.inventory_public_id); const max = Math.min(item.quantity_remaining, inventory?.stock ?? 0); return `<div class="dispense-line"><div><strong>${escapeHtml(item.medicine_name)}</strong><small>Prescribed ${item.quantity} · Already dispensed ${item.quantity_dispensed} · Remaining ${item.quantity_remaining} · Hospital stock ${inventory?.stock ?? "Not linked"}</small></div><div class="form-group"><label>Dispense now</label><input class="input" type="number" min="0" max="${max}" value="${max}" name="dispense_${item.public_id}" /></div><label class="check-line"><input type="checkbox" name="unavailable_${item.public_id}" /> Remaining unavailable / buy externally</label></div>`; }).join("")}</div><div class="form-grid"><div class="form-group"><label>Payment method</label><select class="select" name="payment_method"><option>Cash</option><option>Mobile money</option><option>Card</option><option>Insurance</option></select></div><div class="form-group"><label>Dispensing fee (MK)</label><input class="input" type="number" min="0" step="0.01" name="dispensing_fee" value="500" /></div><div class="form-group full"><label>Unavailable note</label><textarea class="textarea" name="unavailable_note">Patient advised to purchase externally</textarea></div></div><div class="form-actions"><button class="button button-primary" name="action" value="dispense">Receive payment for selected quantities</button><button class="button button-danger" name="action" value="unavailable">Record checked items unavailable</button></div></form>`;
}
function renderInventory() {
  if (!cache.inventory.length) return emptyState("I", "No inventory", "No medicines are configured.");
  return `<div class="card table-card"><div class="responsive-table"><table><thead><tr><th>Medicine</th><th>Unit</th><th>Stock</th><th>Reorder</th><th>Price</th><th>Actions</th></tr></thead><tbody>${cache.inventory.map((i) => `<tr><td><strong>${escapeHtml(i.name)}</strong><br /><small>${escapeHtml(i.public_id)}</small></td><td>${escapeHtml(i.unit)}</td><td>${i.stock}</td><td>${i.reorder_level}</td><td>${money(i.unit_price)}</td><td><div class="table-actions"><button class="button button-secondary" data-restock="${i.public_id}">Restock</button><button class="button button-ghost" data-price="${i.public_id}">Price</button></div></td></tr>`).join("")}</tbody></table></div></div>`;
}
function renderReceipts() {
  if (!cache.receipts.length) return emptyState("R", "No receipts", "No payments have been recorded.");
  return `<div class="card"><div class="list">${cache.receipts.map((r) => `<article class="list-item"><div class="list-main"><div class="avatar">R</div><div><div class="list-title">${escapeHtml(r.public_id)} · ${money(r.total)}</div><div class="list-meta">${fmtDate(r.paid_at, true)} · ${escapeHtml(r.payment_method)}<br />Patient ${escapeHtml(r.patient_public_id)} · Prescription ${escapeHtml(r.prescription_public_id)} · Visit ${escapeHtml(r.visit_public_id || "Unlinked")}</div></div></div><button class="button button-secondary" data-receipt="${r.public_id}">Open</button></article>`).join("")}</div></div>`;
}
function renderReceipt() {
  const r = cache.receipt;
  if (!r) return renderLoading();
  return `<article class="receipt-paper"><div class="receipt-brand"><div class="brand-mark">+</div><div><strong>Beckmark Health Pharmacy</strong><span>${escapeHtml(currentFacility()?.name || "")}</span></div></div><div class="receipt-number">${escapeHtml(r.public_id)}</div><div class="receipt-meta"><div><span>Patient</span><strong>${escapeHtml(r.patient_public_id)}</strong></div><div><span>Visit</span><strong>${escapeHtml(r.visit_public_id || "Unlinked")}</strong></div><div><span>Prescription</span><strong>${escapeHtml(r.prescription_public_id)}</strong></div><div><span>Paid</span><strong>${fmtDate(r.paid_at, true)}</strong></div><div><span>Method</span><strong>${escapeHtml(r.payment_method)}</strong></div></div><table class="receipt-table"><thead><tr><th>Medicine</th><th>Qty</th><th>Unit price</th><th>Total</th></tr></thead><tbody>${r.items.map((i) => `<tr><td>${escapeHtml(i.medicine_name)}</td><td>${i.quantity}</td><td>${money(i.unit_price)}</td><td>${money(i.line_total)}</td></tr>`).join("")}</tbody></table><div class="receipt-totals"><div><span>Medicine subtotal</span><strong>${money(r.medicine_subtotal)}</strong></div><div><span>Dispensing fee</span><strong>${money(r.dispensing_fee)}</strong></div><div class="grand-total"><span>Total paid</span><strong>${money(r.total)}</strong></div></div><div class="receipt-footer">Dispensed by ${escapeHtml(r.pharmacist.full_name)}<br />Development receipt — synthetic data only</div><div class="form-actions no-print"><button class="button button-primary" data-action="download-current-receipt">Download PDF</button><button class="button button-secondary" onclick="window.print()">Print</button></div></article>`;
}
function renderAccount() {
  return `<div class="grid grid-2"><article class="card"><div class="profile-hero"><div class="profile-avatar">${initials(session.full_name)}</div><div><h2>${escapeHtml(session.full_name)}</h2><p>${escapeHtml(session.role)} · ${escapeHtml(session.public_id)}</p></div></div><table class="summary-table"><tr><th>Username</th><td>${escapeHtml(session.username)}</td></tr><tr><th>Facility</th><td>${escapeHtml(currentFacility()?.name || "Not assigned")}</td></tr><tr><th>API</th><td>${escapeHtml(apiBaseUrl)}</td></tr></table></article><article class="card danger-zone"><div class="card-header"><div><h2>Log out</h2><p>Remove the local access token.</p></div></div><div class="card-body"><button class="button button-danger" data-action="logout">Log out now</button></div></article></div><article class="card section"><div class="card-header"><div><h2>Backend connection</h2><p>Change this only if FastAPI uses another host or port.</p></div></div><form id="apiConfigForm" class="card-body"><div class="form-group"><label>API base URL</label><input class="input" name="apiUrl" value="${escapeHtml(apiBaseUrl)}" required /></div><div class="form-actions"><button class="button button-secondary">Save and reconnect</button></div></form></article>`;
}

async function handleLogin(event) {
  event.preventDefault();
  const roleName = event.currentTarget.dataset.role;
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    const response = await apiJson("/auth/login", "POST", { username: String(fd.get("username")).trim(), password: String(fd.get("password")) });
    if (response.user.role !== roleName) throw new Error(`This account belongs to the ${titleCase(response.user.role)} role.`);
    storeSession(response.user, response.access_token);
    await loadFacilities();
    route = session.must_change_password ? "change-password" : homeRoute(session.role);
    await loadRouteData();
    toast("Login successful.");
  });
}
async function handleApiConfig(event) {
  event.preventDefault();
  apiBaseUrl = String(new FormData(event.currentTarget).get("apiUrl")).trim().replace(/\/$/, "");
  localStorage.setItem(API_URL_KEY, apiBaseUrl);
  toast("API URL saved.");
  await verifyBackend();
}
async function handleRegisterPatient(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    const patient = await apiJson("/patients", "POST", {
      full_name: fd.get("full_name"), national_id: fd.get("national_id"), birthday: fd.get("birthday"), phone: fd.get("phone"),
      username: fd.get("username"), temporary_password: fd.get("temporary_password"), facility_id: session.facility_id,
      blood_type: fd.get("blood_type") || null, emergency_contact: fd.get("emergency_contact") || null,
      allergies: splitCsv(fd.get("allergies")), chronic_conditions: splitCsv(fd.get("chronic_conditions")), current_medications: splitCsv(fd.get("current_medications")),
    });
    selectedPatientId = patient.public_id;
    cache.patient = patient;
    route = "patient-workspace";
    cache.visits = [];
    toast(`Patient ${patient.full_name} registered.`);
  });
}
function durationFromForm(fd, index) {
  const stopDate = String(fd.get(`duration_date_${index}`) || "").trim();
  if (stopDate) return `Until ${stopDate}`;
  const amount = Number(fd.get(`duration_value_${index}`));
  const unit = String(fd.get(`duration_unit_${index}`) || "days");
  if (!amount || amount < 1) throw new Error(`Enter a duration for medicine ${index}.`);
  return `${amount} ${unit}`;
}

function prescriptionItemsFromForm(fd) {
  const items = [];
  for (const index of [1, 2]) {
    const inventoryId = String(fd.get(`inventory_public_id_${index}`) || "");
    if (!inventoryId) continue;
    const inventory = cache.medicines.find((m) => m.public_id === inventoryId);
    const dosage = String(fd.get(`dosage_${index}`) || "").trim();
    const frequency = String(fd.get(`frequency_${index}`) || "").trim();
    const quantity = Number(fd.get(`quantity_${index}`));
    if (!dosage || !frequency || !quantity) throw new Error(`Complete all medicine ${index} fields.`);
    items.push({
      inventory_public_id: inventoryId,
      medicine_name: inventory?.name || "Medicine",
      dosage,
      frequency,
      duration: durationFromForm(fd, index),
      quantity,
    });
  }
  if (!items.length) throw new Error("Select at least one medicine.");
  return items;
}

async function handleOpenVisit(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  const nextStep = String(fd.get("next_step") || "nurse");
  const symptomText = String(fd.get("symptoms_text") || "").trim();
  const symptoms = splitCsv(symptomText.replace(/\n/g, ","));
  const orders = [];

  if (nextStep === "nurse") {
    for (const index of [1, 2]) {
      const type = String(fd.get(`order_type_${index}`) || "");
      const name = String(fd.get(`test_name_${index}`) || "").trim();
      if (type && name) orders.push({ order_type: type, test_name: name, instructions: String(fd.get(`instructions_${index}`) || "").trim() || null });
    }
  }

  const directItems = nextStep === "pharmacy" ? prescriptionItemsFromForm(fd) : [];

  await action(async () => {
    const visit = await apiJson("/visits", "POST", {
      patient_public_id: selectedPatientId,
      symptoms,
      nurse_instructions: nextStep === "nurse" ? String(fd.get("nurse_instructions") || "").trim() : null,
      orders,
      destination: nextStep,
    });
    selectedVisitId = visit.public_id;

    if (nextStep === "pharmacy") {
      const treatmentPlan = String(fd.get("direct_treatment_plan") || "").trim();
      const followUp = String(fd.get("direct_follow_up") || "").trim() || null;
      await apiJson(`/visits/${visit.public_id}/prescriptions`, "POST", {
        diagnosis: symptomText.slice(0, 250),
        clinical_note: treatmentPlan || symptomText,
        follow_up: followUp,
        items: directItems,
      });
      cache.visit = await apiFetch(`/visits/${visit.public_id}`);
      route = "visit-detail";
      cache.doctors = await apiFetch("/staff/doctors");
      toast(`Visit ${visit.public_id} sent directly to pharmacy.`);
      return;
    }

    cache.visit = visit;
    route = "visit-detail";
    cache.doctors = await apiFetch("/staff/doctors");
    toast(`Visit ${visit.public_id} sent to nursing.`);
  });
}

async function handleNursingEntry(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  const structured = {};
  for (const key of ["temperature_c", "blood_pressure", "pulse_bpm", "oxygen_saturation"]) {
    const value = String(fd.get(key) || "").trim();
    if (value) structured[key] = value;
  }
  await action(async () => {
    cache.visit = await apiJson(`/visits/${selectedVisitId}/nursing-records`, "POST", {
      record_type: fd.get("record_type"), title: fd.get("title"), details: fd.get("details"), result_status: fd.get("result_status"), structured_data: structured,
    });
    toast("Nursing entry added to the visit.");
  });
}
async function handleNursingWorkflow(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    const structured = {};
    for (const key of ["temperature_c", "blood_pressure", "pulse_bpm", "oxygen_saturation"]) {
      const value = String(fd.get(key) || "").trim();
      if (value) structured[key] = value;
    }
    const nursingNotes = String(fd.get("nursing_notes") || "").trim();
    if (Object.keys(structured).length || nursingNotes) {
      cache.visit = await apiJson(`/visits/${selectedVisitId}/nursing-records`, "POST", {
        record_type: "intake",
        title: "Nursing assessment",
        details: nursingNotes || "Vital signs recorded.",
        result_status: "not_applicable",
        structured_data: structured,
      });
    }
    let saved = 0;
    const unresolved = cache.visit.test_orders.filter((o) => ["ordered", "in_progress"].includes(o.status));
    for (const order of unresolved) {
      const result = String(fd.get(`order_result_${order.public_id}`) || "").trim();
      if (!result) continue;
      cache.visit = await apiJson(`/visits/${selectedVisitId}/test-orders/${order.public_id}/result`, "POST", {
        result,
        result_status: fd.get(`order_status_${order.public_id}`) || "normal",
        attachment_reference: String(fd.get(`order_reference_${order.public_id}`) || "").trim() || null,
        nurse_notes: String(fd.get(`order_notes_${order.public_id}`) || "").trim() || null,
      });
      saved += 1;
    }
    const stillPending = cache.visit.test_orders.filter((o) => ["pending_approval", "ordered", "in_progress"].includes(o.status));
    if (!stillPending.length) {
      cache.visit = await apiFetch(`/visits/${selectedVisitId}/return-to-doctor`, { method: "POST" });
      toast("Nursing work saved and the visit returned to the doctor.");
    } else {
      toast(`${saved ? `${saved} result${saved === 1 ? "" : "s"} saved. ` : ""}${stillPending.length} test${stillPending.length === 1 ? "" : "s"} still pending.`);
    }
  });
}

async function handleExtraTest(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    cache.visit = await apiJson(`/visits/${selectedVisitId}/extra-test-requests`, "POST", { order_type: fd.get("order_type"), test_name: fd.get("test_name"), reason: fd.get("reason") });
    toast("Extra test sent to the assigned doctor for approval.");
  });
}
async function handleTestResult(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  const orderId = event.currentTarget.dataset.orderId;
  await action(async () => {
    cache.visit = await apiJson(`/visits/${selectedVisitId}/test-orders/${orderId}/result`, "POST", {
      result: fd.get("result"), result_status: fd.get("result_status"), attachment_reference: fd.get("attachment_reference") || null, nurse_notes: fd.get("nurse_notes") || null,
    });
    toast("Test result saved on the visit.");
  });
}
async function handleDoctorReviewPrescription(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  const findings = String(fd.get("clinical_findings") || "").trim();
  const treatmentPlan = String(fd.get("treatment_plan") || "").trim();
  const followUp = String(fd.get("follow_up") || "").trim() || null;
  const items = prescriptionItemsFromForm(fd);

  await action(async () => {
    cache.visit = await apiJson(`/visits/${selectedVisitId}/doctor-review`, "POST", {
      final_diagnosis: null,
      clinical_findings: findings,
      treatment_plan: treatmentPlan || null,
      follow_up: followUp,
    });
    await apiJson(`/visits/${selectedVisitId}/prescriptions`, "POST", {
      diagnosis: findings.slice(0, 250),
      clinical_note: treatmentPlan || findings,
      follow_up: followUp,
      items,
    });
    cache.visit = await apiFetch(`/visits/${selectedVisitId}`);
    toast("Findings saved and prescription sent to pharmacy.");
  });
}

async function handleTransferVisit(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    cache.visit = await apiJson(`/visits/${selectedVisitId}/transfer`, "POST", { target_doctor_public_id: fd.get("target_doctor_public_id"), reason: fd.get("reason") });
    toast("Visit transferred with doctor approval.");
  });
}
async function handleAppointment(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    await apiJson("/appointments", "POST", { requested_date: fd.get("requested_date"), reason: fd.get("reason"), urgent: fd.get("urgent") === "true" });
    route = "appointment-status";
    cache.appointments = await apiFetch("/appointments");
    toast("Appointment request submitted.");
  });
}
async function handlePharmacySearch(event) {
  event.preventDefault();
  const identifier = String(new FormData(event.currentTarget).get("identifier")).trim();
  await action(async () => {
    cache.pharmacy = await apiFetch(`/pharmacy/search?identifier=${encodeURIComponent(identifier)}`);
    cache.inventory = await apiFetch("/inventory");
    selectedPrescriptionId = null;
    route = "pharmacy-patient";
    toast("Current prescription details loaded.");
  });
}
async function handleDispense(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  const rxId = String(fd.get("prescription_id"));
  const rx = cache.pharmacy.prescriptions.find((item) => item.public_id === rxId);
  const submitter = event.submitter?.value || "dispense";
  await action(async () => {
    if (submitter === "unavailable") {
      const itemIds = rx.items.filter((item) => fd.get(`unavailable_${item.public_id}`) === "on").map((item) => item.public_id);
      if (!itemIds.length) throw new Error("Check at least one unavailable medicine item.");
      const outcome = await apiJson(`/pharmacy/prescriptions/${rxId}/unavailable`, "POST", { note: fd.get("unavailable_note") || "Patient advised to purchase externally", item_public_ids: itemIds });
      cache.pharmacy = await apiFetch(`/pharmacy/search?identifier=${encodeURIComponent(cache.pharmacy.patient.public_id)}`);
      cache.pharmacyQueue = await apiFetch("/pharmacy/queue");
      toast(outcome.status === "completed" ? "Hospital pharmacy work completed. Unavailable medicine must be purchased externally." : "Unavailable medicine recorded. Patient advised to purchase externally.");
      return;
    }
    const items = rx.items.map((item) => ({ prescription_item_public_id: item.public_id, quantity: Number(fd.get(`dispense_${item.public_id}`) || 0) })).filter((line) => line.quantity > 0);
    if (!items.length) throw new Error("Enter at least one quantity to dispense.");
    const receipt = await apiJson(`/pharmacy/prescriptions/${rxId}/dispense`, "POST", { payment_method: fd.get("payment_method"), dispensing_fee: Number(fd.get("dispensing_fee") || 0), items });
    selectedReceiptId = receipt.public_id;
    cache.receipt = receipt;
    route = "receipt-detail";
    toast("Payment received. Selected quantities were deducted from inventory.");
  });
}
async function handleEmergency(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    cache.emergency = await apiJson("/emergency-access", "POST", { identifier: fd.get("identifier"), category: fd.get("category"), justification: fd.get("justification") });
    route = "emergency-summary";
    toast("Emergency access recorded.");
  });
}

function bindEvents() {
  document.querySelectorAll("[data-go]").forEach((button) => button.addEventListener("click", () => {
    const next = button.dataset.go;
    if (next === "welcome") { route = "welcome"; render(); } else navigate(next);
  }));
  document.querySelectorAll("[data-login-role]").forEach((button) => button.addEventListener("click", () => { route = `login-${button.dataset.loginRole}`; render(); }));
  document.querySelectorAll("[data-patient]").forEach((button) => button.addEventListener("click", () => navigate("patient-workspace", { patientId: button.dataset.patient })));
  document.querySelectorAll("[data-visit]").forEach((button) => button.addEventListener("click", () => navigate("visit-detail", { visitId: button.dataset.visit })));
  document.querySelectorAll("[data-receipt]").forEach((button) => button.addEventListener("click", () => navigate("receipt-detail", { receiptId: button.dataset.receipt })));
  document.querySelectorAll("[data-select-rx]").forEach((button) => button.addEventListener("click", () => { selectedPrescriptionId = button.dataset.selectRx; render(); document.getElementById("dispensePanel")?.scrollIntoView({ behavior: "smooth" }); }));
  document.querySelectorAll("[data-pharmacy-patient]").forEach((button) => button.addEventListener("click", () => action(async () => {
    cache.pharmacy = await apiFetch(`/pharmacy/search?identifier=${encodeURIComponent(button.dataset.pharmacyPatient)}`);
    cache.inventory = await apiFetch("/inventory");
    selectedPrescriptionId = button.dataset.prescriptionId || null;
    route = "pharmacy-patient";
    toast("Prescription opened from the waiting queue.");
  })));
  document.querySelectorAll("[data-action='logout']").forEach((button) => button.addEventListener("click", () => { clearSession(); route = "welcome"; render(); toast("Logged out."); }));
  document.querySelectorAll("[data-action='refresh']").forEach((button) => button.addEventListener("click", () => navigate(route)));
  document.querySelectorAll("[data-action='mobile-menu']").forEach((button) => button.addEventListener("click", () => { mobileDrawerOpen = true; render(); }));
  document.querySelectorAll("[data-action='close-mobile-menu']").forEach((button) => button.addEventListener("click", () => { mobileDrawerOpen = false; render(); }));
  document.querySelectorAll("[data-action='claim-visit']").forEach((button) => button.addEventListener("click", () => action(async () => { cache.visit = await apiFetch(`/visits/${selectedVisitId}/claim-nursing`, { method: "POST" }); toast("Visit assigned to you."); })));
  document.querySelectorAll("[data-action='return-to-doctor']").forEach((button) => button.addEventListener("click", () => action(async () => { cache.visit = await apiFetch(`/visits/${selectedVisitId}/return-to-doctor`, { method: "POST" }); toast("Visit returned to the assigned doctor."); })));
  document.querySelectorAll("[data-approve-test]").forEach((button) => button.addEventListener("click", () => action(async () => { const note = prompt("Approval note (optional):", "Approved") || null; cache.visit = await apiJson(`/visits/${selectedVisitId}/test-orders/${button.dataset.approveTest}/approve`, "POST", { note }); toast("Additional test approved."); })));
  document.querySelectorAll("[data-reject-test]").forEach((button) => button.addEventListener("click", () => action(async () => { const note = prompt("Reason for rejection:", "Not clinically required") || "Rejected"; cache.visit = await apiJson(`/visits/${selectedVisitId}/test-orders/${button.dataset.rejectTest}/reject`, "POST", { note }); toast("Additional test rejected."); })));
  document.querySelectorAll("[data-approve-appointment]").forEach((button) => button.addEventListener("click", () => action(async () => { await apiJson(`/appointments/${button.dataset.approveAppointment}/approve`, "POST", {}); cache.appointments = await apiFetch("/appointments"); toast("Appointment approved."); })));
  document.querySelectorAll("[data-reject-appointment]").forEach((button) => button.addEventListener("click", () => action(async () => { const reason = prompt("Reason for rejection (optional):", "") || null; await apiJson(`/appointments/${button.dataset.rejectAppointment}/reject`, "POST", { reason }); cache.appointments = await apiFetch("/appointments"); toast("Appointment rejected."); })));
  document.querySelectorAll("[data-issue-passport]").forEach((button) => button.addEventListener("click", () => action(async () => { await apiFetch(`/passports/${button.dataset.issuePassport}/issue`, { method: "POST" }); cache.passports = await apiFetch("/passports"); toast("Verified health passport issued."); })));
  document.querySelectorAll("[data-restock]").forEach((button) => button.addEventListener("click", () => { const quantity = Number(prompt("Quantity to add:", "10")); if (quantity > 0) action(async () => { await apiJson(`/inventory/${button.dataset.restock}/restock`, "POST", { quantity, reference: "Frontend restock" }); cache.inventory = await apiFetch("/inventory"); toast("Stock updated."); }); }));
  document.querySelectorAll("[data-price]").forEach((button) => button.addEventListener("click", () => { const price = Number(prompt("New unit price (MK):", "100")); if (price >= 0) action(async () => { await apiJson(`/inventory/${button.dataset.price}/price`, "PATCH", { unit_price: price }); cache.inventory = await apiFetch("/inventory"); toast("Price updated."); }); }));
  document.querySelectorAll("[data-action='request-passport']").forEach((button) => button.addEventListener("click", () => action(async () => { await apiJson("/passports/request", "POST", {}); cache.passports = await apiFetch("/passports"); toast("Passport request submitted."); })));
  document.querySelectorAll("[data-action='staff-request-passport']").forEach((button) => button.addEventListener("click", () => action(async () => { await apiJson("/passports/request", "POST", { patient_public_id: selectedPatientId }); toast("Passport request recorded."); })));
  document.querySelectorAll("[data-action='download-report']").forEach((button) => button.addEventListener("click", downloadHealthReport));
  document.querySelectorAll("[data-action='download-passport']").forEach((button) => button.addEventListener("click", downloadPassport));
  document.querySelectorAll("[data-action='download-current-receipt']").forEach((button) => button.addEventListener("click", () => downloadReceiptPdf(cache.receipt)));

  const forms = {
    loginForm: handleLogin,
    apiConfigForm: handleApiConfig,
    registerPatientForm: handleRegisterPatient,
    openVisitForm: handleOpenVisit,
    nursingEntryForm: handleNursingEntry,
    nursingWorkflowForm: handleNursingWorkflow,
    extraTestForm: handleExtraTest,
    doctorReviewPrescriptionForm: handleDoctorReviewPrescription,
    transferVisitForm: handleTransferVisit,
    appointmentForm: handleAppointment,
    pharmacySearchForm: handlePharmacySearch,
    dispenseForm: handleDispense,
    emergencyForm: handleEmergency,
  };
  Object.entries(forms).forEach(([id, handler]) => document.getElementById(id)?.addEventListener("submit", handler));
  const visitNextStep = document.getElementById("visitNextStep");
  if (visitNextStep) {
    const syncVisitPath = () => {
      const direct = visitNextStep.value === "pharmacy";
      const nursePanel = document.getElementById("nursePathPanel");
      const pharmacyPanel = document.getElementById("pharmacyPathPanel");
      const submit = document.getElementById("openVisitSubmit");
      nursePanel.hidden = direct;
      pharmacyPanel.hidden = !direct;
      nursePanel.querySelectorAll("input, select, textarea").forEach((field) => { field.disabled = direct; });
      pharmacyPanel.querySelectorAll("input, select, textarea").forEach((field) => { field.disabled = !direct; });
      submit.textContent = direct ? "Open visit and send to pharmacy" : "Open visit and send to nurse";
      submit.disabled = direct && !cache.medicines.length;
    };
    visitNextStep.addEventListener("change", syncVisitPath);
    syncVisitPath();
  }
  document.getElementById("patientFilter")?.addEventListener("input", (event) => {
    const query = event.target.value.toLowerCase().trim();
    const rows = cache.patients.filter((p) => [p.full_name, p.public_id, p.national_id].some((value) => value.toLowerCase().includes(query)));
    document.getElementById("patientResults").innerHTML = patientRows(rows);
    document.querySelectorAll("[data-patient]").forEach((button) => button.addEventListener("click", () => navigate("patient-workspace", { patientId: button.dataset.patient })));
  });
}

function asciiPdf(value) { return String(value ?? "").normalize("NFKD").replace(/[^\x20-\x7E]/g, "-"); }
function wrapPdfText(value, max = 88) {
  const words = asciiPdf(value).trim().split(/\s+/); const lines = []; let line = "";
  for (const word of words) { if (!line) line = word; else if (`${line} ${word}`.length <= max) line += ` ${word}`; else { lines.push(line); line = word; } }
  if (line) lines.push(line); return lines;
}
function pdfEscape(value) { return asciiPdf(value).replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)"); }
function buildPdf(title, entries) {
  const W = 595, H = 842, M = 48, pages = [[]]; let y = 792;
  const add = (text, options = {}) => { for (const line of wrapPdfText(text, options.max || 88)) { if (y < 58) { pages.push([]); y = 792; } pages.at(-1).push({ t: line, x: M + (options.indent || 0), y, s: options.size || 10, b: options.bold || false }); y -= options.leading || 15; } y -= options.after || 2; };
  add(title, { size: 20, bold: true, leading: 24, after: 10 }); add(`Generated ${new Date().toLocaleString()}`, { size: 9, after: 10 });
  entries.forEach((entry) => { if (entry.heading) add(entry.heading, { size: 13, bold: true, leading: 18, after: 4 }); else if (entry.label) add(`${entry.label}: ${entry.value}`, { size: 10 }); else if (entry.bullet) add(`- ${entry.bullet}`, { indent: 12 }); else add(entry.text || ""); });
  pages.forEach((page, index) => page.push({ t: `Beckmark Health clinical document - Page ${index + 1} of ${pages.length}`, x: M, y: 28, s: 8, b: false }));
  const objects = [null, "<< /Type /Catalog /Pages 2 0 R >>", null, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"];
  objects[2] = `<< /Type /Pages /Kids [${pages.map((_, i) => `${5 + i * 2} 0 R`).join(" ")}] /Count ${pages.length} >>`;
  pages.forEach((page, i) => { const po = 5 + i * 2, co = po + 1, stream = page.map((line) => `BT /${line.b ? "F2" : "F1"} ${line.s} Tf 1 0 0 1 ${line.x} ${line.y} Tm (${pdfEscape(line.t)}) Tj ET`).join("\n"); objects[po] = `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${W} ${H}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ${co} 0 R >>`; objects[co] = `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`; });
  let pdf = "%PDF-1.4\n", offsets = [0]; for (let i = 1; i < objects.length; i++) { offsets[i] = pdf.length; pdf += `${i} 0 obj\n${objects[i]}\nendobj\n`; }
  const xref = pdf.length; pdf += `xref\n0 ${objects.length}\n0000000000 65535 f \n`; for (let i = 1; i < objects.length; i++) pdf += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`; pdf += `trailer\n<< /Size ${objects.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return new Blob([pdf], { type: "application/pdf" });
}
function downloadBlob(blob, name) { const url = URL.createObjectURL(blob), a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1500); }
async function ensurePatientForDocument() {
  if (cache.patient) return cache.patient;
  cache.patient = session.role === "patient" ? await apiFetch("/patients/me") : await apiFetch(`/patients/${selectedPatientId}`);
  return cache.patient;
}
async function downloadHealthReport() {
  try {
    const p = await ensurePatientForDocument();
    const visits = session.role === "patient" ? await apiFetch("/visits") : (cache.visits || []);
    const entries = [{ heading: "Patient identity" }, { label: "Name", value: p.full_name }, { label: "Patient ID", value: p.public_id }, { label: "National ID", value: p.national_id }, { label: "Date of birth", value: p.birthday }, { label: "Phone", value: p.phone }, { label: "Blood type", value: p.blood_type || "Not recorded" }, { heading: "Clinical summary" }, { label: "Allergies", value: listText(p.allergies) }, { label: "Chronic conditions", value: listText(p.chronic_conditions) }, { label: "Current medicines", value: listText(p.current_medications) }, { label: "Last diagnosis", value: p.last_diagnosis || "Not recorded" }, { heading: "Connected visits" }, ...visits.map((v) => ({ label: v.public_id, value: `${fmtDate(v.opened_at, true)} | ${titleCase(v.status)} | ${v.chief_complaint} | Doctor ${v.assigned_doctor.full_name}` })), { heading: "Prescriptions" }, ...p.prescriptions.map((rx) => ({ label: `${rx.public_id} / ${rx.visit_public_id || "Unlinked"}`, value: `${titleCase(rx.status)} | ${rx.items.map((i) => `${i.medicine_name}: prescribed ${i.quantity}, dispensed ${i.quantity_dispensed}, remaining ${i.quantity_remaining}, ${titleCase(i.status)}`).join("; ")}` }))];
    downloadBlob(buildPdf(`Beckmark Health Report - ${p.full_name}`, entries), `beckmark-health-report-${p.public_id}.pdf`);
    toast("Health report downloaded.");
  } catch (error) { toast(error.message, true); }
}
async function downloadPassport() {
  try {
    const p = await ensurePatientForDocument();
    const hp = cache.passports[0] || (await apiFetch("/passports"))[0];
    if (!hp || hp.status !== "issued") throw new Error("A doctor must issue the passport first.");
    downloadBlob(buildPdf(`Beckmark Health Passport - ${p.full_name}`, [{ label: "Patient ID", value: p.public_id }, { label: "National ID", value: p.national_id }, { label: "Blood type", value: p.blood_type || "Unknown" }, { label: "Allergies", value: listText(p.allergies) }, { label: "Current medicines", value: listText(p.current_medications) }, { label: "Chronic conditions", value: listText(p.chronic_conditions) }, { label: "Last diagnosis", value: p.last_diagnosis || "Not recorded" }, { label: "Emergency contact", value: p.emergency_contact || "Not recorded" }, { label: "Verification code", value: hp.verification_code }, { label: "Issued by", value: hp.issued_by_name }, { label: "Expires", value: fmtDate(hp.expires_at, true) }]), `beckmark-health-passport-${p.public_id}.pdf`);
    toast("Health passport downloaded.");
  } catch (error) { toast(error.message, true); }
}
function downloadReceiptPdf(r) {
  if (!r) return;
  const entries = [{ label: "Receipt", value: r.public_id }, { label: "Patient ID", value: r.patient_public_id }, { label: "Visit", value: r.visit_public_id || "Unlinked" }, { label: "Prescription", value: r.prescription_public_id }, { label: "Pharmacist", value: r.pharmacist.full_name }, { label: "Paid", value: fmtDate(r.paid_at, true) }, { label: "Payment method", value: r.payment_method }, { heading: "Items" }, ...r.items.map((i) => ({ label: i.medicine_name, value: `Quantity ${i.quantity} x ${money(i.unit_price)} = ${money(i.line_total)}` })), { label: "Medicine subtotal", value: money(r.medicine_subtotal) }, { label: "Dispensing fee", value: money(r.dispensing_fee) }, { label: "Total paid", value: money(r.total) }];
  downloadBlob(buildPdf(`Beckmark Health Pharmacy Receipt ${r.public_id}`, entries), `beckmark-receipt-${r.public_id}.pdf`);
  toast("Receipt downloaded.");
}

window.addEventListener("beforeinstallprompt", (event) => { event.preventDefault(); installPrompt = event; document.getElementById("installButton")?.classList.remove("hidden"); });
document.getElementById("installButton")?.addEventListener("click", async () => { if (!installPrompt) return; await installPrompt.prompt(); installPrompt = null; document.getElementById("installButton")?.classList.add("hidden"); });
if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register("service-worker.js").catch(() => {}));
/* BECKMARK_PRODUCTION_UI_V1 */

function productionIcon(name) {
  const icons = {
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9 21v-7h6v7"/>',
    visit: '<path d="M7 3h10"/><path d="M9 2v3M15 2v3"/><rect x="4" y="5" width="16" height="16" rx="3"/><path d="M8 10h8M8 14h5"/>',
    patient: '<circle cx="12" cy="8" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/>',
    add: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
    passport: '<rect x="4" y="3" width="16" height="18" rx="3"/><circle cx="12" cy="10" r="3"/><path d="M8 16h8"/>',
    appointment: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18"/><path d="m9 15 2 2 4-4"/>',
    emergency: '<path d="M12 3 2.8 19h18.4L12 3Z"/><path d="M12 9v4M12 16h.01"/>',
    audit: '<path d="M6 3h9l3 3v15H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    account: '<circle cx="12" cy="8" r="4"/><path d="M5 21a7 7 0 0 1 14 0"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    inventory: '<path d="m3 7 9-4 9 4-9 4-9-4Z"/><path d="m3 12 9 4 9-4M3 17l9 4 9-4"/>',
    receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3Z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    refresh: '<path d="M20 6v5h-5"/><path d="M4 18v-5h5"/><path d="M6.1 9A7 7 0 0 1 18 6l2 5M4 13l2 5a7 7 0 0 0 11.9-3"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    logout: '<path d="M10 4H5v16h5M14 8l4 4-4 4M18 12H9"/>',
    shield: '<path d="M12 3 5 6v5c0 4.6 2.8 8.2 7 10 4.2-1.8 7-5.4 7-10V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
    eye: '<path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.5"/>',
    doctor: '<path d="M9 4a3 3 0 0 0 6 0"/><path d="M7 3v5a5 5 0 0 0 10 0V3"/><path d="M12 13v3a4 4 0 0 0 4 4"/><circle cx="18" cy="20" r="2"/>',
    nurse: '<circle cx="12" cy="8" r="4"/><path d="M5 21a7 7 0 0 1 14 0M9 3h6M12 1v4"/>',
    pharmacist: '<path d="M8 3h8v5l3 4v9H5v-9l3-4V3Z"/><path d="M9 15h6M12 12v6"/>',
    staff: '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.5"/><path d="M3 20a6 6 0 0 1 12 0M14 20a5 5 0 0 1 7 0"/>'
  };

  const routeMap = {
    "patient-dashboard": "home",
    "nurse-dashboard": "home",
    "doctor-dashboard": "home",
    "pharmacy-dashboard": "home",
    "patient-visits": "visit",
    "visit-list": "visit",
    "visit-detail": "visit",
    "health-passport": "passport",
    "passport-requests": "passport",
    "book-appointment": "appointment",
    "appointment-status": "appointment",
    appointments: "appointment",
    "patient-profile": "patient",
    patients: "patient",
    "patient-workspace": "patient",
    "open-visit": "add",
    "register-patient": "add",
    "emergency-search": "emergency",
    "emergency-summary": "emergency",
    audit: "audit",
    "pharmacy-search": "search",
    inventory: "inventory",
    receipts: "receipt",
    "receipt-detail": "receipt",
    account: "account",
    patient: "patient",
    nurse: "nurse",
    doctor: "doctor",
    pharmacist: "pharmacist",
    "staff-management": "staff",
    refresh: "refresh",
    menu: "menu",
    close: "close",
    logout: "logout",
    shield: "shield",
    eye: "eye"
  };

  const key = routeMap[name] || name;
  const paths = icons[key] || icons.home;
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
}

function productionNavButton(item) {
  const [target, , label] = item;
  return `<button class="nav-button ${route === target ? "active" : ""}" data-go="${target}" type="button"><span class="nav-icon">${productionIcon(target)}</span><span>${escapeHtml(label)}</span></button>`;
}

function productionMobileNavItems() {
  const targetsByRole = {
    patient: ["patient-dashboard", "patient-visits", "health-passport", "book-appointment"],
    nurse: ["nurse-dashboard", "visit-list", "patients", "register-patient"],
    doctor: ["doctor-dashboard", "visit-list", "patients", "appointments"],
    pharmacist: ["pharmacy-dashboard", "pharmacy-search", "inventory", "receipts"]
  };

  const targets = targetsByRole[session?.role] || [];
  return targets
    .map((target) => navItems().find(([routeName]) => routeName === target))
    .filter(Boolean);
}

function renderMobileBottomNav() {
  return `<nav class="mobile-bottom-nav" aria-label="Primary mobile navigation">${productionMobileNavItems().map(([target, , label]) => `<button class="mobile-nav-button ${route === target ? "active" : ""}" data-go="${target}" type="button"><strong>${productionIcon(target)}</strong><span>${escapeHtml(label.replace("Pharmacy ", "").replace("My ", ""))}</span></button>`).join("")}</nav>`;
}

renderPublic = function renderProductionLogin() {
  return `<main class="production-auth">
    <section class="auth-story" aria-label="Beckmark Health">
      <div class="production-brand">
        <div class="brand-mark">+</div>
        <div><strong>Beckmark Health</strong><span>Connected care platform</span></div>
      </div>
      <div class="auth-story-copy">
        <span class="auth-kicker">Continuity at every step</span>
        <h1>One visit.<br />One trusted record.</h1>
        <p>From the first consultation to nursing results, prescriptions, payment and dispensing, every authorized team member works from the same patient visit.</p>
      </div>
      <div class="care-path" aria-label="Clinical workflow">
        <div class="care-step"><span>01</span><strong>Consultation</strong></div>
        <div class="care-step"><span>02</span><strong>Nursing care</strong></div>
        <div class="care-step"><span>03</span><strong>Clinical review</strong></div>
        <div class="care-step"><span>04</span><strong>Pharmacy</strong></div>
      </div>
    </section>
    <section class="auth-form-side">
      <div class="login-surface">
        <div class="production-brand login-mobile-brand">
          <div class="brand-mark">+</div>
          <div><strong>Beckmark Health</strong><span>Connected care platform</span></div>
        </div>
        <div class="login-heading">
          <span class="eyebrow">Welcome back</span>
          <h2>Sign in to your workspace</h2>
          <p>Select your assigned role and enter your account details.</p>
        </div>
        <form id="loginForm" class="production-login-form">
          <div>
            <div class="role-choice-title"><span>Your role</span><small>Required</small></div>
            <div class="role-choice-grid" role="radiogroup" aria-label="Choose your role">
              ${["patient", "nurse", "doctor", "pharmacist"].map((roleName) => `<div class="role-choice"><input id="login-role-${roleName}" type="radio" name="role" value="${roleName}" required /><label for="login-role-${roleName}">${productionIcon(roleName)}<span>${escapeHtml(titleCase(roleName))}</span></label></div>`).join("")}
            </div>
          </div>
          <div class="form-group">
            <label for="login-username">Username</label>
            <input id="login-username" class="input" name="username" autocomplete="username" inputmode="text" required />
          </div>
          <div class="form-group">
            <label for="login-password">Password</label>
            <div class="password-field">
              <input id="login-password" class="input" type="password" name="password" autocomplete="current-password" required />
              <button class="password-toggle" data-action="toggle-password" type="button" aria-label="Show password" title="Show password">${productionIcon("eye")}</button>
            </div>
          </div>
          <p id="loginStatus" class="login-status" role="alert" aria-live="polite"></p><button id="productionLoginButton" class="button button-primary button-block" type="submit">${productionIcon("shield")} Sign in securely</button>
        </form>
        <div class="login-support">Having trouble signing in? Contact the person responsible for accounts at your facility.</div>
      </div>
    </section>
  </main>`;
};

renderLogin = function renderLegacyLoginRoute() {
  return renderPublic();
};

renderShell = function renderProductionShell() {
  const [title, subtitle] = routeMeta();
  const facility = currentFacility()?.name || "Facility";
  const items = navItems();

  return `<div class="app-frame production-shell">
    <aside class="sidebar" aria-label="Main navigation">
      <div class="production-brand">
        <div class="brand-mark">+</div>
        <div class="brand-copy"><strong>Beckmark Health</strong><span>Connected care platform</span></div>
      </div>
      <div class="sidebar-user">
        <div class="sidebar-avatar">${initials(session.full_name)}</div>
        <div class="sidebar-user-copy">
          <small>${escapeHtml(titleCase(session.role))}</small>
          <strong>${escapeHtml(session.full_name)}</strong>
          <span>${escapeHtml(facility)}</span>
        </div>
      </div>
      <div class="nav-section-title">Workspace</div>
      <nav class="nav-list">${items.map(productionNavButton).join("")}</nav>
      <div class="sidebar-footer">
        <button class="sidebar-account-button" data-go="account" type="button">${productionIcon("account")}<span>My account</span></button>
        <button class="sidebar-signout-button" data-action="logout" type="button">${productionIcon("logout")}<span>Sign out</span></button>
      </div>
    </aside>
    <main class="main-shell">
      <header class="top-header">
        <button class="icon-button mobile-menu" data-action="mobile-menu" type="button" aria-label="Open menu">${productionIcon("menu")}</button>
        <div class="header-left">
          <span class="header-kicker">${escapeHtml(facility)}</span>
          <h1>${escapeHtml(title)}</h1>
          <p>${escapeHtml(subtitle)}</p>
        </div>
        <div class="header-actions">
          <button class="icon-button" data-action="refresh" type="button" aria-label="Refresh page" title="Refresh">${productionIcon("refresh")}</button>
          <button class="header-profile-chip" data-go="account" type="button" aria-label="Open account">
            <span class="mini-avatar">${initials(session.full_name)}</span>
            <span>${escapeHtml(session.full_name)}</span>
          </button>
        </div>
      </header>
      <div class="content-area">${loading ? renderLoading() : renderRoute()}</div>
    </main>
    ${renderMobileBottomNav()}
    ${mobileDrawerOpen ? renderDrawer() : ""}
  </div>`;
};

renderDrawer = function renderProductionDrawer() {
  const facility = currentFacility()?.name || "Facility";
  return `<div class="mobile-drawer-backdrop" data-action="close-mobile-menu">
    <aside class="mobile-drawer production-drawer" onclick="event.stopPropagation()" aria-label="Mobile navigation">
      <div class="mobile-drawer-header">
        <div class="production-brand">
          <div class="brand-mark">+</div>
          <div class="brand-copy"><strong>Beckmark Health</strong><span>Connected care</span></div>
        </div>
        <button class="mobile-drawer-close" data-action="close-mobile-menu" type="button" aria-label="Close menu">${productionIcon("close")}</button>
      </div>
      <div class="sidebar-user drawer-user">
        <div class="sidebar-avatar">${initials(session.full_name)}</div>
        <div class="sidebar-user-copy">
          <small>${escapeHtml(titleCase(session.role))}</small>
          <strong>${escapeHtml(session.full_name)}</strong>
          <span>${escapeHtml(facility)}</span>
        </div>
      </div>
      <nav class="nav-list">${navItems().map(productionNavButton).join("")}</nav>
      <div class="drawer-footer">
        <button class="sidebar-signout-button" data-action="logout" type="button">${productionIcon("logout")}<span>Sign out</span></button>
      </div>
    </aside>
  </div>`;
};

renderLoading = function renderProductionLoading() {
  return `<div class="card loading-shell"><div><div class="spinner"></div><strong>Preparing your workspace</strong><p>Loading the latest information.</p></div></div>`;
};

renderAccount = function renderProductionAccount() {
  const facility = currentFacility()?.name || "Not assigned";
  return `<div class="production-account-grid">
    <article class="card account-identity">
      <div class="account-identity-top">
        <div class="profile-avatar">${initials(session.full_name)}</div>
        <div><h2>${escapeHtml(session.full_name)}</h2><p>${escapeHtml(titleCase(session.role))} workspace</p></div>
      </div>
      <div class="account-detail-grid">
        <div class="account-detail"><span>Username</span><strong>${escapeHtml(session.username)}</strong></div>
        <div class="account-detail"><span>Staff / patient ID</span><strong>${escapeHtml(session.public_id)}</strong></div>
        <div class="account-detail"><span>Role</span><strong>${escapeHtml(titleCase(session.role))}</strong></div>
        <div class="account-detail"><span>Facility</span><strong>${escapeHtml(facility)}</strong></div>
      </div>
    </article>
    <article class="card session-card">
      <div class="session-visual">${productionIcon("shield")}<h3>Active session</h3><p>You are signed in to the ${escapeHtml(titleCase(session.role))} workspace at ${escapeHtml(facility)}.</p></div>
      <div class="session-actions"><button class="button button-outline button-block" data-action="logout" type="button">${productionIcon("logout")} Sign out</button></div>
    </article>
  </div>`;
};

function setProductionLoginStatus(message = "", isError = false) {
  const status = document.getElementById("loginStatus");
  if (!status) return;
  status.textContent = message;
  status.className = `login-status${message ? " visible" : ""}${isError ? " error" : ""}`;
}

handleLogin = async function handleProductionLogin(event) {
  event.preventDefault();

  const form = event.currentTarget;
  const fd = new FormData(form);
  const roleName = String(fd.get("role") || "").trim();
  const username = String(fd.get("username") || "").trim();
  const password = String(fd.get("password") || "");
  const submit = form.querySelector("button[type='submit']");

  if (!roleName) {
    setProductionLoginStatus("Choose your assigned role.", true);
    return;
  }

  if (!username || !password) {
    setProductionLoginStatus("Enter your username and password.", true);
    return;
  }

  token = "";
  session = null;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(SESSION_KEY);

  if (submit) {
    submit.disabled = true;
    submit.setAttribute("aria-busy", "true");
    submit.innerHTML = `${productionIcon("shield")} Signing in...`;
  }

  setProductionLoginStatus("Verifying your account...");

  try {
    const response = await apiJson("/auth/login", "POST", {
      username,
      password,
    });

    if (response.user.role !== roleName) {
      throw new Error(
        `This account is assigned to the ${titleCase(response.user.role)} workspace.`
      );
    }

    storeSession(response.user, response.access_token);
    await loadFacilities();
    route = session.must_change_password ? "change-password" : homeRoute(session.role);
    await loadRouteData();
    render();
    toast(`Welcome, ${session.full_name}.`);
  } catch (error) {
    token = "";
    session = null;
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(SESSION_KEY);

    setProductionLoginStatus(
      error?.message || "Sign-in failed. Check your details and try again.",
      true,
    );

    if (submit) {
      submit.disabled = false;
      submit.removeAttribute("aria-busy");
      submit.innerHTML = `${productionIcon("shield")} Sign in securely`;
    }
  }
};

const productionBindEventsBase = bindEvents;
bindEvents = function bindProductionEvents() {
  productionBindEventsBase();

  // Remove the legacy login listener and attach only the production handler.
  const currentLoginForm = document.getElementById("loginForm");
  if (currentLoginForm) {
    const cleanLoginForm = currentLoginForm.cloneNode(true);
    currentLoginForm.replaceWith(cleanLoginForm);
    cleanLoginForm.addEventListener("submit", handleLogin);
  }

  document.querySelectorAll("[data-action='toggle-password']").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById("login-password");
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.setAttribute("aria-label", show ? "Hide password" : "Show password");
      button.title = show ? "Hide password" : "Show password";
    });
  });
};


/* BECKMARK_FACILITY_STAFF_MANAGEMENT_V1 */

const facilityStaffBaseNavItems = navItems;
navItems = function facilityStaffNavItems() {
  if (session?.must_change_password) {
    return [["change-password", "PW", "Change password"]];
  }

  const items = facilityStaffBaseNavItems();
  if (
    session?.role === "doctor"
    && session?.is_facility_admin
    && !items.some(([target]) => target === "staff-management")
  ) {
    const accountIndex = items.findIndex(
      ([target]) => target === "account"
    );
    const next = [...items];
    const staffItem = [
      "staff-management",
      "SM",
      "Facility & staff",
    ];
    if (accountIndex >= 0) {
      next.splice(accountIndex, 0, staffItem);
    } else {
      next.push(staffItem);
    }
    return next;
  }
  return items;
};

const facilityStaffBaseNavigate = navigate;
navigate = async function facilityStaffNavigate(next, opts = {}) {
  if (session?.must_change_password && next !== "change-password") {
    route = "change-password";
    mobileDrawerOpen = false;
    render();
    return;
  }
  return facilityStaffBaseNavigate(next, opts);
};

const facilityStaffBaseRenderRoute = renderRoute;
renderRoute = function renderFacilityStaffRoute() {
  if (route === "staff-management") {
    return renderFacilityStaffManagement();
  }
  if (route === "change-password") {
    return renderRequiredPasswordChange();
  }
  return facilityStaffBaseRenderRoute();
};

function staffRoleLabel(roleName) {
  return {
    doctor: "Doctor",
    nurse: "Nurse",
    pharmacist: "Pharmacist",
  }[roleName] || titleCase(roleName);
}

function renderFacilityStaffManagement() {
  if (!session?.is_facility_admin) {
    return `<article class="card"><div class="card-body empty-state"><h2>Access restricted</h2><p>Facility administrator permission is required.</p></div></article>`;
  }

  const facility = cache.managedFacility || {};
  const staff = Array.isArray(cache.staff) ? cache.staff : [];
  const active = staff.filter((item) => item.is_active);
  const doctors = staff.filter((item) => item.role === "doctor");
  const nurses = staff.filter((item) => item.role === "nurse");
  const pharmacists = staff.filter(
    (item) => item.role === "pharmacist"
  );

  return `<section class="facility-staff-page">
    <div class="staff-stat-grid">
      <article class="card staff-stat"><span>Active staff</span><strong>${active.length}</strong><small>Across this facility</small></article>
      <article class="card staff-stat"><span>Doctors</span><strong>${doctors.length}</strong><small>${doctors.filter((item) => item.is_facility_admin).length} administrator</small></article>
      <article class="card staff-stat"><span>Nurses</span><strong>${nurses.length}</strong><small>Clinical support team</small></article>
      <article class="card staff-stat"><span>Pharmacists</span><strong>${pharmacists.length}</strong><small>Medication team</small></article>
    </div>

    <div class="facility-management-grid">
      <article class="card">
        <div class="card-header"><div><h2>Facility profile</h2><p>Information shown across staff workspaces.</p></div></div>
        <form id="facilityManagementForm" class="card-body">
          <div class="form-grid">
            <div class="form-group full"><label>Facility name</label><input class="input" name="name" value="${escapeHtml(facility.name || "")}" required /></div>
            <div class="form-group"><label>Facility code</label><input class="input" value="${escapeHtml(facility.code || "")}" disabled /></div>
            <div class="form-group"><label>District</label><input class="input" name="district" value="${escapeHtml(facility.district || "")}" /></div>
          </div>
          <div class="form-actions"><button class="button button-secondary" type="submit">Save facility profile</button></div>
        </form>
      </article>

      <article class="card">
        <div class="card-header"><div><h2>Add staff member</h2><p>Create an account for this facility only.</p></div></div>
        <form id="staffCreateForm" class="card-body">
          <div class="form-grid">
            <div class="form-group full"><label>Full name</label><input class="input" name="full_name" required /></div>
            <div class="form-group"><label>Username</label><input class="input" name="username" autocomplete="off" required /></div>
            <div class="form-group"><label>Role</label><select id="newStaffRole" class="select" name="role" required><option value="doctor">Doctor</option><option value="nurse">Nurse</option><option value="pharmacist">Pharmacist</option></select></div>
            <div class="form-group"><label>Phone</label><input class="input" name="phone" type="tel" /></div>
            <div class="form-group"><label>Email (optional)</label><input class="input" name="email" type="email" /></div>
            <div class="form-group full"><label>Professional registration / licence number</label><input class="input" name="professional_registration_number" /></div>
            <div class="form-group full"><label>Temporary password</label><input class="input" name="temporary_password" type="password" minlength="8" autocomplete="new-password" required /></div>
            <label id="facilityAdminChoice" class="staff-check"><input type="checkbox" name="is_facility_admin" /><span><strong>Facility administrator</strong><small>Only grant this to a doctor who owns or manages this facility.</small></span></label>
          </div>
          <div class="form-actions"><button class="button button-primary" type="submit">Create staff account</button></div>
        </form>
      </article>
    </div>

    <article class="card section">
      <div class="card-header"><div><h2>Staff directory</h2><p>Disable accounts instead of deleting their clinical history.</p></div></div>
      <div class="staff-directory">
        ${staff.length ? staff.map(renderManagedStaffCard).join("") : `<div class="empty-state"><h3>No staff accounts</h3><p>Create the first account above.</p></div>`}
      </div>
    </article>
  </section>`;
}

function renderManagedStaffCard(member) {
  const isSelf = member.public_id === session.public_id;
  const statusText = member.is_active ? "Active" : "Disabled";

  return `<div class="managed-staff-card ${member.is_active ? "" : "disabled"}">
    <div class="managed-staff-avatar">${initials(member.full_name)}</div>
    <div class="managed-staff-main">
      <div class="managed-staff-title">
        <strong>${escapeHtml(member.full_name)}</strong>
        ${member.is_facility_admin ? `<span class="badge badge-blue">Facility admin</span>` : ""}
        <span class="badge ${member.is_active ? "badge-green" : "badge-gray"}">${statusText}</span>
      </div>
      <div class="managed-staff-meta">${escapeHtml(staffRoleLabel(member.role))} · ${escapeHtml(member.public_id)} · @${escapeHtml(member.username)}</div>
      <div class="managed-staff-contact">${escapeHtml(member.phone || "No phone")} ${member.email ? `· ${escapeHtml(member.email)}` : ""}</div>
      <div class="managed-staff-last">Last sign-in: ${member.last_login_at ? fmtDate(member.last_login_at, true) : "Not yet"}</div>
    </div>
    <div class="managed-staff-actions">
      <button class="button button-ghost" type="button" data-staff-reset="${member.public_id}">Reset password</button>
      ${member.role === "doctor" && !isSelf ? `<button class="button button-ghost" type="button" data-staff-admin="${member.public_id}" data-next-admin="${member.is_facility_admin ? "false" : "true"}">${member.is_facility_admin ? "Remove admin" : "Make admin"}</button>` : ""}
      ${!isSelf ? `<button class="button ${member.is_active ? "button-danger" : "button-secondary"}" type="button" data-staff-status="${member.public_id}" data-next-active="${member.is_active ? "false" : "true"}">${member.is_active ? "Disable" : "Activate"}</button>` : ""}
    </div>
  </div>`;
}

function renderRequiredPasswordChange() {
  return `<article class="card password-change-card">
    <div class="password-change-visual">${typeof productionIcon === "function" ? productionIcon("shield") : ""}<h2>Create your private password</h2><p>Your temporary password must be replaced before you can access patient or facility information.</p></div>
    <form id="requiredPasswordChangeForm" class="card-body">
      <div class="form-group"><label>Current temporary password</label><input class="input" type="password" name="current_password" autocomplete="current-password" required /></div>
      <div class="form-group"><label>New password</label><input class="input" type="password" name="new_password" minlength="8" autocomplete="new-password" required /></div>
      <div class="form-group"><label>Confirm new password</label><input class="input" type="password" name="confirm_password" minlength="8" autocomplete="new-password" required /></div>
      <button class="button button-primary button-block" type="submit">Save password and continue</button>
    </form>
  </article>`;
}

async function handleFacilityManagement(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  await action(async () => {
    cache.managedFacility = await apiJson(
      "/facilities/mine",
      "PATCH",
      {
        name: String(fd.get("name") || "").trim(),
        district: String(fd.get("district") || "").trim() || null,
      },
    );
    cache.facilities = await apiFetch("/facilities");
    toast("Facility profile updated.");
  });
}

async function handleStaffCreate(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const fd = new FormData(form);
  await action(async () => {
    await apiJson("/staff", "POST", {
      full_name: String(fd.get("full_name") || "").trim(),
      username: String(fd.get("username") || "").trim(),
      role: String(fd.get("role") || ""),
      temporary_password: String(fd.get("temporary_password") || ""),
      phone: String(fd.get("phone") || "").trim() || null,
      email: String(fd.get("email") || "").trim() || null,
      professional_registration_number: String(
        fd.get("professional_registration_number") || ""
      ).trim() || null,
      is_facility_admin:
        String(fd.get("role") || "") === "doctor"
        && fd.get("is_facility_admin") === "on",
    });
    cache.staff = await apiFetch("/staff");
    form.reset();
    document
      .getElementById("newStaffRole")
      ?.dispatchEvent(new Event("change"));
    toast("Staff account created. Share the temporary password privately.");
  });
}

async function handleRequiredPasswordChange(event) {
  event.preventDefault();
  const fd = new FormData(event.currentTarget);
  const newPassword = String(fd.get("new_password") || "");
  const confirmation = String(fd.get("confirm_password") || "");

  if (newPassword !== confirmation) {
    toast("The new passwords do not match.", true);
    return;
  }

  await action(async () => {
    session = await apiJson(
      "/auth/change-password",
      "POST",
      {
        current_password: String(fd.get("current_password") || ""),
        new_password: newPassword,
      },
    );
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    route = homeRoute(session.role);
    await loadRouteData();
    toast("Password changed successfully.");
  });
}

const facilityStaffBaseBindEvents = bindEvents;
bindEvents = function bindFacilityStaffEvents() {
  facilityStaffBaseBindEvents();

  document
    .getElementById("facilityManagementForm")
    ?.addEventListener("submit", handleFacilityManagement);

  document
    .getElementById("staffCreateForm")
    ?.addEventListener("submit", handleStaffCreate);

  document
    .getElementById("requiredPasswordChangeForm")
    ?.addEventListener("submit", handleRequiredPasswordChange);

  const staffRole = document.getElementById("newStaffRole");
  const adminChoice = document.getElementById("facilityAdminChoice");

  if (staffRole && adminChoice) {
    const syncAdminChoice = () => {
      const doctorSelected = staffRole.value === "doctor";
      const checkbox = adminChoice.querySelector("input");

      adminChoice.hidden = !doctorSelected;
      adminChoice.setAttribute(
        "aria-hidden",
        doctorSelected ? "false" : "true",
      );

      if (checkbox) {
        checkbox.disabled = !doctorSelected;

        if (!doctorSelected) {
          checkbox.checked = false;
        }
      }
    };
    staffRole.addEventListener("change", syncAdminChoice);
    syncAdminChoice();
  }

  document.querySelectorAll("[data-staff-status]").forEach((button) => {
    button.addEventListener("click", async () => {
      const nextActive = button.dataset.nextActive === "true";
      const message = nextActive
        ? "Activate this staff account?"
        : "Disable this staff account? The user will no longer be able to sign in.";

      if (!window.confirm(message)) return;

      await action(async () => {
        await apiJson(
          `/staff/${encodeURIComponent(button.dataset.staffStatus)}/status`,
          "PATCH",
          { is_active: nextActive },
        );
        cache.staff = await apiFetch("/staff");
        toast(nextActive ? "Staff account activated." : "Staff account disabled.");
      });
    });
  });

  document.querySelectorAll("[data-staff-reset]").forEach((button) => {
    button.addEventListener("click", async () => {
      const temporaryPassword = window.prompt(
        "Enter a temporary password with at least 8 characters:"
      );
      if (!temporaryPassword) return;

      await action(async () => {
        await apiJson(
          `/staff/${encodeURIComponent(button.dataset.staffReset)}/reset-password`,
          "POST",
          { temporary_password: temporaryPassword },
        );
        cache.staff = await apiFetch("/staff");
        toast("Temporary password created. Share it privately.");
      });
    });
  });

  document.querySelectorAll("[data-staff-admin]").forEach((button) => {
    button.addEventListener("click", async () => {
      const makeAdmin = button.dataset.nextAdmin === "true";
      const message = makeAdmin
        ? "Give this doctor facility administrator permission?"
        : "Remove facility administrator permission from this doctor?";

      if (!window.confirm(message)) return;

      await action(async () => {
        await apiJson(
          `/staff/${encodeURIComponent(button.dataset.staffAdmin)}`,
          "PATCH",
          { is_facility_admin: makeAdmin },
        );
        cache.staff = await apiFetch("/staff");
        toast(makeAdmin ? "Facility administrator permission granted." : "Facility administrator permission removed.");
      });
    });
  });
};



/* BECKMARK_STAFF_ERROR_UX_V1 */

function beckmarkFirstApiMessage(payload) {
  if (!payload) return "";

  if (typeof payload === "string") {
    const trimmed = payload.trim();

    if (!trimmed) return "";

    if (
      (trimmed.startsWith("{") && trimmed.endsWith("}"))
      || (trimmed.startsWith("[") && trimmed.endsWith("]"))
    ) {
      try {
        return beckmarkFirstApiMessage(JSON.parse(trimmed));
      } catch (_) {
        return trimmed;
      }
    }

    return trimmed;
  }

  if (Array.isArray(payload)) {
    for (const item of payload) {
      const message = beckmarkFirstApiMessage(item);
      if (message) return message;
    }
    return "";
  }

  if (typeof payload === "object") {
    return (
      beckmarkFirstApiMessage(payload.detail)
      || beckmarkFirstApiMessage(payload.message)
      || beckmarkFirstApiMessage(payload.msg)
      || beckmarkFirstApiMessage(payload.error)
      || ""
    );
  }

  return String(payload);
}

function beckmarkFriendlyApiMessage(error) {
  const raw = beckmarkFirstApiMessage(
    error?.message || error || "The request could not be completed."
  );

  const knownMessages = [
    {
      pattern:
        /facility administrator permission can only be given to a doctor/i,
      message:
        "Facility administrator access can only be assigned to a Doctor. Choose Doctor or turn off Facility administrator.",
    },
    {
      pattern: /username is already in use/i,
      message:
        "That username is already in use. Enter a different username.",
    },
    {
      pattern: /temporary_password.*at least 8|at least 8 characters/i,
      message:
        "The temporary password must contain at least 8 characters.",
    },
    {
      pattern: /staff member not found/i,
      message:
        "That staff account could not be found in this facility.",
    },
    {
      pattern: /facility administrator permission is required/i,
      message:
        "You do not have permission to manage this facility.",
    },
    {
      pattern: /incorrect username or password/i,
      message:
        "The username or password is incorrect.",
    },
  ];

  const matched = knownMessages.find(({ pattern }) =>
    pattern.test(raw)
  );

  if (matched) return matched.message;

  if (
    !raw
    || raw === "[object Object]"
    || raw.length > 240
  ) {
    return "The request could not be completed. Check the information and try again.";
  }

  return raw;
}

const beckmarkApiJsonBeforeFriendlyErrors = apiJson;

apiJson = async function beckmarkApiJsonWithFriendlyErrors(...args) {
  try {
    return await beckmarkApiJsonBeforeFriendlyErrors(...args);
  } catch (error) {
    throw new Error(beckmarkFriendlyApiMessage(error));
  }
};


bootstrap();
