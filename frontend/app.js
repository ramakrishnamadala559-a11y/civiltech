/* CivicPulse AI Frontend Controller (Zero-innerHTML XSS-safe DOM rendering) */
"use strict";

const API_BASE = "/api/v1";

const I18N = {
  en: {
    appTitle: "CivicPulse AI",
    appSubtitle: "Andhra Pradesh Citizen Grievance Redressal Portal",
    submitHeading: "Submit a Citizen Grievance",
  },
  te: {
    appTitle: "సివిక్‌పల్స్ AI",
    appSubtitle: "ఆంధ్రప్రదేశ్ ప్రజా ఫిర్యాదుల పరిష్కార వేదిక",
    submitHeading: "ప్రజా ఫిర్యాదు నమోదు చేయండి",
  },
};

const state = {
  accessToken: sessionStorage.getItem("cp_access") || "",
  refreshToken: sessionStorage.getItem("cp_refresh") || "",
  user: JSON.parse(sessionStorage.getItem("cp_user") || "null"),
  mfaChallengeToken: "",
  selectedComplaintId: null,
};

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
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (state.accessToken) {
    headers.set("Authorization", `Bearer ${state.accessToken}`);
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (resp.status === 401 && retry && state.refreshToken && !path.startsWith("/auth/")) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      return apiFetch(path, options, false);
    }
  }

  const contentType = resp.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await resp.json()
    : await resp.text();

  if (!resp.ok) {
    const detail = typeof data === "object" && data && data.detail ? data.detail : `Request failed (${resp.status})`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

async function tryRefreshToken() {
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
  sessionStorage.removeItem("cp_access");
  sessionStorage.removeItem("cp_refresh");
  sessionStorage.removeItem("cp_user");
  updateRoleUI();
}

function switchView(viewName) {
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("hidden", sec.id !== `view-${viewName}`);
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
}

function updateRoleUI() {
  const user = state.user;
  const sessionBar = $("session-bar");
  const guestBox = $("guest-contact-fields");
  const mfaPanel = $("mfa-enroll-panel");

  const isOfficial = user && user.role !== "CITIZEN";
  const isAnalyticsRole =
    user &&
    ["DEPARTMENT_HEAD", "DISTRICT_COLLECTOR", "STATE_NODAL_OFFICER", "AUDITOR", "SUPER_ADMIN"].includes(user.role);
  const isAdminRole =
    user && ["DISTRICT_COLLECTOR", "STATE_NODAL_OFFICER", "AUDITOR", "SUPER_ADMIN"].includes(user.role);

  $("nav-operations").classList.toggle("hidden", !isOfficial);
  $("nav-analytics").classList.toggle("hidden", !isAnalyticsRole);
  $("nav-admin").classList.toggle("hidden", !isAdminRole);
  guestBox.classList.toggle("hidden", Boolean(user));
  mfaPanel.classList.toggle("hidden", !user);

  if (user) {
    sessionBar.classList.remove("hidden");
    $("session-user-info").textContent = `Signed in as ${user.full_name} (${user.role})`;
    loadCitizenComplaints();
    loadNotifications();
  } else {
    sessionBar.classList.add("hidden");
    clearElement($("citizen-complaints-list"));
    clearElement($("notifications-list"));
  }
}

async function loadReferenceData() {
  try {
    const [categories, jurisdictions] = await Promise.all([
      apiFetch("/categories"),
      apiFetch("/jurisdictions"),
    ]);
    const catSelect = $("c-category");
    clearElement(catSelect);
    categories.forEach((c) => {
      const opt = makeEl("option", "", `${c.name} (${c.default_priority})`);
      opt.value = c.id;
      catSelect.appendChild(opt);
    });

    const jurSelect = $("c-jurisdiction");
    clearElement(jurSelect);
    const defaultOpt = makeEl("option", "", "-- Auto-route via GPS or select --");
    defaultOpt.value = "";
    jurSelect.appendChild(defaultOpt);
    jurisdictions.forEach((j) => {
      const opt = makeEl("option", "", `${j.name} [${j.level}]`);
      opt.value = j.id;
      jurSelect.appendChild(opt);
    });
  } catch (err) {
    showBanner(`Unable to load reference data: ${err.message}`, true);
  }
}

async function loadCitizenComplaints() {
  if (!state.user) return;
  try {
    const items = await apiFetch("/complaints");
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
        makeEl("div", "muted small", `Status: ${c.status} | Priority: ${c.priority} | Dept: ${c.department_name || ""}`)
      );
      container.appendChild(card);
    });
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function loadNotifications() {
  if (!state.user) return;
  try {
    const items = await apiFetch("/notifications");
    const container = $("notifications-list");
    clearElement(container);
    const unread = items.filter((i) => !i.is_read).length;
    $("unread-notif-count").textContent = String(unread);
    if (!items.length) {
      container.appendChild(makeEl("p", "muted", "No notifications."));
      return;
    }
    items.slice(0, 10).forEach((n) => {
      const card = makeEl("div", "list-item");
      card.appendChild(makeEl("strong", "", n.subject));
      card.appendChild(makeEl("div", "small", n.body));
      container.appendChild(card);
    });
  } catch {
    // Non-fatal
  }
}

function renderTrackingResult(data) {
  const box = $("tracking-result");
  clearElement(box);
  box.classList.remove("hidden");
  box.appendChild(makeEl("h3", "", `${data.tracking_number}: ${data.title}`));
  box.appendChild(
    makeEl(
      "p",
      "",
      `Status: ${data.status} | Priority: ${data.priority} | Department: ${data.department_name || "N/A"} | Jurisdiction: ${data.jurisdiction_name || "N/A"}`
    )
  );
  if (data.resolution_summary) {
    box.appendChild(makeEl("p", "", `Resolution: ${data.resolution_summary}`));
  }
  const ul = makeEl("ul", "");
  (data.timeline || []).forEach((step) => {
    ul.appendChild(
      makeEl("li", "small", `${step.timestamp} — ${step.to_status}: ${step.remarks || ""}`)
    );
  });
  box.appendChild(ul);
}

async function loadOpsQueue() {
  const statusVal = $("ops-filter-status").value;
  const query = statusVal ? `?status=${encodeURIComponent(statusVal)}` : "";
  try {
    const rows = await apiFetch(`/complaints${query}`);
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
      btn.addEventListener("click", () => {
        state.selectedComplaintId = c.id;
        $("ops-selected-tracking").textContent = c.tracking_number;
        $("ops-detail-panel").classList.remove("hidden");
      });
      tdAct.appendChild(btn);
      tr.appendChild(tdAct);
      tbody.appendChild(tr);
    });
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function loadAnalytics() {
  try {
    const data = await apiFetch("/analytics/dashboard");
    const kpiGrid = $("kpi-cards");
    clearElement(kpiGrid);
    const cards = [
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

function wireEvents() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchView(btn.dataset.view);
      if (btn.dataset.view === "operations") loadOpsQueue();
      if (btn.dataset.view === "analytics") loadAnalytics();
    });
  });

  $("lang-select").addEventListener("change", (e) => {
    const dict = I18N[e.target.value] || I18N.en;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.dataset.i18n;
      if (dict[k]) el.textContent = dict[k];
    });
  });

  $("btn-detect-gps").addEventListener("click", () => {
    if (!navigator.geolocation) {
      showBanner("Geolocation not supported by browser", true);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        $("c-lat").value = pos.coords.latitude.toFixed(6);
        $("c-lon").value = pos.coords.longitude.toFixed(6);
        showBanner("GPS coordinates captured.");
      },
      (err) => showBanner(`GPS error: ${err.message}`, true)
    );
  });

  $("btn-gis-preview").addEventListener("click", async () => {
    const lat = $("c-lat").value;
    const lon = $("c-lon").value;
    if (!lat || !lon) {
      showBanner("Enter latitude and longitude first", true);
      return;
    }
    try {
      const res = await apiFetch(`/gis/lookup?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`);
      $("gis-preview-result").textContent = res.matched
        ? `Matched (${res.method}): ${res.jurisdiction.name} [${res.jurisdiction.level}]`
        : "No matching boundary polygon found for those coordinates.";
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("complaint-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      category_id: $("c-category").value,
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
    }
    try {
      const res = await apiFetch("/complaints", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const box = $("complaint-receipt");
      clearElement(box);
      box.classList.remove("hidden");
      box.appendChild(makeEl("strong", "", `Registered! Tracking Number: ${res.complaint.tracking_number}`));
      box.appendChild(makeEl("p", "small", `Secure Claim Token (save now, shown once): ${res.claim_token}`));
      $("complaint-form").reset();
      showBanner(`Grievance ${res.complaint.tracking_number} submitted.`);
      if (state.user) loadCitizenComplaints();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("track-otp-req-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/tracking/otp/request", {
        method: "POST",
        body: JSON.stringify({
          tracking_number: $("t-otp-number").value,
          phone_last4: $("t-otp-last4").value,
        }),
      });
      showBanner(res.message);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("track-otp-verify-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/tracking/otp/verify", {
        method: "POST",
        body: JSON.stringify({
          tracking_number: $("t-otp-number").value,
          otp: $("t-otp-code").value,
        }),
      });
      renderTrackingResult(res);
    } catch (err) {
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

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: $("l-email").value,
          password: $("l-password").value,
          totp_code: $("l-totp").value || null,
        }),
      });
      if (res.mfa_required) {
        state.mfaChallengeToken = res.mfa_challenge_token;
        $("mfa-challenge-form").classList.remove("hidden");
        showBanner("MFA verification code required to complete login.");
        return;
      }
      saveSession(res);
      showBanner(`Welcome back, ${res.user.full_name}`);
      switchView("citizen");
    } catch (err) {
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
      saveSession(res);
      showBanner(`MFA verified. Welcome, ${res.user.full_name}`);
      switchView("citizen");
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: $("r-name").value,
          email: $("r-email").value,
          phone: $("r-phone").value,
          password: $("r-password").value,
        }),
      });
      showBanner("Account created! Please sign in and verify your email/phone.");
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
    switchView("auth");
  });

  $("btn-load-ops-queue").addEventListener("click", loadOpsQueue);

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
      showBanner("Grievance escalated.");
      loadOpsQueue();
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  $("btn-load-analytics").addEventListener("click", loadAnalytics);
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
      const csv = await apiFetch("/analytics/export.csv");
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

document.addEventListener("DOMContentLoaded", () => {
  wireEvents();
  updateRoleUI();
  loadReferenceData();
});
