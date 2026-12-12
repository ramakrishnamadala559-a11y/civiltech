/* CivicPulse AI Frontend Controller (Zero-innerHTML XSS-safe DOM rendering) */
"use strict";

const API_BASE = "/api/v1";

const I18N = {
  en: {
    appTitle: "CivicPulse AI",
    appSubtitle: "Andhra Pradesh Citizen Grievance Redressal Portal",
    navCitizen: "Citizen Portal",
    navMap: "GIS Smart Map",
    navTrack: "Track Grievance",
    navOps: "Officer & Dept Queue",
    navAnalytics: "District & State Analytics",
    navAdmin: "Admin, GIS & Audit",
    navAuth: "Sign In / Security",
    btnSignOut: "Sign Out",
    aiAssistTitle: "AI Citizen Assistant",
    mapHeading: "Andhra Pradesh GIS Smart Map",
    submitHeading: "Submit a Citizen Grievance",
    submitSubtitle: "Geotagged grievances are automatically routed via GIS to your Andhra Pradesh district/ULB and department.",
    lblTitle: "Subject / Title *",
    lblDesc: "Detailed Description *",
    btnAiTriage: "AI Auto-Triage & Duplicate Check",
    lblCategory: "Grievance Category *",
    lblPriority: "Urgency Priority",
    btnUseGps: "Use Device GPS",
    btnCheckGis: "Check GIS Jurisdiction",
    lblAttachImages: "Attach Issue Photos / Evidence (Optional, JPG/PNG/WebP/PDF, max 5)",
    btnSubmitGrievance: "Submit Grievance",
    myGrievancesHeading: "My Submitted Grievances & Notifications",
    btnDownloadPdf: "Download PDF Receipt",
    reopenHeading: "Reopen Grievance",
    lblReopenReason: "Reason to Reopen (min 10 chars)",
    btnReopen: "Reopen Complaint",
    trackOtpHeading: "Track via Verified OTP",
    btnRequestOtp: "Request Tracking OTP",
    btnSendOtp: "Send OTP",
    btnSendPhoneOtp: "Send Phone OTP",
    btnResendOtp: "Resend OTP",
    btnVerifyOtp: "Verify OTP & View Status",
    btnVerifyOtpOnly: "Verify OTP",
    authOtpHeading: "OTP Send & Verify (Mobile / Email)",
    trackClaimHeading: "Track via Secure Claim Token",
    opsHeading: "Officer & Department Queue",
    analyticsHeading: "Performance Monitoring & SLA Analytics",
    adminHeading: "Immutable Audit Trail & Chain Verification",
    authHeading: "Sign In",
    registerHeading: "Citizen Registration",
  },
  te: {
    appTitle: "సివిక్‌పల్స్ AI",
    appSubtitle: "ఆంధ్రప్రదేశ్ ప్రజా ఫిర్యాదుల పరిష్కార వేదిక",
    navCitizen: "పౌర పోర్టల్",
    navMap: "GIS స్మార్ట్ మ్యాప్",
    navTrack: "ఫిర్యాదు స్థితి",
    navOps: "అధికారి & శాఖ క్యూ",
    navAnalytics: "జిల్లా & రాష్ట్ర విశ్లేషణ",
    navAdmin: "అడ్మిన్, GIS & ఆడిట్",
    navAuth: "లాగిన్ / భద్రత",
    btnSignOut: "లాగ్ అవుట్",
    aiAssistTitle: "AI పౌర సహాయకుడు",
    mapHeading: "ఆంధ్రప్రదేశ్ GIS స్మార్ట్ మ్యాప్",
    submitHeading: "ప్రజా ఫిర్యాదు నమోదు చేయండి",
    submitSubtitle: "జియోట్యాగ్ చేసిన ఫిర్యాదులు GIS ద్వారా ఆటోమేటిక్‌గా మీ జిల్లా మరియు సంబంధిత శాఖకు పంపబడతాయి.",
    lblTitle: "ఫిర్యాదు శీర్షిక *",
    lblDesc: "వివరణాత్మక వివరాలు *",
    btnAiTriage: "AI వర్గీకరణ & నకిలీ తనిఖీ",
    lblCategory: "ఫిర్యాదు విభాగం *",
    lblPriority: "ప్రాధాన్యత స్థాయి",
    btnUseGps: "పరికర GPS ఉపయోగించండి",
    btnCheckGis: "GIS పరిధిని తనిఖీ చేయండి",
    lblAttachImages: "ఫిర్యాదు ఫోటోలు / సాక్ష్యాలు జతచేయండి (ఐచ్ఛికం, గరిష్టంగా 5)",
    btnSubmitGrievance: "ఫిర్యాదు సమర్పించండి",
    myGrievancesHeading: "నా ఫిర్యాదులు & నోటిఫికేషన్లు",
    btnDownloadPdf: "PDF రసీదు డౌన్‌లోడ్ చేయండి",
    reopenHeading: "ఫిర్యాదును మళ్లీ తెరవండి",
    lblReopenReason: "మళ్లీ తెరవడానికి కారణం (కనీసం 10 అక్షరాలు)",
    btnReopen: "ఫిర్యాదును రీఓపెన్ చేయండి",
    trackOtpHeading: "OTP ద్వారా ఫిర్యాదు స్థితి తెలుసుకోండి",
    btnRequestOtp: "ట్రాకింగ్ OTP అభ్యర్థించండి",
    btnSendOtp: "OTP పంపండి",
    btnSendPhoneOtp: "ఫోన్ OTP పంపండి",
    btnResendOtp: "OTP మళ్లీ పంపండి",
    btnVerifyOtp: "OTP ధృవీకరించి స్థితి చూడండి",
    btnVerifyOtpOnly: "OTP ధృవీకరించండి",
    authOtpHeading: "OTP పంపడం & ధృవీకరణ (మొబైల్ / ఇమెయిల్)",
    trackClaimHeading: "క్లెయిమ్ టోకెన్ ద్వారా ట్రాక్ చేయండి",
    opsHeading: "అధికారి & శాఖ ఫిర్యాదుల క్యూ",
    analyticsHeading: "పనితీరు & SLA విశ్లేషణ",
    adminHeading: "మార్పులేని ఆడిట్ లాగ్ & గొలుసు తనిఖీ",
    authHeading: "లాగిన్",
    registerHeading: "పౌర నమోదు",
  },
};

const state = {
  accessToken: sessionStorage.getItem("cp_access") || "",
  refreshToken: sessionStorage.getItem("cp_refresh") || "",
  user: JSON.parse(sessionStorage.getItem("cp_user") || "null"),
  accessProfile: null,
  departments: [],
  jurisdictions: [],
  jurMap: new Map(),
  mfaChallengeToken: "",
  selectedComplaintId: null,
  selectedCitizenComplaintId: null,
  notifCategory: "",
  pickedMapCoords: null,
  currentLang: "en",
  currentView: "auth",
  liveSyncInFlight: false,
  liveSyncTimerId: null,
  refDataLoaded: false,
  otpIntervalId: null,
  authOtpIntervalId: null,
  citizenOtpIntervalId: null,
  assignableStaff: [],
  devRoleCreds: [],
};

function t(key, fallback) {
  return (I18N[state.currentLang] && I18N[state.currentLang][key]) || I18N.en[key] || fallback || key;
}

async function downloadProtectedPdf(path, filename, postBody = null) {
  const headers = {};
  if (state.accessToken) headers.Authorization = `Bearer ${state.accessToken}`;
  const init = postBody
    ? {
        method: "POST",
        headers: { ...headers, "Content-Type": "application/json" },
        body: JSON.stringify(postBody),
      }
    : { method: "GET", headers };
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let detail = `Download failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore non-json error
    }
    throw new Error(detail);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

let refreshInFlight = null;

function $(id) {
  return document.getElementById(id);
}

function showBanner(msg, isError = false) {
  const el = $("status-banner");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
}

function clearElement(el) {
  while (el.firstChild) {
    el.removeChild(el.firstChild);
  }
}

function makeEl(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

async function apiFetch(path, options = {}, retry = true) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (state.accessToken) {
    headers.set("Authorization", `Bearer ${state.accessToken}`);
  }
  let resp;
  try {
    resp = await fetch(`${API_BASE}${path}`, {
      ...options,
      method,
      cache: options.cache || "no-store",
      headers,
    });
  } catch (networkErr) {
    if (retry && method === "GET") {
      await new Promise((r) => setTimeout(r, 400));
      return apiFetch(path, options, false);
    }
    throw new Error(networkErr?.message || "Network connection unavailable");
  }

  if (retry && method === "GET" && [502, 503, 504].includes(resp.status)) {
    await new Promise((r) => setTimeout(r, 400));
    return apiFetch(path, options, false);
  }

  if (resp.status === 401 && retry && state.refreshToken && !path.startsWith("/auth/")) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      return apiFetch(path, options, false);
    }
  }

  const contentType = resp.headers.get("content-type") || "";
  let data;
  if (contentType.includes("application/json")) {
    try {
      data = await resp.json();
    } catch {
      data = await resp.text();
    }
  } else {
    data = await resp.text();
  }

  if (!resp.ok) {
    const detail =
      typeof data === "object" && data && data.detail
        ? data.detail
        : `Request failed (${resp.status})`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

async function tryRefreshToken() {
  if (refreshInFlight) {
    return refreshInFlight;
  }
  refreshInFlight = (async () => {
    try {
      const resp = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: state.refreshToken }),
      });
      if (!resp.ok) {
        clearSession();
        return false;
      }
      const data = await resp.json();
      saveSession(data);
      return true;
    } catch {
      clearSession();
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

async function downloadEvidenceBlob(evidenceId, filename) {
  try {
    const headers = new Headers();
    if (state.accessToken) {
      headers.set("Authorization", `Bearer ${state.accessToken}`);
    }
    const resp = await fetch(`${API_BASE}/evidence/${evidenceId}/download`, { headers });
    if (!resp.ok) {
      throw new Error(`Download failed (${resp.status})`);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || "evidence";
    a.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    showBanner(err.message, true);
  }
}

function saveSession(tokenResponse) {
  state.accessToken = tokenResponse.access_token || "";
  state.refreshToken = tokenResponse.refresh_token || "";
  state.user = tokenResponse.user || null;
  sessionStorage.setItem("cp_access", state.accessToken);
  sessionStorage.setItem("cp_refresh", state.refreshToken);
  sessionStorage.setItem("cp_user", JSON.stringify(state.user));
  updateRoleUI();
}

function clearSession() {
  state.accessToken = "";
  state.refreshToken = "";
  state.user = null;
  state.accessProfile = null;
  state.selectedComplaintId = null;
  state.selectedCitizenComplaintId = null;
  sessionStorage.removeItem("cp_access");
  sessionStorage.removeItem("cp_refresh");
  sessionStorage.removeItem("cp_user");
  updateRoleUI();
}

function switchView(viewName) {
  let target = viewName;
  if (!state.user && target !== "auth" && target !== "track") {
    target = "auth";
    showBanner("Please sign in (or use OTP Login) first to continue.");
  }
  state.currentView = target;
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("hidden", sec.id !== `view-${target}`);
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === target);
  });
}

function switchAuthTab(tabName) {
  const panes = ["signin", "otp", "register"];
  const activeTab = panes.includes(tabName) ? tabName : "signin";
  panes.forEach((p) => {
    const paneEl = $(`auth-pane-${p}`);
    if (paneEl) paneEl.classList.toggle("hidden", p !== activeTab);
  });
  document.querySelectorAll(".auth-tab-btn").forEach((btn) => {
    const isSel = btn.dataset.authTab === activeTab;
    btn.classList.toggle("active", isSel);
    btn.setAttribute("aria-selected", isSel ? "true" : "false");
  });
}

function hasPerm(perm) {
  return Boolean(
    state.accessProfile &&
      Array.isArray(state.accessProfile.permissions) &&
      state.accessProfile.permissions.includes(perm)
  );
}

function updateRoleUI() {
  const user = state.user;
  const sessionBar = $("session-bar");
  const guestBox = $("guest-contact-fields");
  const mfaPanel = $("mfa-enroll-panel");

  const isOfficial = user && user.role !== "CITIZEN";
  const isAnalyticsRole =
    user &&
    ["DEPARTMENT_HEAD", "DISTRICT_COLLECTOR", "STATE_ADMIN", "STATE_NODAL_OFFICER", "AUDITOR", "SUPER_ADMIN"].includes(user.role);
  const isGovernanceRole =
    user &&
    ["DEPARTMENT_HEAD", "DISTRICT_COLLECTOR", "STATE_ADMIN", "STATE_NODAL_OFFICER", "AUDITOR", "SUPER_ADMIN"].includes(user.role);
  const canAssignOrAppeal =
    user &&
    ["SECRETARIAT_OFFICER", "DEPARTMENT_HEAD", "DISTRICT_COLLECTOR", "STATE_ADMIN", "STATE_NODAL_OFFICER", "SUPER_ADMIN"].includes(user.role);
  const canReviewAppeals =
    user && ["DEPARTMENT_HEAD", "DISTRICT_COLLECTOR", "STATE_ADMIN", "STATE_NODAL_OFFICER", "SUPER_ADMIN"].includes(user.role);
  const canTransferDept =
    user && ["DISTRICT_COLLECTOR", "STATE_ADMIN", "STATE_NODAL_OFFICER", "SUPER_ADMIN"].includes(user.role);

  document.body.classList.toggle("is-authenticated", Boolean(user));
  $("nav-citizen").classList.toggle("hidden", !user);
  $("nav-map").classList.toggle("hidden", !user);
  $("nav-operations").classList.toggle("hidden", !isOfficial);
  $("nav-analytics").classList.toggle("hidden", !isAnalyticsRole);
  $("nav-admin").classList.toggle("hidden", !isGovernanceRole);
  $("ops-assign-form").classList.toggle("hidden", !canAssignOrAppeal);
  $("ops-transfer-form").classList.toggle("hidden", !canTransferDept);
  $("ops-appeals-card").classList.toggle("hidden", !canReviewAppeals);
  const needsPhone = !user || !user.phone;
  guestBox.classList.toggle("hidden", Boolean(user) && !needsPhone);
  if ($("c-name-label")) $("c-name-label").classList.toggle("hidden", Boolean(user));
  if ($("c-email-label")) $("c-email-label").classList.toggle("hidden", Boolean(user));
  if ($("c-phone-label")) $("c-phone-label").classList.toggle("hidden", !needsPhone);
  mfaPanel.classList.toggle("hidden", !user);

  if (user) {
    sessionBar.classList.remove("hidden");
    const roleLabel =
      user.role === "CITIZEN" ? "Citizen" :
      ["SECRETARIAT_OFFICER", "DEPARTMENT_OFFICER"].includes(user.role) ? "Local Officer" :
      ["DEPARTMENT_HEAD", "DISTRICT_COLLECTOR", "STATE_ADMIN", "STATE_NODAL_OFFICER"].includes(user.role) ? "Supervisor" :
      ["AUDITOR", "SUPER_ADMIN"].includes(user.role) ? "Admin" : user.role;
    $("session-user-info").textContent = `Signed in as ${user.full_name} (${roleLabel})`;
    loadAccessProfile();
    loadCitizenComplaints();
    loadNotifications();
    loadSessions();
  } else {
    sessionBar.classList.add("hidden");
    $("global-notifications-drawer")?.classList.add("hidden");
    $("session-govt-tier").textContent = "";
    $("citizen-detail-panel").classList.add("hidden");
    $("ops-detail-panel").classList.add("hidden");
    $("btn-mark-all-read").classList.add("hidden");
    $("btn-global-mark-all-read")?.classList.add("hidden");
    clearElement($("citizen-complaints-list"));
    clearElement($("notifications-list"));
    clearElement($("global-notif-list"));
    clearElement($("sessions-list"));
    clearElement($("govt-access-summary"));
    clearElement($("govt-users-list"));
  }
}

async function loadPublicTransparency() {
  const bar = $("public-transparency-bar");
  if (!bar) return;
  try {
    const s = await apiFetch("/analytics/public-summary");
    clearElement(bar);
    const items = [
      ["Total Grievances", s.total_grievances],
      ["Open Grievances", s.open_grievances ?? Math.max(0, (s.total_grievances || 0) - (s.resolved_grievances || 0))],
      ["Resolved", s.resolved_grievances],
      ["Resolution Rate", `${s.resolution_rate_pct}%`],
    ];
    if (s.total_ratings > 0 && s.avg_citizen_rating) {
      items.push(["Citizen Rating", `${s.avg_citizen_rating} ★`]);
    }
    items.forEach(([lbl, val]) => {
      const card = makeEl("div", "kpi-card");
      card.appendChild(makeEl("div", "kpi-label", lbl));
      card.appendChild(makeEl("div", "kpi-value", val));
      bar.appendChild(card);
    });
  } catch (err) {
    if (!bar.children.length) {
      clearElement(bar);
      const card = makeEl("div", "kpi-card");
      card.appendChild(makeEl("div", "kpi-label", "Portal Status"));
      card.appendChild(makeEl("div", "kpi-value small", `Unavailable (${err.message})`));
      bar.appendChild(card);
    }
  }
}

async function loadAccessProfile() {
  if (!state.user) return;
  try {
    const p = await apiFetch("/auth/access-profile");
    state.accessProfile = p;
    const tierLabel = p.jurisdiction_name
      ? `${p.government_level} (Tier ${p.government_tier_rank}) • ${p.jurisdiction_name}`
      : `${p.government_level} (Tier ${p.government_tier_rank})`;
    $("session-govt-tier").textContent = tierLabel;

    $("admin-audit-card").classList.toggle("hidden", !hasPerm("audit:read"));
    $("gis-import-form").classList.toggle("hidden", !hasPerm("gis:manage"));
    $("govt-users-card").classList.toggle("hidden", !hasPerm("user:read_scoped"));
    $("sla-policies-card").classList.toggle("hidden", !hasPerm("sla:read"));
    $("create-sla-form").classList.toggle("hidden", !hasPerm("sla:manage"));

    const roleDescriptions = {
      CITIZEN: "Citizen — Submit and track complaints",
      GOVERNMENT_OFFICIAL: "Government Official — View and manage assigned complaints",
      SECRETARIAT_OFFICER: "Secretariat Officer — Ward/Village intake & field redressal",
      DEPARTMENT_OFFICER: "Department Officer — Mandal/ULB department officer",
      DEPARTMENT_HEAD: "Department Head — Monitor department complaints",
      DISTRICT_COLLECTOR: "District Collector — Monitor district-wide complaints",
      STATE_ADMIN: "State Admin — Monitor state-wide complaints",
      STATE_NODAL_OFFICER: "State Nodal Officer — State grievance oversight",
      AUDITOR: "Auditor — Immutable audit & compliance read-only",
      SUPER_ADMIN: "Super Admin — Manage the entire platform",
    };

    const canCreateOfficers =
      hasPerm("user:manage") && Array.isArray(p.manageable_roles) && p.manageable_roles.length > 0;
    $("create-officer-form").classList.toggle("hidden", !canCreateOfficers);
    if (canCreateOfficers) {
      const roleSel = $("uo-role");
      clearElement(roleSel);
      const cleanRoles = [
        "GOVERNMENT_OFFICIAL",
        "DEPARTMENT_HEAD",
        "DISTRICT_COLLECTOR",
        "STATE_ADMIN",
        "SUPER_ADMIN",
      ];
      const filteredRoles = p.manageable_roles.filter((r) => cleanRoles.includes(r));
      const rolesToShow = filteredRoles.length ? filteredRoles : p.manageable_roles;
      rolesToShow.forEach((r) => {
        const opt = makeEl("option", "", roleDescriptions[r] || r);
        opt.value = r;
        roleSel.appendChild(opt);
      });
    }
    if (state.jurisdictions && state.jurisdictions.length) {
      populateAdminJurisdictionDropdown();
    }

    const box = $("govt-access-summary");
    clearElement(box);
    const mfaRow = makeEl(
      "div",
      "list-item small",
      `Account Security (2FA): ${p.mfa_enabled ? (p.mfa_verified_in_session ? "Enabled & Verified" : "Enabled") : "Not Enrolled"}`
    );
    if (!p.mfa_enabled) {
      const mfaBtn = makeEl("button", "btn btn-secondary btn-sm", "Enable 2FA");
      mfaBtn.type = "button";
      mfaBtn.style.marginLeft = "0.5rem";
      mfaBtn.addEventListener("click", () => switchView("auth"));
      mfaRow.appendChild(mfaBtn);
    }
    const rows = [
      `Your Role: ${roleDescriptions[p.role] || p.role}`,
      `Jurisdiction Scope: ${p.jurisdiction_name ? `${p.jurisdiction_name} [${p.jurisdiction_level || ""}]` : "All Andhra Pradesh (Statewide)"}`,
    ];
    rows.forEach((txt) => box.appendChild(makeEl("div", "list-item small", txt)));
    box.appendChild(mfaRow);
  } catch {
    // Non-fatal
  }
}

function getAdminScopedJurisdictions() {
  const all = state.jurisdictions || [];
  const prof = state.accessProfile;
  if (!prof || prof.role === "SUPER_ADMIN" || !prof.jurisdiction_id) return all;
  const rootId = prof.jurisdiction_id;
  return all.filter((j) => {
    let curr = j;
    const seen = new Set();
    while (curr && !seen.has(curr.id)) {
      if (curr.id === rootId) return true;
      seen.add(curr.id);
      curr = curr.parent_id ? state.jurMap.get(curr.parent_id) : null;
    }
    return false;
  });
}

function populateAdminJurisdictionDropdown() {
  const selectEl = $("uo-jur");
  if (!selectEl) return;
  const levelFilter = $("uo-jur-level")?.value || "ALL";
  const scoped = getAdminScopedJurisdictions();
  const filtered =
    levelFilter === "ALL"
      ? scoped
      : levelFilter === "ULB"
        ? scoped.filter((j) => ["ULB", "MUNICIPAL_CORPORATION", "MUNICIPALITY"].includes(j.level))
        : scoped.filter((j) => j.level === levelFilter);

  clearElement(selectEl);
  const def = makeEl("option", "", "-- Default / Inherit Admin Scope --");
  def.value = "";
  selectEl.appendChild(def);

  const groups = [
    ["State Level", (j) => j.level === "STATE"],
    ["Andhra Pradesh Districts", (j) => j.level === "DISTRICT"],
    ["Municipal Corporations", (j) => j.level === "MUNICIPAL_CORPORATION"],
    ["Municipalities", (j) => ["MUNICIPALITY", "ULB"].includes(j.level)],
    ["Mandals", (j) => j.level === "MANDAL"],
    ["Gram Panchayats", (j) => j.level === "GRAM_PANCHAYAT"],
    ["Ward / Village Secretariats", (j) => j.level === "WARD_SECRETARIAT"],
  ];

  groups.forEach(([label, pred]) => {
    const items = filtered
      .filter(pred)
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name));
    if (!items.length) return;
    const grp = makeEl("optgroup", "");
    grp.label = `${label} (${items.length})`;
    items.forEach((j) => {
      const opt = makeEl("option", "", `${j.name} [${j.level}]`);
      opt.value = j.id;
      grp.appendChild(opt);
    });
    selectEl.appendChild(grp);
  });
}

function renderGovernanceUsers() {
  const box = $("govt-users-list");
  if (!box) return;
  clearElement(box);
  const allUsers = state.adminUsers || [];
  const q = ($("admin-user-search")?.value || "").trim().toLowerCase();
  const roleFilter = $("admin-user-role-filter")?.value || "";
  const users = allUsers.filter((u) => {
    if (roleFilter && u.role !== roleFilter) return false;
    if (q && !`${u.full_name} ${u.email}`.toLowerCase().includes(q)) return false;
    return true;
  });

  if (!users.length) {
    box.appendChild(makeEl("p", "muted small", "No matching officers found."));
    return;
  }

  const manageableRoles = (state.accessProfile && state.accessProfile.manageable_roles) || [];
  const manageableSet = new Set(manageableRoles);
  const cleanRoleOrder = [
    "CITIZEN",
    "GOVERNMENT_OFFICIAL",
    "DEPARTMENT_HEAD",
    "DISTRICT_COLLECTOR",
    "STATE_ADMIN",
    "SUPER_ADMIN",
  ];
  const roleLabels = {
    CITIZEN: "Citizen",
    GOVERNMENT_OFFICIAL: "Government Official",
    DEPARTMENT_HEAD: "Department Head",
    DISTRICT_COLLECTOR: "District Collector",
    STATE_ADMIN: "State Admin",
    SUPER_ADMIN: "Super Admin",
    SECRETARIAT_OFFICER: "Secretariat Officer",
    DEPARTMENT_OFFICER: "Department Officer",
    STATE_NODAL_OFFICER: "State Nodal Officer",
    AUDITOR: "Auditor",
  };
  const scopedJurs = getAdminScopedJurisdictions()
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name));

  users.slice(0, 30).forEach((u) => {
    const item = makeEl("div", "list-item");
    const jurObj = u.jurisdiction_id ? state.jurMap.get(u.jurisdiction_id) : null;
    const jurLabel = jurObj ? `${jurObj.name} [${jurObj.level}]` : "Statewide / Unassigned";
    item.appendChild(
      makeEl(
        "strong",
        "",
        `${u.full_name} — ${roleLabels[u.role] || u.role}${u.is_active ? "" : " [INACTIVE]"}`
      )
    );
    item.appendChild(
      makeEl(
        "div",
        "small muted",
        `${u.email}${u.designation ? ` • ${u.designation}` : ""} • Jurisdiction: ${jurLabel}`
      )
    );
    if (hasPerm("user:manage") && manageableSet.has(u.role) && u.id !== state.user.id) {
      const editRow = makeEl("div", "inline-actions top-gap");
      const rSel = makeEl("select", "");
      rSel.ariaLabel = `Role for ${u.full_name}`;
      const displayRoles = manageableRoles.filter((r) => cleanRoleOrder.includes(r));
      if (!displayRoles.includes(u.role) && manageableSet.has(u.role)) displayRoles.push(u.role);
      const rolesToRender = displayRoles.length ? displayRoles : manageableRoles;
      rolesToRender.forEach((r) => {
        const o = makeEl("option", "", roleLabels[r] || r);
        o.value = r;
        rSel.appendChild(o);
      });
      rSel.value = u.role;

      const jSel = makeEl("select", "");
      jSel.ariaLabel = `Jurisdiction for ${u.full_name}`;
      const jEmpty = makeEl("option", "", "-- Keep / None --");
      jEmpty.value = "";
      jSel.appendChild(jEmpty);
      scopedJurs.forEach((j) => {
        const o = makeEl("option", "", `${j.name} [${j.level}]`);
        o.value = j.id;
        jSel.appendChild(o);
      });
      if (u.jurisdiction_id) jSel.value = u.jurisdiction_id;

      const saveBtn = makeEl("button", "btn btn-primary btn-sm", "Assign Access");
      saveBtn.type = "button";
      saveBtn.addEventListener("click", async () => {
        try {
          const body = { role: rSel.value };
          if (jSel.value) body.jurisdiction_id = jSel.value;
          await apiFetch(`/users/${u.id}`, {
            method: "PATCH",
            body: JSON.stringify(body),
          });
          showBanner(`Updated jurisdiction & role access for ${u.full_name}.`);
          loadGovernanceUsers();
        } catch (err) {
          showBanner(err.message, true);
        }
      });

      const btn = makeEl(
        "button",
        `btn btn-sm ${u.is_active ? "btn-danger" : "btn-secondary"}`,
        u.is_active ? "Deactivate" : "Reactivate"
      );
      btn.type = "button";
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/users/${u.id}`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: !u.is_active }),
          });
          showBanner(`Updated account status for ${u.full_name}.`);
          loadGovernanceUsers();
        } catch (err) {
          showBanner(err.message, true);
        }
      });

      editRow.appendChild(rSel);
      editRow.appendChild(jSel);
      editRow.appendChild(saveBtn);
      editRow.appendChild(btn);
      item.appendChild(editRow);
    }
    box.appendChild(item);
  });
}

async function loadGovernanceUsers() {
  if (!state.user || !hasPerm("user:read_scoped")) return;
  try {
    state.adminUsers = await apiFetch("/users");
    renderGovernanceUsers();
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function loadSlaPolicies() {
  if (!state.user || !hasPerm("sla:read")) return;
  try {
    const policies = await apiFetch("/sla/policies");
    const box = $("sla-policies-list");
    clearElement(box);
    policies.forEach((pol) => {
      const item = makeEl("div", "list-item");
      item.appendChild(
        makeEl(
          "strong",
          "",
          `${pol.name} [${pol.priority}]${pol.is_active ? "" : " (INACTIVE)"}`
        )
      );
      item.appendChild(
        makeEl(
          "div",
          "small muted",
          `Ack: ${pol.acknowledgement_hours}h | Resolution: ${pol.resolution_hours}h | Escalations: L1=${pol.escalation_l1_hours}h, L2=${pol.escalation_l2_hours}h, L3=${pol.escalation_l3_hours}h`
        )
      );
      if (pol.is_active && hasPerm("sla:manage")) {
        const btn = makeEl("button", "btn btn-danger btn-sm top-gap", "Deactivate");
        btn.type = "button";
        btn.addEventListener("click", async () => {
          try {
            await apiFetch(`/sla/policies/${pol.id}`, { method: "DELETE" });
            showBanner("SLA policy deactivated.");
            loadSlaPolicies();
          } catch (err) {
            showBanner(err.message, true);
          }
        });
        item.appendChild(btn);
      }
      box.appendChild(item);
    });
  } catch (err) {
    showBanner(err.message, true);
  }
}

function getDistrictAncestorId(jur, jurMap) {
  let curr = jur;
  const seen = new Set();
  while (curr && !seen.has(curr.id)) {
    seen.add(curr.id);
    if (curr.level === "DISTRICT") return curr.id;
    curr = curr.parent_id ? jurMap.get(curr.parent_id) : null;
  }
  return null;
}

function getJurisdictionBreadcrumb(jurId, jurMap) {
  const parts = [];
  let curr = jurId ? jurMap.get(jurId) : null;
  const seen = new Set();
  while (curr && !seen.has(curr.id)) {
    seen.add(curr.id);
    parts.push(`${curr.name} [${curr.level}]`);
    curr = curr.parent_id ? jurMap.get(curr.parent_id) : null;
  }
  return parts.join(" ← ");
}

function formatJurOptionLabel(j) {
  return j.name_te ? `${j.name} (${j.name_te})` : j.name;
}

function syncManualJurisdictionCascade(stage = "init") {
  const distSel = $("c-jur-district");
  const typeSel = $("c-jur-type");
  const localSel = $("c-jur-local");
  const wardSel = $("c-jur-ward");
  const hiddenInput = $("c-jurisdiction");
  const summaryEl = $("jur-manual-summary");
  if (!distSel || !typeSel || !localSel || !wardSel || !hiddenInput) return;

  if (stage === "reset") {
    distSel.value = "";
  }
  if (stage === "reset" || stage === "district") {
    typeSel.value = "ALL";
    localSel.value = "";
    wardSel.value = "";
  } else if (stage === "type") {
    localSel.value = "";
    wardSel.value = "";
  } else if (stage === "local") {
    wardSel.value = "";
  }

  const distId = distSel.value;
  const distJur = distId ? state.jurMap.get(distId) : null;
  const prevLocal = stage === "ward" ? localSel.value : localSel.value;
  const prevWard = wardSel.value;

  const setStaticSelect = (sel, text) => {
    clearElement(sel);
    const opt = makeEl("option", "", text);
    opt.value = "";
    sel.appendChild(opt);
    sel.value = "";
    sel.disabled = true;
  };

  if (!distJur) {
    typeSel.disabled = true;
    const labels = {
      ALL: "All Local Bodies",
      MUNICIPAL_CORPORATION: "Municipal Corporation",
      MUNICIPALITY: "Municipality",
      MANDAL: "Mandal Parishad",
      GRAM_PANCHAYAT: "Gram Panchayat",
      WARD_SECRETARIAT: "Ward / Village Secretariat",
    };
    Array.from(typeSel.options).forEach((o) => {
      if (labels[o.value]) o.textContent = labels[o.value];
    });
    setStaticSelect(localSel, "-- Select District first --");
    setStaticSelect(wardSel, "-- Select Local Body first --");
    hiddenInput.value = "";
    if (summaryEl) {
      summaryEl.textContent =
        "Auto-route via GPS coordinates, or choose District -> Municipal Corp / Municipality / Panchayat above.";
    }
    return;
  }

  if (distJur.level === "STATE") {
    typeSel.disabled = true;
    setStaticSelect(localSel, "-- State Level Selected --");
    setStaticSelect(wardSel, "-- N/A for State Level --");
    hiddenInput.value = distJur.id;
    if (summaryEl) summaryEl.textContent = `Selected: ${distJur.name} [STATE]`;
    return;
  }

  // Filter all sub-jurisdictions under this district
  const inDistrict = state.jurisdictions.filter(
    (j) => j.id !== distJur.id && getDistrictAncestorId(j, state.jurMap) === distJur.id
  );
  const byLevel = {
    MUNICIPAL_CORPORATION: inDistrict
      .filter((j) => j.level === "MUNICIPAL_CORPORATION")
      .sort((a, b) => a.name.localeCompare(b.name)),
    MUNICIPALITY: inDistrict
      .filter((j) => ["MUNICIPALITY", "ULB"].includes(j.level))
      .sort((a, b) => a.name.localeCompare(b.name)),
    MANDAL: inDistrict.filter((j) => j.level === "MANDAL").sort((a, b) => a.name.localeCompare(b.name)),
    GRAM_PANCHAYAT: inDistrict
      .filter((j) => j.level === "GRAM_PANCHAYAT")
      .sort((a, b) => a.name.localeCompare(b.name)),
    WARD_SECRETARIAT: inDistrict
      .filter((j) => j.level === "WARD_SECRETARIAT")
      .sort((a, b) => a.name.localeCompare(b.name)),
  };

  typeSel.disabled = false;
  const nonSecCount =
    byLevel.MUNICIPAL_CORPORATION.length +
    byLevel.MUNICIPALITY.length +
    byLevel.MANDAL.length +
    byLevel.GRAM_PANCHAYAT.length;
  const countLabels = {
    ALL: `All Local Bodies (${nonSecCount})`,
    MUNICIPAL_CORPORATION: `Municipal Corporation (${byLevel.MUNICIPAL_CORPORATION.length})`,
    MUNICIPALITY: `Municipality (${byLevel.MUNICIPALITY.length})`,
    MANDAL: `Mandal Parishad (${byLevel.MANDAL.length})`,
    GRAM_PANCHAYAT: `Gram Panchayat (${byLevel.GRAM_PANCHAYAT.length})`,
    WARD_SECRETARIAT: `Ward / Village Secretariat (${byLevel.WARD_SECRETARIAT.length})`,
  };
  Array.from(typeSel.options).forEach((o) => {
    if (countLabels[o.value]) o.textContent = countLabels[o.value];
  });

  // Populate step 3: Municipal Corp / Municipality / Mandal / Gram Panchayat
  const selectedType = typeSel.value || "ALL";
  clearElement(localSel);
  const distLevelOpt = makeEl("option", "", `-- District Administration (${distJur.name}) --`);
  distLevelOpt.value = "";
  localSel.appendChild(distLevelOpt);

  const appendLocalGroup = (label, items) => {
    if (!items.length) return;
    const grp = makeEl("optgroup", "");
    grp.label = label;
    items.forEach((j) => {
      const opt = makeEl("option", "", formatJurOptionLabel(j));
      opt.value = j.id;
      grp.appendChild(opt);
    });
    localSel.appendChild(grp);
  };

  let hasLocalOptions = false;
  if (selectedType === "ALL") {
    appendLocalGroup("Municipal Corporations", byLevel.MUNICIPAL_CORPORATION);
    appendLocalGroup("Municipalities & Nagar Panchayats", byLevel.MUNICIPALITY);
    appendLocalGroup("Mandals (Mandal Parishad)", byLevel.MANDAL);
    appendLocalGroup("Gram Panchayats", byLevel.GRAM_PANCHAYAT);
    hasLocalOptions = nonSecCount > 0;
  } else {
    const items = byLevel[selectedType] || [];
    items.forEach((j) => {
      const opt = makeEl("option", "", formatJurOptionLabel(j));
      opt.value = j.id;
      localSel.appendChild(opt);
    });
    hasLocalOptions = items.length > 0;
    if (!hasLocalOptions) {
      const noneOpt = makeEl("option", "", `-- No ${selectedType} entries in ${distJur.name} --`);
      noneOpt.value = "";
      noneOpt.disabled = true;
      localSel.appendChild(noneOpt);
    }
  }
  localSel.disabled = !hasLocalOptions;
  if (prevLocal && Array.from(localSel.options).some((o) => o.value === prevLocal)) {
    localSel.value = prevLocal;
  } else {
    localSel.value = "";
  }

  // Populate step 4: Ward / Village Secretariat (optional drill-down)
  const chosenLocalId = localSel.value;
  const chosenLocal = chosenLocalId ? state.jurMap.get(chosenLocalId) : null;
  if (selectedType === "WARD_SECRETARIAT" || chosenLocal?.level === "WARD_SECRETARIAT") {
    setStaticSelect(wardSel, "-- Secretariat chosen in Step 3 --");
  } else {
    let wardCandidates = byLevel.WARD_SECRETARIAT;
    if (chosenLocal) {
      const childGpIds = new Set(
        byLevel.GRAM_PANCHAYAT.filter((gp) => gp.parent_id === chosenLocal.id).map((gp) => gp.id)
      );
      wardCandidates = wardCandidates.filter(
        (w) => w.parent_id === chosenLocal.id || (w.parent_id && childGpIds.has(w.parent_id))
      );
    }
    if (!wardCandidates.length) {
      setStaticSelect(wardSel, "-- No Ward/Village Secretariat under selection --");
    } else {
      clearElement(wardSel);
      const anyWardOpt = makeEl("option", "", `-- Optional: All Secretariats (${wardCandidates.length}) --`);
      anyWardOpt.value = "";
      wardSel.appendChild(anyWardOpt);
      wardCandidates.forEach((w) => {
        const opt = makeEl("option", "", formatJurOptionLabel(w));
        opt.value = w.id;
        wardSel.appendChild(opt);
      });
      wardSel.disabled = false;
      if (prevWard && Array.from(wardSel.options).some((o) => o.value === prevWard)) {
        wardSel.value = prevWard;
      } else {
        wardSel.value = "";
      }
    }
  }

  const finalId = wardSel.value || localSel.value || distJur.id;
  hiddenInput.value = finalId;
  if (summaryEl) {
    summaryEl.textContent = `Selected: ${getJurisdictionBreadcrumb(finalId, state.jurMap)}`;
  }
}

async function loadReferenceData() {
  try {
    const [categories, jurisdictions, departments] = await Promise.all([
      apiFetch("/categories"),
      apiFetch("/jurisdictions"),
      apiFetch("/departments"),
    ]);
    state.jurisdictions = jurisdictions;
    state.jurMap = new Map(jurisdictions.map((j) => [j.id, j]));
    state.departments = departments;

    const catSelect = $("c-category");
    clearElement(catSelect);
    const autoCatOpt = makeEl("option", "", "✨ Auto-Classify Category & Department via AI");
    autoCatOpt.value = "AUTO";
    catSelect.appendChild(autoCatOpt);
    categories.forEach((c) => {
      const opt = makeEl("option", "", `${c.name} (${c.default_priority})`);
      opt.value = c.id;
      catSelect.appendChild(opt);
    });
    if (categories.length) catSelect.value = categories[0].id;

    function populateJurisdictionSelect(selectEl, defaultLabel, includeLocalLevels = true) {
      clearElement(selectEl);
      const defaultOpt = makeEl("option", "", defaultLabel);
      defaultOpt.value = "";
      selectEl.appendChild(defaultOpt);

      const districts = jurisdictions
        .filter((j) => j.level === "DISTRICT")
        .sort((a, b) => a.name.localeCompare(b.name));
      const states = jurisdictions
        .filter((j) => j.level === "STATE")
        .sort((a, b) => a.name.localeCompare(b.name));

      const appendGroup = (label, items, formatter) => {
        if (!items.length) return;
        const grp = makeEl("optgroup", "");
        grp.label = label;
        items.forEach((j) => {
          const opt = makeEl("option", "", formatter(j));
          opt.value = j.id;
          grp.appendChild(opt);
        });
        selectEl.appendChild(grp);
      };

      appendGroup(
        `Andhra Pradesh Districts (${districts.length})`,
        districts,
        (j) => formatJurOptionLabel(j)
      );
      if (includeLocalLevels) {
        const corps = jurisdictions
          .filter((j) => j.level === "MUNICIPAL_CORPORATION")
          .sort((a, b) => a.name.localeCompare(b.name));
        const muns = jurisdictions
          .filter((j) => ["MUNICIPALITY", "ULB"].includes(j.level))
          .sort((a, b) => a.name.localeCompare(b.name));
        const mandals = jurisdictions
          .filter((j) => j.level === "MANDAL")
          .sort((a, b) => a.name.localeCompare(b.name));
        const gps = jurisdictions
          .filter((j) => j.level === "GRAM_PANCHAYAT")
          .sort((a, b) => a.name.localeCompare(b.name));
        const wards = jurisdictions
          .filter((j) => j.level === "WARD_SECRETARIAT")
          .sort((a, b) => a.name.localeCompare(b.name));
        appendGroup(`Municipal Corporations (${corps.length})`, corps, (j) => j.name);
        appendGroup(`Municipalities (${muns.length})`, muns, (j) => j.name);
        appendGroup(`Mandals (${mandals.length})`, mandals, (j) => j.name);
        appendGroup(`Gram Panchayats (${gps.length})`, gps, (j) => j.name);
        appendGroup(`Ward / Village Secretariats (${wards.length})`, wards, (j) => j.name);
      }
      appendGroup("State Level", states, (j) => `${j.name} [${j.level}]`);
    }

    const distSelect = $("c-jur-district");
    populateJurisdictionSelect(distSelect, "-- Auto-route via GPS (or choose District) --", false);
    syncManualJurisdictionCascade("init");

    populateAdminJurisdictionDropdown();

    const analyticsDist = $("analytics-district-filter");
    if (analyticsDist) {
      clearElement(analyticsDist);
      const allDistOpt = makeEl("option", "", "All AP Districts (Statewide / Scoped)");
      allDistOpt.value = "";
      analyticsDist.appendChild(allDistOpt);
      jurisdictions
        .filter((j) => j.level === "DISTRICT")
        .sort((a, b) => a.name.localeCompare(b.name))
        .forEach((j) => {
          const opt = makeEl("option", "", j.name);
          opt.value = j.id;
          analyticsDist.appendChild(opt);
        });
    }

    const jurDir = $("jurisdictions-directory");
    clearElement(jurDir);

    jurisdictions.forEach((j) => {
      const row = makeEl("div", "list-item small");
      row.appendChild(
        makeEl(
          "strong",
          "",
          `${j.name} (${j.code}) — ${j.level} • ${j.is_authoritative ? "Authoritative" : "Synthetic/Dev"}`
        )
      );
      jurDir.appendChild(row);
    });

    const deptSel1 = $("ops-transfer-dept");
    const deptSel2 = $("uo-dept");
    clearElement(deptSel1);
    clearElement(deptSel2);
    const noDeptOpt = makeEl("option", "", "-- None (Collector / State / Secretariat) --");
    noDeptOpt.value = "";
    deptSel2.appendChild(noDeptOpt);
    departments.forEach((d) => {
      const o1 = makeEl("option", "", `${d.name} (${d.code})`);
      o1.value = d.id;
      deptSel1.appendChild(o1);

      const o2 = makeEl("option", "", `${d.name} (${d.code})`);
      o2.value = d.id;
      deptSel2.appendChild(o2);
    });
    state.refDataLoaded = true;
  } catch (err) {
    showBanner(`Unable to load reference data: ${err.message}`, true);
  }
}

function renderEvidenceList(container, items) {
  clearElement(container);
  if (!items.length) {
    container.appendChild(makeEl("p", "muted small", "No evidence attachments."));
    return;
  }
  items.forEach((ev) => {
    const row = makeEl("div", "list-item");
    row.appendChild(
      makeEl(
        "div",
        "small",
        `${ev.original_filename} (${ev.content_type}, ${ev.size_bytes} bytes) — Scan: ${ev.scan_status}`
      )
    );
    if (!ev.is_quarantined && ev.scan_status === "CLEAN") {
      const actions = makeEl("div", "inline-actions top-gap");
      const dlBtn = makeEl("button", "btn btn-secondary btn-sm", "Download");
      dlBtn.type = "button";
      dlBtn.addEventListener("click", () => downloadEvidenceBlob(ev.id, ev.original_filename));
      actions.appendChild(dlBtn);

      if ((ev.content_type || "").startsWith("image/")) {
        const previewBtn = makeEl("button", "btn btn-secondary btn-sm", "Preview");
        previewBtn.type = "button";
        const previewBox = makeEl("div", "top-gap hidden", "");
        previewBtn.addEventListener("click", async () => {
          if (!previewBox.classList.contains("hidden")) {
            previewBox.classList.add("hidden");
            return;
          }
          try {
            const headers = new Headers();
            if (state.accessToken) headers.set("Authorization", `Bearer ${state.accessToken}`);
            const resp = await fetch(`${API_BASE}/evidence/${ev.id}/download`, { headers });
            if (!resp.ok) throw new Error(`Preview failed (${resp.status})`);
            const blob = await resp.blob();
            const reader = new FileReader();
            reader.onload = () => {
              clearElement(previewBox);
              const img = document.createElement("img");
              img.src = String(reader.result || "");
              img.alt = ev.original_filename;
              img.style.maxWidth = "220px";
              img.style.maxHeight = "160px";
              img.style.borderRadius = "6px";
              img.style.border = "1px solid #cbd5e1";
              previewBox.appendChild(img);
              previewBox.classList.remove("hidden");
            };
            reader.readAsDataURL(blob);
          } catch (err) {
            showBanner(err.message, true);
          }
        });
        actions.appendChild(previewBtn);

        const aiBtn = makeEl("button", "btn btn-primary btn-sm", "Photo AI Check");
        aiBtn.type = "button";
        const aiBox = makeEl("div", "small muted top-gap hidden", "");
        aiBtn.addEventListener("click", async () => {
          try {
            const res = await apiFetch(`/evidence/${ev.id}/ai-analyze`, { method: "POST" });
            aiBox.classList.remove("hidden");
            const dim = res.width && res.height ? `${res.width}x${res.height}px` : "Unknown dims";
            const flags = (res.flags || []).length ? ` | Flags: ${res.flags.join("; ")}` : "";
            aiBox.textContent = `Photo AI: ${res.verdict} (Quality ${res.quality_score}/100, ${dim}, EXIF=${res.has_exif ? "Yes" : "No"}, GPS=${res.has_gps_exif ? "Yes" : "No"}, Context: ${(res.detected_context || []).join(", ")})${flags}`;
          } catch (err) {
            showBanner(err.message, true);
          }
        });
        actions.appendChild(aiBtn);
        row.appendChild(actions);
        row.appendChild(previewBox);
        row.appendChild(aiBox);
      } else {
        row.appendChild(actions);
      }
    }
    container.appendChild(row);
  });
}

function renderCommentsList(container, comments) {
  clearElement(container);
  if (!comments.length) {
    container.appendChild(makeEl("p", "muted small", "No comments yet."));
    return;
  }
  comments.forEach((cm) => {
    const item = makeEl("div", "list-item");
    const hdr = makeEl(
      "div",
      "small muted",
      `${cm.author_role}${cm.is_internal ? " [INTERNAL NOTE]" : ""} • ${new Date(cm.created_at).toLocaleString()}`
    );
    item.appendChild(hdr);
    item.appendChild(makeEl("div", "", cm.body));
    container.appendChild(item);
  });
}

function renderTimeline(ul, steps) {
  clearElement(ul);
  if (!steps.length) {
    ul.appendChild(makeEl("li", "muted small", "No status transitions yet."));
    return;
  }
  steps.forEach((h) => {
    const ts = new Date(h.created_at || h.timestamp).toLocaleString();
    ul.appendChild(makeEl("li", "small", `${ts} — ${h.to_status}: ${h.remarks || ""}`));
  });
}

async function openCitizenComplaintDetail(complaintId) {
  state.selectedCitizenComplaintId = complaintId;
  try {
    const [detail, history, comments, evidence] = await Promise.all([
      apiFetch(`/complaints/${complaintId}`),
      apiFetch(`/complaints/${complaintId}/history/status`),
      apiFetch(`/complaints/${complaintId}/comments`),
      apiFetch(`/evidence/complaints/${complaintId}`),
    ]);
    $("citizen-detail-panel").classList.remove("hidden");
    $("cit-detail-title").textContent = `${detail.tracking_number} — ${detail.title}`;
    $("cit-detail-meta").textContent = `Status: ${detail.status} | Priority: ${detail.priority} | Dept: ${detail.department_name || ""} | Jurisdiction: ${detail.jurisdiction_name || "Unassigned"}${detail.resolution_summary ? ` | Resolution: ${detail.resolution_summary}` : ""}`;
    $("cit-detail-desc").textContent = detail.description;
    renderTimeline($("cit-detail-timeline"), history);
    renderEvidenceList($("cit-evidence-list"), evidence);
    renderCommentsList($("cit-comments-list"), comments);

    const canRate = Boolean(state.user) && ["RESOLVED", "CLOSED"].includes(detail.status);
    $("cit-feedback-form").classList.toggle("hidden", !canRate);

    const canAppeal =
      Boolean(state.user) && ["RESOLVED", "CLOSED", "REJECTED"].includes(detail.status);
    $("cit-appeal-form").classList.toggle("hidden", !canAppeal);
    $("cit-reopen-form").classList.toggle("hidden", !canAppeal);
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function loadCitizenComplaints() {
  if (!state.user) return;
  try {
    const items = await apiFetch("/complaints?my_submissions=true");
    const container = $("citizen-complaints-list");
    clearElement(container);
    if (!items.length) {
      container.appendChild(makeEl("p", "muted", "No complaints found."));
      return;
    }
    items.forEach((c) => {
      const card = makeEl("div", "list-item");
      card.appendChild(makeEl("strong", "", `${c.tracking_number} — ${c.title}`));
      card.appendChild(
        makeEl(
          "div",
          "muted small",
          `Status: ${c.status} | Priority: ${c.priority} | Dept: ${c.department_name || ""}`
        )
      );
      const btn = makeEl("button", "btn btn-secondary btn-sm top-gap", "View Details / Evidence / Appeal");
      btn.type = "button";
      btn.addEventListener("click", () => openCitizenComplaintDetail(c.id));
      card.appendChild(btn);
      container.appendChild(card);
    });
  } catch (err) {
    showBanner(err.message, true);
  }
}

function renderNotificationListInto(container, items, emptyText) {
  if (!container) return;
  clearElement(container);
  if (!items.length) {
    container.appendChild(makeEl("p", "muted small", emptyText));
    return;
  }
  items.slice(0, 12).forEach((n) => {
    const card = makeEl("div", "list-item");
    const topRow = makeEl("div", "inline-actions");
    const badgeCls =
      n.urgency === "HIGH" ? "badge badge-danger" : n.urgency === "MEDIUM" ? "badge badge-warn" : "badge";
    topRow.appendChild(makeEl("span", badgeCls, `${n.smart_category} • ${n.urgency}`));
    topRow.appendChild(makeEl("strong", "", `${n.subject}${n.is_read ? "" : " (Unread)"}`));
    card.appendChild(topRow);
    card.appendChild(makeEl("div", "small top-gap", n.body));
    if (!n.is_read) {
      const readBtn = makeEl("button", "btn btn-secondary btn-sm top-gap", "Mark Read");
      readBtn.type = "button";
      readBtn.addEventListener("click", async () => {
        try {
          await apiFetch(`/notifications/${n.id}/read`, { method: "POST" });
          loadNotifications();
        } catch (err) {
          showBanner(err.message, true);
        }
      });
      card.appendChild(readBtn);
    }
    container.appendChild(card);
  });
}

async function loadNotifications() {
  if (!state.user) return;
  try {
    const digest = await apiFetch("/notifications/smart-digest");
    const unread = digest.total_unread || 0;
    $("unread-notif-count").textContent = String(unread);
    $("notif-digest-summary").textContent = digest.digest_summary || "";
    if ($("global-notif-summary")) {
      $("global-notif-summary").textContent = digest.digest_summary || "All notifications up to date.";
    }
    $("btn-mark-all-read").classList.toggle("hidden", unread === 0);
    $("btn-global-mark-all-read")?.classList.toggle("hidden", unread === 0);
    $("btn-clear-cat-notif").classList.toggle(
      "hidden",
      !state.notifCategory || (digest.unread_by_category?.[state.notifCategory] || 0) === 0
    );

    const allItems = digest.items || [];
    const filteredItems = allItems.filter(
      (i) => !state.notifCategory || i.smart_category === state.notifCategory
    );
    renderNotificationListInto($("notifications-list"), filteredItems, "No notifications in this category.");
    renderNotificationListInto($("global-notif-list"), allItems, "No notifications yet.");
  } catch (err) {
    const msg = `Unable to load notifications: ${err.message}`;
    [$("notifications-list"), $("global-notif-list")].forEach((container) => {
      if (container && !container.children.length) {
        container.appendChild(makeEl("p", "muted small", msg));
      }
    });
  }
}

function renderTrackingResult(data) {
  const box = $("tracking-result");
  clearElement(box);
  box.classList.remove("hidden");

  const hdr = makeEl("div", "card-header-row");
  hdr.appendChild(makeEl("h3", "", `${data.tracking_number}: ${data.title}`));
  const hdrRight = makeEl("div", "inline-actions");
  const slaCls =
    data.sla_health === "OVERDUE"
      ? "badge badge-danger"
      : data.sla_health === "WARNING"
        ? "badge badge-warn"
        : "badge badge-ok";
  hdrRight.appendChild(makeEl("span", slaCls, `SLA: ${data.sla_health || "ON_TRACK"}`));
  if (data.receipt_token) {
    const pdfBtn = makeEl("button", "btn btn-secondary btn-sm", t("btnDownloadPdf", "Download PDF Receipt"));
    pdfBtn.type = "button";
    pdfBtn.addEventListener("click", async () => {
      try {
        await downloadProtectedPdf(
          "/tracking/acknowledgement.pdf",
          `CivicPulse-Ack-${data.tracking_number}.pdf`,
          { tracking_number: data.tracking_number, receipt_token: data.receipt_token }
        );
      } catch (err) {
        showBanner(err.message, true);
      }
    });
    hdrRight.appendChild(pdfBtn);
  }
  hdr.appendChild(hdrRight);
  box.appendChild(hdr);

  // 5-stage visual stepper
  const stepper = makeEl("div", "stepper");
  (data.stages || []).forEach((st) => {
    const cls = `step-pill${st.completed ? " done" : ""}${st.current ? " current" : ""}`;
    stepper.appendChild(makeEl("div", cls, st.name));
  });
  box.appendChild(stepper);

  const track = makeEl("div", "bar-track");
  const fill = makeEl("div", "bar-fill");
  fill.style.width = `${data.progress_pct || 0}%`;
  track.appendChild(fill);
  box.appendChild(track);

  const remText =
    data.sla_remaining_hours !== null && data.sla_remaining_hours !== undefined
      ? data.sla_remaining_hours >= 0
        ? `${data.sla_remaining_hours}h remaining`
        : `${Math.abs(data.sla_remaining_hours)}h overdue`
      : "N/A";
  const expResRaw = data.expected_resolution_date || data.sla_due_at;
  const expResText = expResRaw ? new Date(expResRaw).toLocaleString() : "Pending SLA";

  // Phase 2 Dashboard Info Cards: Officer Details + Expected Resolution Date + Next Action
  const dashGrid = makeEl("div", "kpi-grid top-gap");
  const officerCard = makeEl("div", "kpi-card");
  officerCard.appendChild(makeEl("div", "kpi-label", "Assigned Officer & Department"));
  officerCard.appendChild(
    makeEl(
      "div",
      "small",
      data.assigned_officer_name
        ? `${data.assigned_officer_name} (${data.assigned_officer_designation || "Officer"})`
        : "Awaiting Officer Allotment"
    )
  );
  officerCard.appendChild(
    makeEl(
      "div",
      "muted small",
      `${data.department_name || "General"}${data.department_helpline ? ` • Helpline: ${data.department_helpline}` : ""}`
    )
  );

  const resDateCard = makeEl("div", "kpi-card");
  resDateCard.appendChild(makeEl("div", "kpi-label", "Expected Resolution Date"));
  resDateCard.appendChild(makeEl("div", "small", expResText));
  resDateCard.appendChild(
    makeEl(
      "div",
      "muted small",
      data.resolved_at
        ? `Resolved: ${new Date(data.resolved_at).toLocaleString()}`
        : `Window: ${remText} | Priority: ${data.priority}`
    )
  );

  const tierCard = makeEl("div", "kpi-card");
  tierCard.appendChild(makeEl("div", "kpi-label", `Jurisdiction & Tier (${data.progress_pct || 0}%)`));
  tierCard.appendChild(makeEl("div", "small", `${data.jurisdiction_name || "AP"} • ${data.escalation_tier_label || "Officer"}`));
  tierCard.appendChild(makeEl("div", "muted small", data.next_expected_action || data.current_stage));

  dashGrid.appendChild(officerCard);
  dashGrid.appendChild(resDateCard);
  dashGrid.appendChild(tierCard);
  box.appendChild(dashGrid);

  if (data.resolution_summary) {
    box.appendChild(makeEl("p", "small top-gap", `Resolution: ${data.resolution_summary}`));
  }
  const ul = makeEl("ul", "timeline-list top-gap");
  (data.timeline || []).forEach((step) => {
    ul.appendChild(
      makeEl(
        "li",
        "small",
        `${new Date(step.timestamp).toLocaleString()} — ${step.to_status}: ${step.remarks || ""}`
      )
    );
  });
  box.appendChild(ul);
}

async function loadSmartMap() {
  const svg = $("gis-svg-map");
  if (!svg) return;
  try {
    const data = await apiFetch("/gis/map-data");
    clearElement(svg);

    const NS = "http://www.w3.org/2000/svg";
    const W = 640;
    const H = 460;
    const pad = 24;
    const b = data.bounds || { min_lat: 12.6, max_lat: 19.2, min_lon: 76.7, max_lon: 84.8 };
    const spanLon = Math.max(0.01, b.max_lon - b.min_lon);
    const spanLat = Math.max(0.01, b.max_lat - b.min_lat);

    const proj = (lon, lat) => {
      const x = pad + ((lon - b.min_lon) / spanLon) * (W - pad * 2);
      const y = H - pad - ((lat - b.min_lat) / spanLat) * (H - pad * 2);
      return [x, y];
    };
    const invProj = (x, y) => {
      const lon = b.min_lon + ((x - pad) / (W - pad * 2)) * spanLon;
      const lat = b.min_lat + ((H - pad - y) / (H - pad * 2)) * spanLat;
      return [lat, lon];
    };

    const layerFilter = $("map-level-filter").value;
    const polys = (data.polygons || []).filter(
      (p) => layerFilter === "ALL" || p.level === layerFilter || p.level === "STATE"
    );

    const renderRing = (ring) =>
      ring
        .map((pt, idx) => {
          const [x, y] = proj(pt[0], pt[1]);
          return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
        })
        .join(" ") + " Z";

    polys.forEach((poly) => {
      if (!poly.geometry) return;
      const geom = poly.geometry;
      let d = "";
      if (geom.type === "Polygon") {
        d = (geom.coordinates || []).map(renderRing).join(" ");
      } else if (geom.type === "MultiPolygon") {
        d = (geom.coordinates || [])
          .map((pCoords) => pCoords.map(renderRing).join(" "))
          .join(" ");
      }
      if (!d) return;

      const path = document.createElementNS(NS, "path");
      path.setAttribute("d", d);
      const intensity = Math.min(0.65, 0.1 + (poly.open_complaints || 0) * 0.08);
      path.setAttribute(
        "fill",
        poly.level === "STATE" ? "rgba(15, 118, 110, 0.06)" : `rgba(15, 118, 110, ${intensity})`
      );
      path.setAttribute("stroke", poly.level === "STATE" ? "#0b2545" : "#0f766e");
      path.setAttribute("stroke-width", poly.level === "STATE" ? "2" : "1.4");
      path.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const insp = $("map-inspector");
        clearElement(insp);
        insp.appendChild(makeEl("strong", "", `${poly.name} (${poly.code})`));
        insp.appendChild(
          makeEl(
            "div",
            "small muted",
            `Level: ${poly.level} • ${poly.is_authoritative ? "Authoritative" : "Synthetic Dev"}`
          )
        );
        insp.appendChild(
          makeEl(
            "div",
            "small top-gap",
            `Total: ${poly.total_complaints} | Open: ${poly.open_complaints} | Overdue: ${poly.overdue_complaints}`
          )
        );
        if (poly.centroid_lat && poly.centroid_lon) {
          pickMapCoordinate(poly.centroid_lat, poly.centroid_lon);
        }
      });
      svg.appendChild(path);

      if (poly.centroid_lat && poly.centroid_lon && poly.level !== "STATE") {
        const [cx, cy] = proj(poly.centroid_lon, poly.centroid_lat);
        const lbl = document.createElementNS(NS, "text");
        lbl.setAttribute("x", cx.toFixed(1));
        lbl.setAttribute("y", cy.toFixed(1));
        lbl.setAttribute("text-anchor", "middle");
        lbl.setAttribute("font-size", "10");
        lbl.setAttribute("fill", "#0b2545");
        lbl.textContent = poly.code;
        svg.appendChild(lbl);
      }
    });

    (data.hotspots || []).forEach((hs) => {
      const [hx, hy] = proj(hs.longitude, hs.latitude);
      const circle = document.createElementNS(NS, "circle");
      circle.setAttribute("cx", hx.toFixed(1));
      circle.setAttribute("cy", hy.toFixed(1));
      circle.setAttribute("r", hs.is_overdue || hs.priority === "CRITICAL" ? "6.5" : "5");
      const color =
        hs.status === "RESOLVED" || hs.status === "CLOSED"
          ? "#16a34a"
          : hs.is_overdue || hs.priority === "CRITICAL"
            ? "#dc2626"
            : "#d97706";
      circle.setAttribute("fill", color);
      circle.setAttribute("stroke", "#ffffff");
      circle.setAttribute("stroke-width", "1.5");
      circle.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const insp = $("map-inspector");
        clearElement(insp);
        insp.appendChild(makeEl("strong", "", `${hs.tracking_number} — ${hs.title}`));
        insp.appendChild(
          makeEl(
            "div",
            "small",
            `Status: ${hs.status} | Priority: ${hs.priority}${hs.is_overdue ? " (OVERDUE)" : ""}`
          )
        );
        insp.appendChild(
          makeEl(
            "div",
            "small muted",
            `Dept: ${hs.department_name || "N/A"} | Jurisdiction: ${hs.jurisdiction_name || "N/A"} (${hs.latitude}, ${hs.longitude})`
          )
        );
      });
      svg.appendChild(circle);
    });

    svg.onclick = (ev) => {
      const rect = svg.getBoundingClientRect();
      const sx = ((ev.clientX - rect.left) / rect.width) * W;
      const sy = ((ev.clientY - rect.top) / rect.height) * H;
      const [lat, lon] = invProj(sx, sy);
      pickMapCoordinate(lat, lon);
    };
  } catch (err) {
    showBanner(`Unable to load GIS Smart Map: ${err.message}`, true);
  }
}

async function pickMapCoordinate(lat, lon) {
  const fLat = Number(lat.toFixed(5));
  const fLon = Number(lon.toFixed(5));
  state.pickedMapCoords = { lat: fLat, lon: fLon };
  $("map-picked-coords").classList.remove("hidden");
  $("map-picked-text").textContent = `Selected Coordinates: ${fLat}, ${fLon} (resolving GIS...)`;
  try {
    const res = await apiFetch(`/gis/lookup?lat=${fLat}&lon=${fLon}`);
    $("map-picked-text").textContent = res.matched
      ? `Coordinates (${fLat}, ${fLon}) -> ${res.jurisdiction.name} [${res.jurisdiction.level}] (${res.method})`
      : `Coordinates (${fLat}, ${fLon}) -> Outside configured boundary polygons`;
  } catch {
    // Non-fatal
  }
}

async function openOpsComplaintDetail(complaintId) {
  state.selectedComplaintId = complaintId;
  try {
    const [detail, comments, evidence, history] = await Promise.all([
      apiFetch(`/complaints/${complaintId}`),
      apiFetch(`/complaints/${complaintId}/comments`),
      apiFetch(`/evidence/complaints/${complaintId}`),
      apiFetch(`/complaints/${complaintId}/history/status`),
    ]);
    $("ops-selected-tracking").textContent = detail.tracking_number;
    $("ops-detail-panel").classList.remove("hidden");

    const sum = $("ops-complaint-summary");
    clearElement(sum);
    sum.appendChild(makeEl("strong", "", `${detail.title} (${detail.status} • ${detail.priority})`));
    sum.appendChild(
      makeEl(
        "div",
        "small muted",
        `Citizen: ${detail.citizen_name_masked} (${detail.citizen_phone_masked}) | Dept: ${detail.department_name || ""} | Assigned: ${detail.assigned_officer_name || "Unassigned"}`
      )
    );
    sum.appendChild(makeEl("p", "small", detail.description));

    renderCommentsList($("ops-comments-list"), comments);
    renderEvidenceList($("ops-evidence-list"), evidence);
    renderTimeline($("ops-timeline-list"), history);

    if (!$("ops-assign-form").classList.contains("hidden")) {
      loadAssignableOfficers();
    }
  } catch (err) {
    showBanner(err.message, true);
  }
}

function renderAssignableStaffByRole() {
  const roleSel = $("ops-assign-role");
  const staffSel = $("ops-assign-officer");
  if (!staffSel) return;
  const staff = state.assignableStaff || [];

  const roleLabels = {
    "": "All Staff Roles",
    GOVERNMENT_OFFICIAL: "Government Official (Assigned Complaints)",
    SECRETARIAT_OFFICER: "Secretariat Officer (Ward / Village)",
    DEPARTMENT_OFFICER: "Department Officer (Mandal / ULB)",
    DEPARTMENT_HEAD: "Department Head (District)",
    DISTRICT_COLLECTOR: "District Collector",
    STATE_ADMIN: "State Admin (Statewide)",
    STATE_NODAL_OFFICER: "State Nodal Officer",
    SUPER_ADMIN: "Super Admin",
  };
  if (roleSel) {
    Array.from(roleSel.options).forEach((opt) => {
      const cnt = opt.value
        ? staff.filter((u) => u.role === opt.value).length
        : staff.length;
      if (roleLabels[opt.value]) opt.textContent = `${roleLabels[opt.value]} (${cnt})`;
    });
  }

  const chosenRole = roleSel ? roleSel.value : "";
  const filtered = chosenRole ? staff.filter((u) => u.role === chosenRole) : staff;
  clearElement(staffSel);
  if (!filtered.length) {
    const noneOpt = makeEl("option", "", "-- No active staff found for selected role --");
    noneOpt.value = "";
    staffSel.appendChild(noneOpt);
    return;
  }
  filtered.forEach((o) => {
    const desig = o.designation ? ` — ${o.designation}` : "";
    const opt = makeEl("option", "", `${o.full_name}${desig} [${o.role}]`);
    opt.value = o.id;
    staffSel.appendChild(opt);
  });
}

async function loadAssignableOfficers() {
  try {
    const staff = await apiFetch("/users/assignable");
    state.assignableStaff = staff;
  } catch {
    state.assignableStaff = state.user ? [state.user] : [];
  }
  renderAssignableStaffByRole();
}

async function loadOpsQueue() {
  const params = new URLSearchParams();
  const statusVal = $("ops-filter-status").value;
  const prioVal = $("ops-filter-priority").value;
  const qVal = $("ops-search-q").value.trim();
  const overdueOnly = $("ops-filter-overdue").checked;
  const mineOnly = $("ops-filter-mine") && $("ops-filter-mine").checked;
  if (statusVal) params.set("status", statusVal);
  if (prioVal) params.set("priority", prioVal);
  if (qVal) params.set("q", qVal);
  if (mineOnly) params.set("assigned_to_me", "true");
  if (overdueOnly) params.set("overdue_only", "true");
  const query = params.toString() ? `?${params.toString()}` : "";

  try {
    const rows = await apiFetch(`/complaints${query}`);
    const kpiStrip = $("ops-kpi-strip");
    if (kpiStrip) {
      clearElement(kpiStrip);
      const myCount = state.user ? rows.filter((c) => c.assigned_officer_id === state.user.id).length : 0;
      const openCount = rows.filter((c) => !["RESOLVED", "CLOSED", "REJECTED"].includes(c.status)).length;
      const overdueCount = rows.filter((c) => c.is_overdue).length;
      const escCount = rows.filter((c) => (c.escalation_level || 0) > 0).length;
      [
        ["In Queue", rows.length],
        ["My Assigned", myCount],
        ["Active Open", openCount],
        ["Overdue", overdueCount],
        ["Escalated", escCount],
      ].forEach(([lbl, val]) => {
        const card = makeEl("div", "kpi-card");
        card.appendChild(makeEl("div", "kpi-label", lbl));
        card.appendChild(makeEl("div", "kpi-value", val));
        kpiStrip.appendChild(card);
      });
    }
    const tbody = $("ops-queue-tbody");
    clearElement(tbody);
    rows.forEach((c) => {
      const tr = document.createElement("tr");
      tr.appendChild(makeEl("td", "", c.tracking_number));
      tr.appendChild(makeEl("td", "", c.title));
      tr.appendChild(makeEl("td", "", c.department_name || ""));
      tr.appendChild(makeEl("td", "", c.jurisdiction_name || "Unassigned"));
      tr.appendChild(makeEl("td", "", c.priority));
      tr.appendChild(makeEl("td", "", c.status + (c.is_overdue ? " (OVERDUE)" : "")));
      tr.appendChild(makeEl("td", "", c.sla_due_at ? new Date(c.sla_due_at).toLocaleString() : "-"));
      const tdAct = document.createElement("td");
      const btn = makeEl("button", "btn btn-secondary btn-sm", "Manage");
      btn.type = "button";
      btn.addEventListener("click", () => openOpsComplaintDetail(c.id));
      tdAct.appendChild(btn);
      tr.appendChild(tdAct);
      tbody.appendChild(tr);
    });
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function loadAppeals() {
  try {
    const appeals = await apiFetch("/complaints/appeals");
    const box = $("ops-appeals-list");
    clearElement(box);
    if (!appeals.length) {
      box.appendChild(makeEl("p", "muted small", "No appeals in your scope."));
      return;
    }
    appeals.forEach((a) => {
      const card = makeEl("div", "list-item");
      card.appendChild(makeEl("strong", "", `Appeal ${a.id.slice(0, 8)} — ${a.status}`));
      card.appendChild(makeEl("div", "small", `Complaint ID: ${a.complaint_id}`));
      card.appendChild(makeEl("p", "small", a.reason));
      if (a.status === "SUBMITTED" || a.status === "UNDER_REVIEW") {
        const actions = makeEl("div", "inline-actions");
        const btnUphold = makeEl("button", "btn btn-primary btn-sm", "Uphold & Reopen");
        btnUphold.type = "button";
        btnUphold.addEventListener("click", async () => {
          try {
            await apiFetch(`/complaints/appeals/${a.id}/review`, {
              method: "POST",
              body: JSON.stringify({
                status: "UPHELD",
                decision_notes: "Upheld and reopened after supervisory review.",
                reopen_complaint: true,
              }),
            });
            showBanner("Appeal upheld and complaint reopened.");
            loadAppeals();
            loadOpsQueue();
          } catch (err) {
            showBanner(err.message, true);
          }
        });

        const btnDismiss = makeEl("button", "btn btn-secondary btn-sm", "Dismiss");
        btnDismiss.type = "button";
        btnDismiss.addEventListener("click", async () => {
          try {
            await apiFetch(`/complaints/appeals/${a.id}/review`, {
              method: "POST",
              body: JSON.stringify({
                status: "DISMISSED",
                decision_notes: "Resolution verified; appeal dismissed.",
                reopen_complaint: false,
              }),
            });
            showBanner("Appeal dismissed.");
            loadAppeals();
          } catch (err) {
            showBanner(err.message, true);
          }
        });
        actions.appendChild(btnUphold);
        actions.appendChild(btnDismiss);
        card.appendChild(actions);
      }
      box.appendChild(card);
    });
  } catch (err) {
    showBanner(err.message, true);
  }
}

function renderBarChart(container, entries) {
  clearElement(container);
  const maxVal = Math.max(1, ...entries.map(([, val]) => val));
  entries.forEach(([label, val]) => {
    const row = makeEl("div", "bar-row");
    row.appendChild(makeEl("span", "", label));
    const track = makeEl("div", "bar-track");
    const fill = makeEl("div", "bar-fill");
    fill.style.width = `${Math.round((val / maxVal) * 100)}%`;
    track.appendChild(fill);
    row.appendChild(track);
    row.appendChild(makeEl("strong", "", val));
    container.appendChild(row);
  });
}

function getAnalyticsJurQuery(prefix = "?") {
  const jurId = $("analytics-district-filter")?.value || "";
  return jurId ? `${prefix}jurisdiction_id=${encodeURIComponent(jurId)}` : "";
}

async function loadFeedbackSummary() {
  try {
    const fb = await apiFetch(`/analytics/feedback-summary${getAnalyticsJurQuery("?")}`);
    const dist = fb.rating_distribution || {};
    renderBarChart($("feedback-bars"), [
      ["5 Stars", dist["5"] || 0],
      ["4 Stars", dist["4"] || 0],
      ["3 Stars", dist["3"] || 0],
      ["2 Stars", dist["2"] || 0],
      ["1 Star", dist["1"] || 0],
    ]);
    const list = $("feedback-recent-list");
    clearElement(list);
    const items = fb.recent_feedback || [];
    if (!items.length) {
      list.appendChild(makeEl("p", "muted small", "No citizen ratings submitted yet."));
      return;
    }
    items.slice(0, 5).forEach((item) => {
      const el = makeEl("div", "list-item small");
      el.appendChild(
        makeEl("strong", "", `${item.tracking_number} • ${item.rating} ★ (${item.department_name})`)
      );
      if (item.feedback) el.appendChild(makeEl("div", "", item.feedback));
      list.appendChild(el);
    });
  } catch {
    // Non-fatal
  }
}

async function loadAutomationStatus() {
  try {
    const st = await apiFetch("/sla/automation-status");
    const box = $("sla-automation-summary");
    clearElement(box);
    box.appendChild(
      makeEl(
        "div",
        "list-item small",
        `Auto-Escalate: ${st.auto_escalate_overdue ? "ENABLED" : "DISABLED"} | Worker Interval: ${st.sla_worker_interval_seconds}s | Monitored Open: ${st.open_complaints_monitored}`
      )
    );
    box.appendChild(
      makeEl(
        "div",
        "list-item small",
        `Pending Triggers -> Warnings: ${st.pending_warnings}, Overdue: ${st.pending_overdue_marks}, L1: ${st.pending_l1_escalations}, L2: ${st.pending_l2_escalations}, L3: ${st.pending_l3_escalations}`
      )
    );
    (st.recent_escalations || []).slice(0, 4).forEach((log) => {
      box.appendChild(
        makeEl(
          "div",
          "list-item small muted",
          `[${log.trigger_type}] L${log.from_level}->L${log.to_level}: ${log.reason}`
        )
      );
    });
  } catch {
    // Non-fatal
  }
}

async function loadAnalytics() {
  try {
    const data = await apiFetch(`/analytics/advanced${getAnalyticsJurQuery("?")}`);
    const kpiGrid = $("kpi-cards");
    clearElement(kpiGrid);
    const cards = [
      ["Health Score", `${data.governance_health_score ?? 100}/100`],
      ["Total Grievances", data.total_complaints],
      ["Open", data.open_complaints],
      ["Resolved", data.resolved_complaints],
      ["Overdue", data.overdue_complaints],
      ["SLA Compliance", `${data.sla_compliance_pct}%`],
      ["Escalated", data.escalated_complaints],
    ];
    cards.forEach(([label, val]) => {
      const card = makeEl("div", "kpi-card");
      card.appendChild(makeEl("div", "kpi-label", label));
      card.appendChild(makeEl("div", "kpi-value", val));
      kpiGrid.appendChild(card);
    });

    const aging = data.aging_buckets || {};
    renderBarChart($("aging-bars"), [
      ["Under 24h", aging.under_24h || 0],
      ["1 to 3 Days", aging["1_to_3_days"] || 0],
      ["3 to 7 Days", aging["3_to_7_days"] || 0],
      ["Over 7 Days", aging.over_7_days || 0],
    ]);

    const statusEntries = Object.entries(data.by_status || {});
    renderBarChart(
      $("status-bars"),
      statusEntries.length ? statusEntries : [["No Data", 0]]
    );

    const trendEntries = (data.daily_trend || [])
      .slice(-7)
      .map((d) => [d.date.slice(5), d.submitted]);
    renderBarChart($("trend-bars"), trendEntries.length ? trendEntries : [["No Data", 0]]);

    const mixEntries = [
      ...Object.entries(data.by_channel || {}).map(([k, v]) => [`Channel: ${k}`, v]),
      ...Object.entries(data.by_priority || {}).map(([k, v]) => [`Priority: ${k}`, v]),
    ];
    renderBarChart($("channel-bars"), mixEntries.length ? mixEntries : [["No Data", 0]]);

    const lbBody = $("officer-leaderboard-tbody");
    clearElement(lbBody);
    (data.officer_leaderboard || []).forEach((o) => {
      const tr = document.createElement("tr");
      tr.appendChild(makeEl("td", "", o.officer_name));
      tr.appendChild(makeEl("td", "", o.assigned));
      tr.appendChild(makeEl("td", "", o.resolved));
      tr.appendChild(makeEl("td", "", o.overdue));
      tr.appendChild(
        makeEl("td", "", o.avg_citizen_rating ? `${o.avg_citizen_rating} ★` : "-")
      );
      tr.appendChild(
        makeEl("td", "", `${o.performance_score ?? o.resolution_rate_pct} (${o.grade || "-"})`)
      );
      lbBody.appendChild(tr);
    });

    loadFeedbackSummary();
    loadAutomationStatus();

    const wBody = $("watchlist-tbody");
    clearElement(wBody);
    (data.at_risk_watchlist || []).forEach((w) => {
      const tr = document.createElement("tr");
      tr.appendChild(makeEl("td", "", w.tracking_number));
      tr.appendChild(makeEl("td", "", w.priority));
      tr.appendChild(makeEl("td", "", `L${w.escalation_level}`));
      tr.appendChild(
        makeEl(
          "td",
          "",
          w.sla_remaining_hours !== null && w.sla_remaining_hours !== undefined
            ? `${w.sla_remaining_hours}h`
            : "-"
        )
      );
      const td = document.createElement("td");
      const btn = makeEl("button", "btn btn-secondary btn-sm", "Inspect");
      btn.type = "button";
      btn.addEventListener("click", () => {
        switchView("operations");
        loadOpsQueue();
        openOpsComplaintDetail(w.id);
      });
      td.appendChild(btn);
      tr.appendChild(td);
      wBody.appendChild(tr);
    });

    const dBody = $("dept-perf-tbody");
    clearElement(dBody);
    (data.department_performance || []).forEach((d) => {
      const tr = document.createElement("tr");
      tr.appendChild(makeEl("td", "", d.department_name));
      tr.appendChild(makeEl("td", "", d.total));
      tr.appendChild(makeEl("td", "", d.resolved));
      tr.appendChild(makeEl("td", "", d.overdue));
      tr.appendChild(makeEl("td", "", `${d.resolution_rate_pct}%`));
      dBody.appendChild(tr);
    });

    const jBody = $("jur-perf-tbody");
    clearElement(jBody);
    (data.jurisdiction_breakdown || []).forEach((j) => {
      const tr = document.createElement("tr");
      tr.appendChild(makeEl("td", "", j.jurisdiction_name));
      tr.appendChild(makeEl("td", "", j.level || "-"));
      tr.appendChild(makeEl("td", "", j.total));
      tr.appendChild(makeEl("td", "", j.overdue));
      tr.appendChild(makeEl("td", "", j.resolved));
      jBody.appendChild(tr);
    });
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function loadSessions() {
  if (!state.user) return;
  try {
    const rows = await apiFetch("/auth/sessions");
    const box = $("sessions-list");
    clearElement(box);
    rows.slice(0, 8).forEach((s) => {
      const item = makeEl("div", "list-item");
      item.appendChild(
        makeEl(
          "div",
          "small",
          `IP: ${s.ip_address || "local"} | MFA: ${s.mfa_verified ? "Yes" : "No"} | ${s.is_revoked ? "REVOKED" : "ACTIVE"}`
        )
      );
      if (!s.is_revoked) {
        const btn = makeEl("button", "btn btn-danger btn-sm top-gap", "Revoke Session");
        btn.type = "button";
        btn.addEventListener("click", async () => {
          try {
            await apiFetch(`/auth/sessions/${s.id}`, { method: "DELETE" });
            showBanner("Session revoked.");
            loadSessions();
          } catch (err) {
            showBanner(err.message, true);
          }
        });
        item.appendChild(btn);
      }
      box.appendChild(item);
    });
  } catch {
    // Non-fatal
  }
}

function landingViewForRole(role) {
  if (["GOVERNMENT_OFFICIAL", "SECRETARIAT_OFFICER", "DEPARTMENT_OFFICER"].includes(role)) {
    return "operations";
  }
  if (["DEPARTMENT_HEAD", "DISTRICT_COLLECTOR", "STATE_ADMIN", "STATE_NODAL_OFFICER"].includes(role)) {
    return "analytics";
  }
  if (["AUDITOR", "SUPER_ADMIN"].includes(role)) return "admin";
  return "citizen";
}

function fillLoginForRole(roleName) {
  const match = (state.devRoleCreds || []).find((r) => r.role === roleName);
  if (!match) return;
  if ($("l-role")) $("l-role").value = match.role;
  if ($("l-email")) $("l-email").value = match.email;
  if ($("l-password")) $("l-password").value = match.passcode;
}

async function loadRoleCredentials() {
  const box = $("dev-role-creds-box");
  const btnWrap = $("dev-role-buttons");
  if (!box || !btnWrap) return;
  try {
    const creds = await apiFetch("/auth/role-credentials");
    state.devRoleCreds = Array.isArray(creds) ? creds : [];
    clearElement(btnWrap);
    const parentDetails = box.closest("details");
    if (!state.devRoleCreds.length) {
      box.classList.add("hidden");
      if (parentDetails) parentDetails.classList.add("hidden");
      return;
    }
    if (parentDetails) parentDetails.classList.remove("hidden");
    const allowedPresetRoles = new Set([
      "CITIZEN",
      "GOVERNMENT_OFFICIAL",
      "DEPARTMENT_HEAD",
      "DISTRICT_COLLECTOR",
      "STATE_ADMIN",
      "SUPER_ADMIN",
    ]);
    const presetCreds = state.devRoleCreds.filter((c) => allowedPresetRoles.has(c.role));
    const displayCreds = presetCreds.length ? presetCreds : state.devRoleCreds;
    displayCreds.forEach((c) => {
      const btn = makeEl("button", "btn btn-secondary btn-sm", c.label || c.role);
      btn.type = "button";
      btn.addEventListener("click", () => {
        fillLoginForRole(c.role);
        showBanner(`Loaded credentials for ${c.label || c.role} (${c.email}).`);
      });
      btnWrap.appendChild(btn);
    });
    box.classList.remove("hidden");
  } catch {
    box.classList.add("hidden");
  }
}

function wireEvents() {
  $("c-jur-district").addEventListener("change", () => syncManualJurisdictionCascade("district"));
  $("c-jur-type").addEventListener("change", () => syncManualJurisdictionCascade("type"));
  $("c-jur-local").addEventListener("change", () => syncManualJurisdictionCascade("local"));
  $("c-jur-ward").addEventListener("change", () => syncManualJurisdictionCascade("ward"));
  $("btn-clear-jur").addEventListener("click", () => syncManualJurisdictionCascade("reset"));

  document.querySelectorAll(".auth-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchAuthTab(btn.dataset.authTab));
  });
  if ($("hero-btn-register")) {
    $("hero-btn-register").addEventListener("click", () => {
      switchAuthTab("register");
      if ($("r-name")) $("r-name").focus();
    });
  }
  if ($("hero-btn-otp")) {
    $("hero-btn-otp").addEventListener("click", () => {
      switchAuthTab("otp");
      if ($("auth-otp-target")) $("auth-otp-target").focus();
    });
  }
  if ($("hero-btn-track")) {
    $("hero-btn-track").addEventListener("click", () => {
      switchView("track");
      if ($("t-otp-number")) $("t-otp-number").focus();
    });
  }

  document.querySelectorAll(".website-jump-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetView = btn.dataset.jumpView;
      const targetAuth = btn.dataset.jumpAuth;
      if (targetView) {
        switchView(targetView);
        window.scrollTo({ top: 0, behavior: "smooth" });
        if (targetView === "track" && $("t-otp-number")) $("t-otp-number").focus();
        return;
      }
      if (targetAuth) {
        switchView("auth");
        switchAuthTab(targetAuth);
        window.scrollTo({ top: 0, behavior: "smooth" });
        if (targetAuth === "signin" && $("l-email")) $("l-email").focus();
        if (targetAuth === "otp" && $("auth-otp-target")) $("auth-otp-target").focus();
        if (targetAuth === "register" && $("r-name")) $("r-name").focus();
      }
    });
  });

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchView(btn.dataset.view);
      if (btn.dataset.view === "citizen" && state.user) {
        loadCitizenComplaints();
        loadNotifications();
      }
      if (btn.dataset.view === "map") loadSmartMap();
      if (btn.dataset.view === "operations") loadOpsQueue();
      if (btn.dataset.view === "analytics") loadAnalytics();
      if (btn.dataset.view === "admin") {
        loadAccessProfile();
        loadGovernanceUsers();
        loadSlaPolicies();
        if (hasPerm("audit:read") && $("btn-load-audit")) $("btn-load-audit").click();
      }
    });
  });

  $("lang-select").addEventListener("change", (e) => {
    state.currentLang = e.target.value;
    const dict = I18N[e.target.value] || I18N.en;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.dataset.i18n;
      if (dict[k]) el.textContent = dict[k];
    });
  });

  const runAiAssist = async (promptText) => {
    const msg = (promptText || $("ai-assist-input").value).trim();
    if (msg.length < 3) {
      showBanner("Please enter a question or describe your grievance.", true);
      return;
    }
    try {
      const res = await apiFetch("/complaints/ai-assist", {
        method: "POST",
        body: JSON.stringify({
          message: msg,
          latitude: $("c-lat").value ? Number($("c-lat").value) : null,
          longitude: $("c-lon").value ? Number($("c-lon").value) : null,
          jurisdiction_id: $("c-jurisdiction").value || null,
          language: state.currentLang || "en",
        }),
      });
      const out = $("ai-assist-output");
      clearElement(out);
      out.classList.remove("hidden");
      out.appendChild(makeEl("strong", "", res.reply));
      if (res.checklist && res.checklist.length) {
        const ul = makeEl("ul", "timeline-list top-gap");
        res.checklist.forEach((item) => ul.appendChild(makeEl("li", "small", item)));
        out.appendChild(ul);
      }
      if (res.draft_title && res.suggested_category_id) {
        const fillBtn = makeEl("button", "btn btn-primary btn-sm top-gap", "Auto-Fill Grievance Form");
        fillBtn.type = "button";
        fillBtn.addEventListener("click", () => {
          $("c-title").value = res.draft_title;
          $("c-desc").value = res.draft_description || msg;
          $("c-category").value = res.suggested_category_id;
          $("c-priority").value = res.suggested_priority;
          showBanner("AI draft applied to the grievance form.");
        });
        out.appendChild(fillBtn);
      }
      if ($("voice-tts-toggle").checked && window.speechSynthesis && res.spoken_summary) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(res.spoken_summary);
        utter.lang = state.currentLang === "te" ? "te-IN" : "en-IN";
        window.speechSynthesis.speak(utter);
      }
    } catch (err) {
      showBanner(err.message, true);
    }
  };

  $("btn-voice-assist").addEventListener("click", () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      showBanner("Browser Speech Recognition not supported; please type your query.", true);
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = state.currentLang === "te" ? "te-IN" : "en-IN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      showBanner("Listening... please speak your grievance or question.");
      rec.onresult = (ev) => {
        const spokenText = ev.results[0][0].transcript;
        $("ai-assist-input").value = spokenText;
        runAiAssist(spokenText);
      };
      rec.onerror = (ev) => {
        const reasonMap = {
          "not-allowed": "Microphone permission denied or blocked in this browser. Allow mic access or type your query.",
          "service-not-allowed": "Speech service is not permitted in this browser. Please type your query.",
          "audio-capture": "No microphone device detected. Please type your query.",
          "no-speech": "No speech detected. Please speak clearly or type your query.",
        };
        showBanner(reasonMap[ev.error] || `Voice capture error: ${ev.error || "unavailable"}`, true);
      };
      rec.start();
    } catch (err) {
      showBanner(`Unable to start voice capture: ${err.message || "please type your query"}`, true);
    }
  });

  $("btn-ai-assist").addEventListener("click", () => runAiAssist());
  document.querySelectorAll(".ai-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      $("ai-assist-input").value = chip.dataset.prompt;
      runAiAssist(chip.dataset.prompt);
    });
  });

  document.querySelectorAll(".notif-cat-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.notifCategory = btn.dataset.cat || "";
      document.querySelectorAll(".notif-cat-btn").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      loadNotifications();
    });
  });

  $("btn-clear-cat-notif").addEventListener("click", async () => {
    if (!state.notifCategory) return;
    try {
      await apiFetch(`/notifications/mark-category-read?category=${encodeURIComponent(state.notifCategory)}`, {
        method: "POST",
      });
      loadNotifications();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-refresh-map").addEventListener("click", loadSmartMap);
  $("map-level-filter").addEventListener("change", loadSmartMap);
  $("btn-use-map-coords").addEventListener("click", () => {
    if (!state.pickedMapCoords) return;
    $("c-lat").value = state.pickedMapCoords.lat;
    $("c-lon").value = state.pickedMapCoords.lon;
    switchView("citizen");
    showBanner(`Applied coordinates (${state.pickedMapCoords.lat}, ${state.pickedMapCoords.lon}) to grievance form.`);
  });

  $("btn-ai-triage").addEventListener("click", async () => {
    const title = $("c-title").value.trim();
    const description = $("c-desc").value.trim();
    if (title.length < 3 || description.length < 5) {
      showBanner("Enter a title and brief description first for AI triage.", true);
      return;
    }
    try {
      const res = await apiFetch("/complaints/triage-preview", {
        method: "POST",
        body: JSON.stringify({
          title,
          description,
          latitude: $("c-lat").value ? Number($("c-lat").value) : null,
          longitude: $("c-lon").value ? Number($("c-lon").value) : null,
          jurisdiction_id: $("c-jurisdiction").value || null,
        }),
      });
      const box = $("ai-triage-result");
      clearElement(box);
      box.classList.remove("hidden");

      const pct = Math.round((res.confidence || 0) * 100);
      box.appendChild(
        makeEl(
          "strong",
          "",
          `AI Suggestion: ${res.suggested_category_name || "General"} (${res.suggested_department_name || "Department"}) • Priority: ${res.suggested_priority} (${pct}% match)`
        )
      );
      box.appendChild(makeEl("div", "small muted", res.urgency_reason));
      if (res.matched_keywords && res.matched_keywords.length) {
        box.appendChild(makeEl("div", "small", `Keywords: ${res.matched_keywords.join(", ")}`));
      }

      if (res.suggested_category_id) {
        const applyBtn = makeEl("button", "btn btn-primary btn-sm top-gap", "Apply Category & Priority");
        applyBtn.type = "button";
        applyBtn.addEventListener("click", () => {
          $("c-category").value = res.suggested_category_id;
          $("c-priority").value = res.suggested_priority;
          showBanner("AI suggested category and priority applied.");
        });
        box.appendChild(applyBtn);
      }

      if (res.potential_duplicates && res.potential_duplicates.length) {
        box.appendChild(makeEl("div", "small top-gap", "Potential Similar / Nearby Grievances:"));
        const ul = makeEl("ul", "timeline-list");
        res.potential_duplicates.forEach((d) => {
          const dist = d.distance_km !== null && d.distance_km !== undefined ? `, ${d.distance_km} km away` : "";
          ul.appendChild(
            makeEl(
              "li",
              "small",
              `${d.tracking_number} (${d.status}) — ${d.title} [${Math.round(d.similarity_score * 100)}% match${dist}]`
            )
          );
        });
        box.appendChild(ul);
      }
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  function updateMapLink(lat, lon) {
    const mapLink = $("btn-open-map");
    if (!mapLink) return;
    if (lat && lon) {
      mapLink.href = `https://www.google.com/maps?q=${encodeURIComponent(lat)},${encodeURIComponent(lon)}`;
      mapLink.classList.remove("hidden");
    } else {
      mapLink.href = "#";
      mapLink.classList.add("hidden");
    }
  }

  async function lookupGisFromCoordinates(lat, lon) {
    if (!lat || !lon) {
      showBanner("Enter latitude and longitude first", true);
      return;
    }
    updateMapLink(lat, lon);
    try {
      const res = await apiFetch(`/gis/lookup?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`);
      $("gis-preview-result").textContent = res.matched
        ? `Matched (${res.method}): ${res.jurisdiction.name} [${res.jurisdiction.level}]`
        : "No matching boundary polygon found for those coordinates.";
      if (res.matched && res.jurisdiction && $("c-jurisdiction")) {
        $("c-jurisdiction").value = res.jurisdiction.id;
      }
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  $("c-lat").addEventListener("input", () => updateMapLink($("c-lat").value, $("c-lon").value));
  $("c-lon").addEventListener("input", () => updateMapLink($("c-lat").value, $("c-lon").value));

  $("btn-detect-gps").addEventListener("click", () => {
    if (!navigator.geolocation) {
      showBanner("Geolocation not supported by browser; use GIS Smart Map or Select Jurisdiction Manually.", true);
      return;
    }
    showBanner("Detecting device GPS location...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = pos.coords.latitude.toFixed(6);
        const lon = pos.coords.longitude.toFixed(6);
        $("c-lat").value = lat;
        $("c-lon").value = lon;
        showBanner("GPS coordinates captured.");
        lookupGisFromCoordinates(lat, lon);
      },
      (err) => {
        const codeReasons = {
          1: "Location permission denied by browser.",
          2: "Device GPS position is unavailable.",
          3: "Location request timed out.",
        };
        const detail = (err && err.message) || codeReasons[err?.code] || "Location access blocked or unavailable.";
        showBanner(`${detail} You can pick coordinates on GIS Smart Map or Select Jurisdiction Manually below.`, true);
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 60000 }
    );
  });

  $("btn-gis-preview").addEventListener("click", () => {
    lookupGisFromCoordinates($("c-lat").value, $("c-lon").value);
  });

  const imgInput = $("c-images");
  if (imgInput) {
    imgInput.addEventListener("change", () => {
      const box = $("c-image-previews");
      if (!box) return;
      clearElement(box);
      const files = Array.from(imgInput.files || []);
      if (files.length > 5) {
        showBanner("Maximum 5 files allowed when raising a ticket.", true);
      }
      files.slice(0, 5).forEach((f) => {
        const chip = makeEl("div", "list-item small");
        chip.appendChild(makeEl("div", "", `${f.name} (${Math.max(1, Math.round(f.size / 1024))} KB)`));
        if ((f.type || "").startsWith("image/")) {
          const reader = new FileReader();
          reader.onload = () => {
            const thumb = document.createElement("img");
            thumb.src = String(reader.result || "");
            thumb.alt = f.name;
            thumb.style.width = "72px";
            thumb.style.height = "54px";
            thumb.style.objectFit = "cover";
            thumb.style.borderRadius = "4px";
            thumb.style.marginTop = "4px";
            chip.appendChild(thumb);
          };
          reader.readAsDataURL(f);
        }
        box.appendChild(chip);
      });
    });
  }

  $("complaint-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const catVal = $("c-category").value;
    const payload = {
      category_id: catVal === "AUTO" || !catVal ? null : catVal,
      priority: $("c-priority").value || null,
      title: $("c-title").value,
      description: $("c-desc").value,
      latitude: $("c-lat").value ? Number($("c-lat").value) : null,
      longitude: $("c-lon").value ? Number($("c-lon").value) : null,
      jurisdiction_id: $("c-jurisdiction").value || null,
      address_text: $("c-address").value || null,
      is_anonymous: $("c-anon").checked,
    };
    if (!state.user) {
      payload.citizen_name = $("c-name").value;
      payload.citizen_phone = $("c-phone").value;
      payload.citizen_email = $("c-email").value || null;
    } else if (!state.user.phone && $("c-phone").value.trim()) {
      payload.citizen_phone = $("c-phone").value.trim();
    }
    const selectedFiles = Array.from(($("c-images") && $("c-images").files) || []);
    if (selectedFiles.length > 5) {
      showBanner("Maximum 5 image/evidence files allowed per ticket.", true);
      return;
    }
    try {
      let res;
      if (selectedFiles.length > 0) {
        const fd = new FormData();
        fd.append("payload_json", JSON.stringify(payload));
        selectedFiles.forEach((f) => fd.append("files", f));
        res = await apiFetch("/complaints/with-images", {
          method: "POST",
          body: fd,
        });
      } else {
        res = await apiFetch("/complaints", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      }
      const box = $("complaint-receipt");
      clearElement(box);
      box.classList.remove("hidden");
      box.appendChild(makeEl("strong", "", `Registered! Tracking Number: ${res.complaint.tracking_number}`));
      box.appendChild(makeEl("p", "small", `Dept: ${res.complaint.department_name || ""} | Jurisdiction: ${res.complaint.jurisdiction_name || "AP"} | Expected Resolution: ${res.complaint.sla_due_at ? new Date(res.complaint.sla_due_at).toLocaleString() : "TBD"}`));
      if (res.uploaded_evidence_count > 0) {
        box.appendChild(makeEl("p", "small", `Attached Photos/Evidence: ${res.uploaded_evidence_count} file(s) scanned clean.`));
      }
      box.appendChild(makeEl("p", "small", `Secure Claim Token (save now, shown once): ${res.claim_token}`));
      const pdfBtn = makeEl("button", "btn btn-secondary btn-sm top-gap", t("btnDownloadPdf", "Download PDF Receipt"));
      pdfBtn.type = "button";
      const savedTn = res.complaint.tracking_number;
      const savedToken = res.claim_token;
      pdfBtn.addEventListener("click", async () => {
        try {
          await downloadProtectedPdf(
            "/tracking/acknowledgement.pdf",
            `CivicPulse-Ack-${savedTn}.pdf`,
            { tracking_number: savedTn, claim_token: savedToken }
          );
        } catch (err) {
          showBanner(err.message, true);
        }
      });
      box.appendChild(pdfBtn);
      $("complaint-form").reset();
      if ($("c-image-previews")) clearElement($("c-image-previews"));
      syncManualJurisdictionCascade("reset");
      $("ai-triage-result").classList.add("hidden");
      showBanner(`Grievance ${res.complaint.tracking_number} submitted.`);
      loadPublicTransparency();
      if (state.user) loadCitizenComplaints();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-download-cit-pdf").addEventListener("click", async () => {
    const cid = state.selectedCitizenComplaintId;
    if (!cid) return;
    try {
      await downloadProtectedPdf(`/complaints/${cid}/acknowledgement.pdf`, `CivicPulse-Ack-${cid}.pdf`);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-close-cit-detail").addEventListener("click", () => {
    $("citizen-detail-panel").classList.add("hidden");
    state.selectedCitizenComplaintId = null;
  });

  $("cit-evidence-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const cid = state.selectedCitizenComplaintId;
    const fileInput = $("cit-evidence-file");
    if (!cid || !fileInput.files.length) return;
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    try {
      await apiFetch(`/evidence/complaints/${cid}/upload`, { method: "POST", body: fd });
      fileInput.value = "";
      showBanner("Evidence uploaded and scanned clean.");
      openCitizenComplaintDetail(cid);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("cit-comment-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const cid = state.selectedCitizenComplaintId;
    if (!cid) return;
    try {
      await apiFetch(`/complaints/${cid}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: $("cit-comment-body").value, is_internal: false }),
      });
      $("cit-comment-body").value = "";
      openCitizenComplaintDetail(cid);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("cit-feedback-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const cid = state.selectedCitizenComplaintId;
    if (!cid) return;
    try {
      await apiFetch(`/complaints/${cid}/feedback`, {
        method: "POST",
        body: JSON.stringify({
          rating: Number($("cit-rating").value),
          feedback: $("cit-feedback-text").value || null,
        }),
      });
      showBanner("Thank you! Resolution feedback saved.");
      openCitizenComplaintDetail(cid);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("cit-reopen-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const cid = state.selectedCitizenComplaintId;
    if (!cid) return;
    try {
      await apiFetch(`/complaints/${cid}/reopen`, {
        method: "POST",
        body: JSON.stringify({ reason: $("cit-reopen-reason").value }),
      });
      $("cit-reopen-reason").value = "";
      showBanner("Grievance reopened and reassigned for fresh review.");
      openCitizenComplaintDetail(cid);
      loadCitizenComplaints();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("cit-appeal-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const cid = state.selectedCitizenComplaintId;
    if (!cid) return;
    try {
      await apiFetch(`/complaints/${cid}/appeals`, {
        method: "POST",
        body: JSON.stringify({ reason: $("cit-appeal-reason").value }),
      });
      $("cit-appeal-reason").value = "";
      showBanner("Appeal submitted for supervisory review.");
      openCitizenComplaintDetail(cid);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-refresh-notifications").addEventListener("click", async () => {
    await loadNotifications();
    const drawer = $("global-notifications-drawer");
    if (drawer) {
      drawer.classList.toggle("hidden");
    }
  });
  $("btn-close-global-notif")?.addEventListener("click", () => {
    $("global-notifications-drawer")?.classList.add("hidden");
  });
  const markAllNotificationsRead = async () => {
    try {
      await apiFetch("/notifications/read-all", { method: "POST" });
      await loadNotifications();
    } catch (err) {
      showBanner(err.message, true);
    }
  };
  $("btn-mark-all-read").addEventListener("click", markAllNotificationsRead);
  $("btn-global-mark-all-read")?.addEventListener("click", markAllNotificationsRead);

  const setAlertText = (el, msg) => {
    if (!el) return;
    if (!msg) {
      el.classList.add("hidden");
      el.textContent = "";
    } else {
      el.classList.remove("hidden");
      el.textContent = msg;
    }
  };

  const showOtpError = (msg) => setAlertText($("otp-error-msg"), msg);

  const startOtpCountdown = (timerKey, statusBox, resendBtn, targetLabel, meta) => {
    if (state[timerKey]) {
      clearInterval(state[timerKey]);
      state[timerKey] = null;
    }
    if (!statusBox || !resendBtn) return;
    const expiresAtMs = Date.now() + (meta.expires_in_seconds || 600) * 1000;
    const cooldownMs = Date.now() + (meta.resend_cooldown_seconds || 30) * 1000;

    const tick = () => {
      const remExp = Math.max(0, Math.ceil((expiresAtMs - Date.now()) / 1000));
      const remCd = Math.max(0, Math.ceil((cooldownMs - Date.now()) / 1000));
      const mins = String(Math.floor(remExp / 60)).padStart(2, "0");
      const secs = String(remExp % 60).padStart(2, "0");
      clearElement(statusBox);
      statusBox.classList.remove("hidden");
      statusBox.appendChild(
        makeEl(
          "div",
          "small",
          remExp > 0
            ? `OTP sent to ${targetLabel} • Expires in ${mins}:${secs} (Max ${meta.max_attempts} attempts)`
            : "OTP has expired. Click Resend OTP to request a fresh code."
        )
      );
      if (meta.sandbox_otp && remExp > 0) {
        statusBox.appendChild(
          makeEl("div", "small muted", `Sandbox Dev OTP Preview: ${meta.sandbox_otp}`)
        );
      }
      if (remCd > 0) {
        resendBtn.disabled = true;
        resendBtn.textContent = `${t("btnResendOtp", "Resend OTP")} (${remCd}s)`;
      } else {
        resendBtn.disabled = false;
        resendBtn.textContent = t("btnResendOtp", "Resend OTP");
      }
      if (remExp <= 0 && remCd <= 0 && state[timerKey]) {
        clearInterval(state[timerKey]);
        state[timerKey] = null;
      }
    };
    tick();
    state[timerKey] = setInterval(tick, 1000);
  };

  const renderOtpStatus = (meta) =>
    startOtpCountdown(
      "otpIntervalId",
      $("otp-status-box"),
      $("btn-resend-tracking-otp"),
      meta.masked_phone,
      meta
    );

  const sendCitizenPhoneOtp = async (isResend = false) => {
    const errEl = $("citizen-phone-otp-error");
    setAlertText(errEl, "");
    const phone = ($("c-phone")?.value || "").trim();
    if (!phone || !/^\+?[0-9]{10,15}$/.test(phone.replace(/[\s\-()]+/g, ""))) {
      setAlertText(errEl, "Enter a valid 10-to-15 digit mobile number first.");
      $("citizen-phone-otp-box")?.classList.remove("hidden");
      return;
    }
    try {
      const res = await apiFetch("/auth/otp/send", {
        method: "POST",
        body: JSON.stringify({ target: phone, purpose: "ticket_verify", channel: "sms", resend: isResend }),
      });
      $("citizen-phone-otp-box")?.classList.remove("hidden");
      $("citizen-otp-verified-badge")?.classList.add("hidden");
      startOtpCountdown(
        "citizenOtpIntervalId",
        $("citizen-phone-otp-status"),
        $("btn-citizen-resend-otp"),
        res.target_masked,
        res
      );
      showBanner(res.message);
    } catch (err) {
      $("citizen-phone-otp-box")?.classList.remove("hidden");
      setAlertText(errEl, err.message);
      showBanner(err.message, true);
    }
  };

  $("btn-citizen-send-otp")?.addEventListener("click", () => sendCitizenPhoneOtp(false));
  $("btn-citizen-resend-otp")?.addEventListener("click", () => sendCitizenPhoneOtp(true));
  $("btn-citizen-verify-otp")?.addEventListener("click", async () => {
    const errEl = $("citizen-phone-otp-error");
    setAlertText(errEl, "");
    const phone = ($("c-phone")?.value || "").trim();
    const otp = ($("c-phone-otp-code")?.value || "").trim();
    if (!/^[0-9]{6}$/.test(otp)) {
      setAlertText(errEl, "OTP must be a valid 6-digit numeric code.");
      return;
    }
    try {
      const res = await apiFetch("/auth/otp/verify", {
        method: "POST",
        body: JSON.stringify({ target: phone, otp, purpose: "ticket_verify" }),
      });
      $("citizen-otp-verified-badge")?.classList.remove("hidden");
      $("citizen-phone-otp-box")?.classList.add("hidden");
      if (state.citizenOtpIntervalId) {
        clearInterval(state.citizenOtpIntervalId);
        state.citizenOtpIntervalId = null;
      }
      showBanner(res.message);
    } catch (err) {
      setAlertText(errEl, err.message);
      showBanner(err.message, true);
    }
  });

  const requestOrResendOtp = async (isResend = false) => {
    showOtpError("");
    const tn = $("t-otp-number").value.trim().toUpperCase();
    const last4 = $("t-otp-last4").value.trim();
    if (!tn || tn.length < 6) {
      showOtpError("Enter a valid Tracking Number (e.g., AP-CP-2026-XXXXXX).");
      return;
    }
    if (!/^[0-9]{4}$/.test(last4)) {
      showOtpError("Enter exact 4 digits of your registered mobile number.");
      return;
    }
    try {
      const endpoint = isResend ? "/tracking/otp/resend" : "/tracking/otp/request";
      const res = await apiFetch(endpoint, {
        method: "POST",
        body: JSON.stringify({ tracking_number: tn, phone_last4: last4 }),
      });
      renderOtpStatus(res);
      showBanner(res.message);
    } catch (err) {
      showOtpError(err.message);
      showBanner(err.message, true);
    }
  };

  $("track-otp-req-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await requestOrResendOtp(false);
  });

  $("btn-resend-tracking-otp").addEventListener("click", async () => {
    await requestOrResendOtp(true);
  });

  $("track-otp-verify-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    showOtpError("");
    const tn = $("t-otp-number").value.trim().toUpperCase();
    const otpCode = $("t-otp-code").value.trim();
    if (!/^[0-9]{6}$/.test(otpCode)) {
      showOtpError("OTP must be a valid 6-digit numeric code.");
      return;
    }
    try {
      const res = await apiFetch("/tracking/otp/verify", {
        method: "POST",
        body: JSON.stringify({ tracking_number: tn, otp: otpCode }),
      });
      renderTrackingResult(res);
    } catch (err) {
      showOtpError(err.message);
      showBanner(err.message, true);
    }
  });

  $("track-claim-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/tracking/claim", {
        method: "POST",
        body: JSON.stringify({
          tracking_number: $("t-claim-number").value,
          claim_token: $("t-claim-token").value,
        }),
      });
      renderTrackingResult(res);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  if ($("l-role")) {
    $("l-role").addEventListener("change", (e) => {
      if (e.target.value) fillLoginForRole(e.target.value);
    });
  }

  const completeClientLogin = (res, bannerPrefix = "Welcome back") => {
    if (res.mfa_required) {
      state.mfaChallengeToken = res.mfa_challenge_token;
      $("mfa-challenge-form").classList.remove("hidden");
      showBanner("MFA verification code required to complete login.");
      return false;
    }
    saveSession(res);
    showBanner(`${bannerPrefix}, ${res.user.full_name} (${res.user.role})`);
    const targetView = landingViewForRole(res.user.role);
    switchView(targetView);
    if (targetView === "operations") loadOpsQueue();
    if (targetView === "analytics") loadAnalytics();
    if (targetView === "admin") {
      loadAccessProfile();
      loadGovernanceUsers();
      loadSlaPolicies();
    }
    return true;
  };

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: $("l-email").value,
          password: $("l-password").value,
          expected_role: $("l-role")?.value || null,
          totp_code: $("l-totp").value || null,
        }),
      });
      completeClientLogin(res, "Welcome back");
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  const sendAuthOtp = async (isResend = false) => {
    setAlertText($("auth-otp-error-msg"), "");
    const target = ($("auth-otp-target")?.value || "").trim();
    const purpose = $("auth-otp-purpose")?.value || "login";
    if (!target || target.length < 5) {
      setAlertText($("auth-otp-error-msg"), "Enter a valid mobile number or email address.");
      return;
    }
    try {
      const res = await apiFetch("/auth/otp/send", {
        method: "POST",
        body: JSON.stringify({ target, purpose, resend: isResend }),
      });
      startOtpCountdown(
        "authOtpIntervalId",
        $("auth-otp-status-box"),
        $("btn-auth-otp-resend"),
        res.target_masked,
        res
      );
      showBanner(res.message);
    } catch (err) {
      setAlertText($("auth-otp-error-msg"), err.message);
      showBanner(err.message, true);
    }
  };

  $("auth-otp-send-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await sendAuthOtp(false);
  });

  $("btn-auth-otp-resend")?.addEventListener("click", async () => {
    await sendAuthOtp(true);
  });

  $("auth-otp-verify-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    setAlertText($("auth-otp-error-msg"), "");
    const target = ($("auth-otp-target")?.value || "").trim();
    const purpose = $("auth-otp-purpose")?.value || "login";
    const otp = ($("auth-otp-code")?.value || "").trim();
    if (!target || target.length < 5) {
      setAlertText($("auth-otp-error-msg"), "Enter a valid mobile number or email address.");
      return;
    }
    if (!/^[0-9]{6}$/.test(otp)) {
      setAlertText($("auth-otp-error-msg"), "OTP must be a valid 6-digit numeric code.");
      return;
    }
    try {
      const res = await apiFetch("/auth/otp/verify", {
        method: "POST",
        body: JSON.stringify({ target, otp, purpose, expected_role: $("l-role")?.value || null }),
      });
      if (state.authOtpIntervalId) {
        clearInterval(state.authOtpIntervalId);
        state.authOtpIntervalId = null;
      }
      $("auth-otp-code").value = "";
      if (res.token_response) {
        completeClientLogin(res.token_response, "OTP verified. Welcome");
      } else {
        showBanner(res.message);
      }
    } catch (err) {
      setAlertText($("auth-otp-error-msg"), err.message);
      showBanner(err.message, true);
    }
  });

  $("mfa-challenge-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/auth/mfa/verify", {
        method: "POST",
        body: JSON.stringify({
          challenge_token: state.mfaChallengeToken,
          code: $("mfa-challenge-code").value,
        }),
      });
      $("mfa-challenge-form").classList.add("hidden");
      completeClientLogin(res, "MFA verified. Welcome");
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const regPhone = ($("r-phone").value || "").trim();
    try {
      await apiFetch("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: $("r-name").value,
          email: $("r-email").value,
          phone: regPhone,
          password: $("r-password").value,
        }),
      });
      if ($("auth-otp-target") && $("auth-otp-purpose")) {
        $("auth-otp-purpose").value = "phone_verify";
        $("auth-otp-target").value = regPhone;
        await sendAuthOtp(false);
        switchAuthTab("otp");
      }
      showBanner("Account created! Verification OTP sent to your phone — enter OTP below to verify.");
      $("register-form").reset();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-mfa-enroll").addEventListener("click", async () => {
    try {
      const res = await apiFetch("/auth/mfa/enroll", { method: "POST" });
      const out = $("mfa-enroll-output");
      out.textContent = `Secret: ${res.secret}\nURI: ${res.provisioning_uri}\nBackup Codes:\n${res.backup_codes.join("\n")}`;
      out.classList.remove("hidden");
      $("mfa-confirm-form").classList.remove("hidden");
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("mfa-confirm-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/auth/mfa/confirm", {
        method: "POST",
        body: JSON.stringify({ code: $("mfa-confirm-code").value }),
      });
      showBanner("MFA enabled on your account.");
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("change-password-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/auth/password/change", {
        method: "POST",
        body: JSON.stringify({
          current_password: $("cp-current").value,
          new_password: $("cp-new").value,
        }),
      });
      $("change-password-form").reset();
      showBanner("Password updated successfully.");
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-load-sessions").addEventListener("click", loadSessions);

  $("btn-logout").addEventListener("click", async () => {
    try {
      await apiFetch("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: state.refreshToken }),
      });
    } catch {
      // Ignore error on logout
    }
    clearSession();
    showBanner("Signed out safely.");
    switchAuthTab("signin");
    switchView("auth");
  });

  $("btn-load-ops-queue").addEventListener("click", loadOpsQueue);
  if ($("ops-filter-mine")) {
    $("ops-filter-mine").addEventListener("change", loadOpsQueue);
  }
  if ($("ops-filter-status")) {
    $("ops-filter-status").addEventListener("change", loadOpsQueue);
  }
  if ($("ops-filter-priority")) {
    $("ops-filter-priority").addEventListener("change", loadOpsQueue);
  }
  if ($("ops-filter-overdue")) {
    $("ops-filter-overdue").addEventListener("change", loadOpsQueue);
  }
  if ($("ops-search-q")) {
    let opsSearchTimer = null;
    $("ops-search-q").addEventListener("input", () => {
      clearTimeout(opsSearchTimer);
      opsSearchTimer = setTimeout(loadOpsQueue, 250);
    });
    $("ops-search-q").addEventListener("search", loadOpsQueue);
  }
  $("btn-load-appeals").addEventListener("click", loadAppeals);

  $("ops-status-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedComplaintId) return;
    const statusVal = $("ops-new-status").value;
    const remarks = $("ops-remarks").value;
    try {
      await apiFetch(`/complaints/${state.selectedComplaintId}/status`, {
        method: "PATCH",
        body: JSON.stringify({
          status: statusVal,
          remarks,
          resolution_summary: statusVal === "RESOLVED" ? remarks : null,
        }),
      });
      showBanner("Grievance status updated.");
      loadOpsQueue();
      openOpsComplaintDetail(state.selectedComplaintId);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("ops-escalate-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedComplaintId) return;
    try {
      await apiFetch(`/complaints/${state.selectedComplaintId}/escalate`, {
        method: "POST",
        body: JSON.stringify({ reason: $("ops-escalate-reason").value }),
      });
      $("ops-escalate-reason").value = "";
      showBanner("Grievance escalated.");
      loadOpsQueue();
      openOpsComplaintDetail(state.selectedComplaintId);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  if ($("ops-assign-role")) {
    $("ops-assign-role").addEventListener("change", renderAssignableStaffByRole);
  }

  $("ops-assign-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedComplaintId) return;
    if (!$("ops-assign-officer").value) {
      showBanner("Select an active staff member for the chosen role.", true);
      return;
    }
    try {
      await apiFetch(`/complaints/${state.selectedComplaintId}/assign`, {
        method: "POST",
        body: JSON.stringify({
          officer_id: $("ops-assign-officer").value,
          target_role: $("ops-assign-role")?.value || null,
          reason: $("ops-assign-reason").value,
        }),
      });
      $("ops-assign-reason").value = "";
      showBanner("Officer assigned.");
      loadOpsQueue();
      openOpsComplaintDetail(state.selectedComplaintId);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("ops-transfer-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedComplaintId) return;
    try {
      await apiFetch(`/complaints/${state.selectedComplaintId}/transfer-department`, {
        method: "POST",
        body: JSON.stringify({
          department_id: $("ops-transfer-dept").value,
          reason: $("ops-transfer-reason").value,
        }),
      });
      $("ops-transfer-reason").value = "";
      showBanner("Grievance transferred to target department.");
      loadOpsQueue();
      openOpsComplaintDetail(state.selectedComplaintId);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-load-users").addEventListener("click", loadGovernanceUsers);
  if ($("admin-user-search")) $("admin-user-search").addEventListener("input", renderGovernanceUsers);
  if ($("admin-user-role-filter")) $("admin-user-role-filter").addEventListener("change", renderGovernanceUsers);

  document.querySelectorAll(".admin-tab-btn").forEach((tabBtn) => {
    tabBtn.addEventListener("click", () => {
      const target = tabBtn.dataset.adminTab;
      document.querySelectorAll(".admin-tab-btn").forEach((b) => {
        const active = b.dataset.adminTab === target;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
      });
      document.querySelectorAll(".admin-pane").forEach((pane) => {
        pane.classList.toggle("hidden", pane.id !== `admin-pane-${target}`);
      });
      if (target === "audit" && hasPerm("audit:read") && $("btn-load-audit")) {
        $("btn-load-audit").click();
      }
    });
  });
  if ($("uo-jur-level")) {
    $("uo-jur-level").addEventListener("change", populateAdminJurisdictionDropdown);
  }
  $("btn-load-sla-policies").addEventListener("click", loadSlaPolicies);

  const genPassBtn = $("btn-gen-uo-pass");
  if (genPassBtn) {
    genPassBtn.addEventListener("click", () => {
      const suffix = Math.floor(10 + Math.random() * 89);
      const pw = `CivicPulse@${suffix}Ap!`;
      if ($("uo-password")) $("uo-password").value = pw;
      showBanner(`Generated password: ${pw}`);
    });
  }

  $("create-officer-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/users/officials", {
        method: "POST",
        body: JSON.stringify({
          full_name: $("uo-name").value,
          email: $("uo-email").value,
          phone: $("uo-phone").value || null,
          role: $("uo-role").value,
          department_id: $("uo-dept").value || null,
          jurisdiction_id: $("uo-jur").value || null,
          password: $("uo-password").value,
        }),
      });
      $("create-officer-form").reset();
      showBanner("Subordinate official account provisioned.");
      loadGovernanceUsers();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("create-sla-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const resH = Number($("sla-res-h").value);
      await apiFetch("/sla/policies", {
        method: "POST",
        body: JSON.stringify({
          name: $("sla-name").value,
          priority: $("sla-priority").value,
          acknowledgement_hours: Number($("sla-ack-h").value),
          resolution_hours: resH,
          escalation_l1_hours: Math.max(1, Math.round(resH * 0.5)),
          escalation_l2_hours: resH,
          escalation_l3_hours: Math.round(resH * 1.5),
        }),
      });
      $("create-sla-form").reset();
      showBanner("SLA policy saved.");
      loadSlaPolicies();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("ops-comment-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedComplaintId) return;
    try {
      await apiFetch(`/complaints/${state.selectedComplaintId}/comments`, {
        method: "POST",
        body: JSON.stringify({
          body: $("ops-comment-body").value,
          is_internal: $("ops-comment-internal").checked,
        }),
      });
      $("ops-comment-body").value = "";
      openOpsComplaintDetail(state.selectedComplaintId);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-load-analytics").addEventListener("click", loadAnalytics);
  if ($("analytics-district-filter")) {
    $("analytics-district-filter").addEventListener("change", loadAnalytics);
  }
  $("btn-refresh-automation").addEventListener("click", loadAutomationStatus);

  $("btn-live-report-html").addEventListener("click", async () => {
    const popup = window.open("", "_blank");
    try {
      const htmlText = await apiFetch(`/analytics/live-report?format=html${getAnalyticsJurQuery("&")}`);
      const blob = new Blob([htmlText], { type: "text/html;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      if (popup && !popup.closed) {
        popup.location.replace(url);
      } else {
        const dl = document.createElement("a");
        dl.href = url;
        dl.download = "civicpulse_ap_live_report.html";
        dl.click();
      }
      const box = $("live-report-preview");
      if (box) {
        clearElement(box);
        box.classList.remove("hidden");
        box.appendChild(makeEl("strong", "", "Printable HTML Report Ready"));
        box.appendChild(
          makeEl(
            "p",
            "small muted",
            "Download or open the formatted Andhra Pradesh live governance HTML report below."
          )
        );
        const actions = makeEl("div", "inline-actions top-gap");
        const downloadLink = makeEl("a", "btn btn-primary btn-sm", "Download HTML Report");
        downloadLink.href = url;
        downloadLink.download = "civicpulse_ap_live_report.html";
        actions.appendChild(downloadLink);
        const openLink = makeEl("a", "btn btn-secondary btn-sm", "Open in New Tab");
        openLink.href = url;
        openLink.target = "_blank";
        openLink.rel = "noopener noreferrer";
        actions.appendChild(openLink);
        box.appendChild(actions);
      }
      showBanner("Live HTML Government Report generated.");
    } catch (err) {
      if (popup && !popup.closed) popup.close();
      showBanner(err.message, true);
    }
  });

  $("btn-live-report-json").addEventListener("click", async () => {
    try {
      const rep = await apiFetch(`/analytics/live-report?format=json${getAnalyticsJurQuery("&")}`);
      const box = $("live-report-preview");
      clearElement(box);
      box.classList.remove("hidden");
      box.appendChild(makeEl("strong", "", rep.report_title));
      box.appendChild(
        makeEl(
          "div",
          "small muted",
          `Generated: ${new Date(rep.generated_at).toLocaleString()} | By: ${rep.generated_by} (${rep.generated_by_role}) | Scope: ${rep.jurisdiction_scope}`
        )
      );
      const s = rep.summary;
      box.appendChild(
        makeEl(
          "p",
          "small top-gap",
          `Health Score: ${s.governance_health_score}/100 | Total: ${s.total_complaints} | Open: ${s.open_complaints} | Resolved: ${s.resolved_complaints} | Overdue: ${s.overdue_complaints} | SLA Compliance: ${s.sla_compliance_pct}% | Avg Rating: ${s.avg_citizen_rating || "N/A"}`
        )
      );
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("whatsapp-sim-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/whatsapp/simulate", {
        method: "POST",
        body: JSON.stringify({
          from_phone: $("wa-phone").value,
          sender_name: $("wa-name").value || "WhatsApp Citizen",
          message: $("wa-message").value,
        }),
      });
      const out = $("whatsapp-sim-output");
      clearElement(out);
      out.classList.remove("hidden");
      out.appendChild(makeEl("strong", "", `WhatsApp Bot (${res.action})`));
      out.appendChild(makeEl("div", "small top-gap", res.reply));
      loadPublicTransparency();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-ops-scan-dups").addEventListener("click", async () => {
    if (!state.selectedComplaintId) return;
    try {
      const dups = await apiFetch(`/complaints/${state.selectedComplaintId}/duplicates`);
      const box = $("ops-duplicates-list");
      clearElement(box);
      if (!dups.length) {
        box.appendChild(makeEl("p", "muted small", "No AI duplicate candidates found."));
        return;
      }
      dups.forEach((d) => {
        const item = makeEl("div", "list-item small");
        item.appendChild(
          makeEl(
            "strong",
            "",
            `${d.tracking_number} (${d.status}) — ${Math.round(d.similarity_score * 100)}% match`
          )
        );
        item.appendChild(makeEl("div", "", d.title));
        const linkBtn = makeEl("button", "btn btn-danger btn-sm top-gap", "Link & Close as Duplicate");
        linkBtn.type = "button";
        linkBtn.addEventListener("click", async () => {
          try {
            await apiFetch(`/complaints/${state.selectedComplaintId}/mark-duplicate`, {
              method: "POST",
              body: JSON.stringify({
                master_complaint_id: d.id,
                remarks: "Merged via AI duplicate detector",
                close_duplicate: true,
              }),
            });
            showBanner(`Linked as duplicate of ${d.tracking_number}.`);
            loadOpsQueue();
            openOpsComplaintDetail(state.selectedComplaintId);
          } catch (err) {
            showBanner(err.message, true);
          }
        });
        item.appendChild(linkBtn);
        box.appendChild(item);
      });
    } catch (err) {
      showBanner(err.message, true);
    }
  });
  $("btn-run-sla").addEventListener("click", async () => {
    try {
      const res = await apiFetch("/sla/process-escalations", { method: "POST" });
      showBanner(`SLA Sweep: checked=${res.checked}, overdue=${res.marked_overdue}, escalated=${res.escalated}`);
      loadAnalytics();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-export-csv").addEventListener("click", async () => {
    try {
      const csv = await apiFetch(`/analytics/export.csv${getAnalyticsJurQuery("?")}`);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "civicpulse_ap_grievances.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-load-audit").addEventListener("click", async () => {
    try {
      const rows = await apiFetch("/audit/logs?limit=25");
      const list = $("audit-logs-list");
      clearElement(list);
      rows.forEach((r) => {
        const item = makeEl("div", "list-item");
        item.appendChild(makeEl("strong", "", `#${r.sequence_number} ${r.action} (${r.actor_role})`));
        item.appendChild(makeEl("div", "small muted", `${r.resource_type}:${r.resource_id} | hash:${r.entry_hash.slice(0, 16)}...`));
        list.appendChild(item);
      });
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-verify-audit").addEventListener("click", async () => {
    try {
      const res = await apiFetch("/audit/verify");
      $("audit-verify-result").textContent = `${res.valid ? "VALID" : "TAMPERED"}: ${res.message}`;
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  if ($("btn-sample-geojson")) {
    $("btn-sample-geojson").addEventListener("click", () => {
      if ($("g-dataset-name")) $("g-dataset-name").value = "AP Sample Ward Boundary 2026";
      if ($("g-source-name")) $("g-source-name").value = "APSRAC / Survey of India";
      if ($("g-license-name")) $("g-license-name").value = "Govt AP Open/Licensed Data";
      if ($("g-auth")) $("g-auth").checked = true;
      if ($("g-geojson")) {
        $("g-geojson").value = JSON.stringify(
          {
            type: "FeatureCollection",
            features: [
              {
                type: "Feature",
                properties: {
                  code: "AP-VJA-SAMPLE-1",
                  name: "Vijayawada Sample Ward",
                  level: "WARD_SECRETARIAT",
                },
                geometry: {
                  type: "Polygon",
                  coordinates: [
                    [
                      [80.62, 16.49],
                      [80.67, 16.49],
                      [80.67, 16.53],
                      [80.62, 16.53],
                      [80.62, 16.49],
                    ],
                  ],
                },
              },
            ],
          },
          null,
          2
        );
      }
      showBanner("Loaded valid sample AP GeoJSON boundary.");
    });
  }

  $("gis-import-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const fc = JSON.parse($("g-geojson").value);
      const res = await apiFetch("/gis/import", {
        method: "POST",
        body: JSON.stringify({
          dataset_name: $("g-dataset-name").value,
          source_name: $("g-source-name").value,
          license_name: $("g-license-name").value,
          is_authoritative: $("g-auth").checked,
          feature_collection: fc,
        }),
      });
      showBanner(`Imported ${res.feature_count} GIS features (authoritative=${res.is_authoritative}).`);
      loadReferenceData();
    } catch (err) {
      showBanner(err.message, true);
    }
  });
}

async function refreshLiveData() {
  if (state.liveSyncInFlight || document.hidden) return;
  state.liveSyncInFlight = true;
  try {
    if (!state.refDataLoaded) {
      await loadReferenceData();
    }
    await loadPublicTransparency();
    if (state.currentView === "citizen" && state.user) {
      await Promise.allSettled([loadCitizenComplaints(), loadNotifications()]);
    } else if (state.currentView === "map") {
      await loadSmartMap();
    } else if (state.currentView === "operations" && state.user) {
      await Promise.allSettled([loadOpsQueue(), loadNotifications()]);
    } else if (state.currentView === "analytics" && state.user) {
      await loadAnalytics();
    }
  } finally {
    state.liveSyncInFlight = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  wireEvents();
  updateRoleUI();
  if (state.user) {
    const startView = landingViewForRole(state.user.role);
    switchView(startView);
    if (startView === "operations") loadOpsQueue();
    if (startView === "analytics") loadAnalytics();
    if (startView === "admin") {
      loadAccessProfile();
      loadGovernanceUsers();
      loadSlaPolicies();
    }
  } else {
    switchView("auth");
  }
  loadReferenceData();
  loadPublicTransparency();
  loadRoleCredentials();
  if (!state.liveSyncTimerId) {
    state.liveSyncTimerId = setInterval(() => {
      refreshLiveData();
    }, 20000);
  }
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      refreshLiveData();
    }
  });
});
