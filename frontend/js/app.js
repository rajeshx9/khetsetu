/**
 * KhetSetu Frontend Application
 * Handles Theme (Light/Dark), Bilingual i18n (Hindi default + English),
 * Gmail & Mobile Auth, Interactive Map + 3-Letter Location Autocomplete,
 * Personal Farmer/Buyer Dashboards, Auto-Fill on Buy/Sell, WhatsApp Bot, and Live Pools.
 */

(function () {
  "use strict";

  const state = {
    lang: localStorage.getItem("khetsetu_lang") || "hi",
    theme: localStorage.getItem("khetsetu_theme") || "light",
    token: localStorage.getItem("khetsetu_token") || "",
    user: null,
    dashboardData: null,
    crops: [],
    pools: [],
    agents: [],
    buyerLots: [],
    buyerOrders: [],
    activePoolFilter: "all",
    poolScope: "local",
    agentScope: "local",
    activeInsights: null,
    lastAssignment: null,
    waPhone: "whatsapp:+91" + Math.floor(9000000000 + Math.random() * 900000000),
    waMessages: [],
    regRole: "farmer",
    regOtpTarget: "",
    regOtpVerified: false,
    regOtpTimer: null,
    regCoords: { lat: 23.203, lng: 77.0844 },
    leafletMap: null,
    leafletMarker: null,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);

  function t(key) {
    const dict = window.KHETSETU_I18N[state.lang] || window.KHETSETU_I18N.hi;
    return dict[key] || key;
  }

  function showToast(message) {
    const el = $("#toast");
    if (!el) return;
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => el.classList.remove("show"), 4000);
  }

  function formatNumber(num) {
    return Number(num || 0).toLocaleString("en-IN");
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // -------------------- API Helpers (with Auth Bearer Token) --------------------
  function authHeaders(extra = {}) {
    const h = { ...extra };
    if (state.token) h["Authorization"] = `Bearer ${state.token}`;
    return h;
  }

  async function apiGet(url) {
    const res = await fetch(url, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    return data;
  }

  // -------------------- Theme & Language --------------------
  function applyTheme(theme) {
    state.theme = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", state.theme);
    localStorage.setItem("khetsetu_theme", state.theme);
    const icon = $("#themeIcon");
    if (icon) icon.textContent = state.theme === "dark" ? "☀️" : "🌙";
  }

  function applyLanguage(lang) {
    state.lang = lang === "en" ? "en" : "hi";
    document.documentElement.lang = state.lang;
    localStorage.setItem("khetsetu_lang", state.lang);

    $$("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      el.textContent = t(key);
    });

    $$("[data-i18n-placeholder]").forEach((el) => {
      const key = el.getAttribute("data-i18n-placeholder");
      el.setAttribute("placeholder", t(key));
    });

    const lbl = $("#langToggleLabel");
    if (lbl) lbl.textContent = state.lang === "hi" ? "हिंदी / EN" : "EN / हिंदी";

    renderAuthNav();
    updateRoleVisibility();
    renderPersonalDashboard();
    renderCropGallery();
    renderCropFormOptions();
    renderExpectedMulya();
    renderPoolFilterBar();
    renderLocalScopeBars();
    renderPools();
    renderAgentsDirectory();
    renderBuyerCropFilter();
    renderBuyerLots();
    renderBuyerOrders();
    renderAssignedAgentCard();
    renderWaChatHistory();
    renderCropInsightsModalBody();
  }

  // -------------------- Session & Auto-Fill --------------------
  function setSession(token, user) {
    state.token = token || "";
    state.user = user || null;
    if (state.token) {
      localStorage.setItem("khetsetu_token", state.token);
    } else {
      localStorage.removeItem("khetsetu_token");
      state.dashboardData = null;
    }
    renderAuthNav();
    updateRoleVisibility();
    autofillFarmerForm();
  }

  async function restoreSessionAndDashboard() {
    if (!state.token) {
      state.user = null;
      state.dashboardData = null;
      renderAuthNav();
      updateRoleVisibility();
      renderPersonalDashboard();
      return;
    }
    try {
      const me = await apiGet("/api/auth/me");
      state.user = me.user;
      await fetchPersonalDashboard();
      autofillFarmerForm();
    } catch (_err) {
      setSession("", null);
    }
    renderAuthNav();
    updateRoleVisibility();
    renderPersonalDashboard();
  }

  async function fetchPersonalDashboard() {
    if (!state.user) return;
    let endpoint = "/api/account/farmer/dashboard";
    if (state.user.role === "buyer") endpoint = "/api/account/buyer/dashboard";
    if (state.user.role === "agent") endpoint = "/api/account/agent/dashboard";
    state.dashboardData = await apiGet(endpoint);
  }

  function autofillFarmerForm() {
    const badge = $("#farmerAutofillBadge");
    if (!state.user) {
      if (badge) badge.style.display = "none";
      return;
    }
    const nameEl = $("#farmerName");
    const phoneEl = $("#farmerPhone");
    const villageEl = $("#farmerVillage");
    const distEl = $("#farmerDistrict");

    if (nameEl && !nameEl.value) nameEl.value = state.user.full_name || "";
    if (phoneEl && !phoneEl.value) phoneEl.value = state.user.phone || "";
    if (villageEl && !villageEl.value) villageEl.value = state.user.village || "";
    if (distEl && !distEl.value) distEl.value = state.user.district || "";
    if (badge) badge.style.display = "block";
  }

  function forceAutofillFarmerForm() {
    if (!state.user) return;
    if ($("#farmerName")) $("#farmerName").value = state.user.full_name || "";
    if ($("#farmerPhone")) $("#farmerPhone").value = state.user.phone || "";
    if ($("#farmerVillage")) $("#farmerVillage").value = state.user.village || "";
    if ($("#farmerDistrict")) $("#farmerDistrict").value = state.user.district || "";
    if ($("#farmerAutofillBadge")) $("#farmerAutofillBadge").style.display = "block";
  }

  function updateRoleVisibility() {
    const isBuyer = Boolean(state.user && state.user.role === "buyer");
    const isFarmer = Boolean(state.user && state.user.role === "farmer");
    const isAgent = Boolean(state.user && state.user.role === "agent");

    const buyerSection = $("#buyer-dashboard");
    if (buyerSection) {
      buyerSection.style.display = isBuyer ? "block" : "none";
    }
    const agentSection = $("#agent-dashboard");
    if (agentSection) {
      agentSection.style.display = isAgent ? "block" : "none";
    }
    const personalDashSection = $("#my-dashboard");
    if (personalDashSection) {
      personalDashSection.style.display = isAgent ? "none" : "block";
    }

    // Hide Seller / Farmer portal & WhatsApp crop entry when logged in as a Buyer or Agent
    const farmerPortal = $("#farmer-portal");
    if (farmerPortal) {
      farmerPortal.style.display = isBuyer || isAgent ? "none" : "block";
    }
    const waFab = $("#waFab");
    if (waFab) {
      waFab.style.display = isBuyer || isAgent ? "none" : "inline-flex";
    }
    if (isBuyer || isAgent) {
      $("#agentResultWrapper")?.classList.remove("visible");
    }

    $$(".buyer-entry-link").forEach((el) => {
      el.style.display = isFarmer || isAgent ? "none" : "";
    });
    $$(".farmer-entry-link").forEach((el) => {
      el.style.display = isBuyer || isAgent ? "none" : "";
    });
    $$(".agent-only-link").forEach((el) => {
      el.style.display = isAgent ? "" : "none";
    });
    $$(".non-agent-dash-link").forEach((el) => {
      el.style.display = isAgent ? "none" : "";
    });
  }

  function renderAuthNav() {
    const navArea = $("#authNavArea");
    const mobileAuth = $("#mobileAuthBtn");
    if (!navArea) return;

    if (!state.user) {
      navArea.innerHTML = `
        <button id="openAuthBtn" class="control-pill auth-pill-btn" type="button">
          <span>🔐</span>
          <span>${t("btn_login_register")}</span>
        </button>
      `;
      $("#openAuthBtn")?.addEventListener("click", () => openAuthModal("login"));
      if (mobileAuth) {
        mobileAuth.textContent = t("btn_login_register");
        mobileAuth.onclick = () => {
          $("#mobileMenu")?.classList.remove("open");
          openAuthModal("login");
        };
      }
      return;
    }

    const icon = state.user.role === "buyer" ? "🏢" : state.user.role === "agent" ? "🧑‍🌾" : "🌾";
    const dashHref = state.user.role === "agent" ? "#agent-dashboard" : "#my-dashboard";
    const shortName = escapeHtml(state.user.full_name.split(" ")[0]);
    navArea.innerHTML = `
      <a href="${dashHref}" class="user-nav-chip" title="${escapeHtml(state.user.full_name)}">
        <span class="user-role-dot">${icon}</span>
        <span>${shortName}</span>
      </a>
      <button id="logoutBtn" class="control-pill" type="button" title="${t("btn_logout")}">
        <span>🚪</span>
      </button>
    `;
    $("#logoutBtn")?.addEventListener("click", () => {
      setSession("", null);
      renderPersonalDashboard();
      loadAllData();
      showToast(state.lang === "hi" ? "आप सफलतापूर्वक लॉगआउट हो गए।" : "Logged out successfully.");
    });

    if (mobileAuth) {
      mobileAuth.textContent = `${icon} ${state.user.full_name} — ${t("btn_logout")}`;
      mobileAuth.onclick = () => {
        setSession("", null);
        renderPersonalDashboard();
        loadAllData();
        $("#mobileMenu")?.classList.remove("open");
      };
    }
  }

  // -------------------- Shared Live Transport Tracking Renderer --------------------
  function stageLabel(stage) {
    const map = {
      ready_for_loading: t("stage_ready_for_loading"),
      loading_completed: t("stage_loading_completed"),
      in_transit: t("stage_in_transit"),
      out_for_delivery: t("stage_out_for_delivery"),
      delivered: t("stage_delivered"),
    };
    return map[stage] || stage;
  }

  function renderLiveTrackingHtml(shipment, showPayEta = true) {
    if (!shipment) return "";
    const cps = (shipment.checkpoints || [])
      .slice()
      .reverse()
      .map(
        (cp) => `
          <li class="checkpoint-item">
            <strong>🕒 ${escapeHtml(cp.time)}</strong> — 📍 ${escapeHtml(cp.location)}
            <span style="color: var(--text-muted);">(${escapeHtml(cp.note || stageLabel(cp.stage))})</span>
          </li>
        `
      )
      .join("");

    return `
      <div class="tracking-box">
        <div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 6px;">
          <strong style="font-size: 0.9rem;">🚛 ${t("track_title")}</strong>
          <span class="status-pill status-ready">${escapeHtml(stageLabel(shipment.current_stage))}</span>
        </div>
        <div class="tracking-meta-grid">
          <div style="font-size: 0.82rem;">
            <span style="color: var(--text-muted); display: block;">${t("track_cur_loc")}</span>
            <strong>📍 ${escapeHtml(shipment.current_location || "-")}</strong>
          </div>
          <div style="font-size: 0.82rem;">
            <span style="color: var(--text-muted); display: block;">${t("track_eta_del")}</span>
            <strong>📅 ${escapeHtml(shipment.expected_delivery_date || "-")}</strong>
          </div>
          ${
            showPayEta
              ? `<div style="font-size: 0.82rem;">
                  <span style="color: var(--text-muted); display: block;">${t("track_eta_pay")}</span>
                  <strong style="color: var(--brand-emerald);">💰 ${escapeHtml(shipment.expected_payment_date || "-")}</strong>
                </div>`
              : ""
          }
        </div>
        <div style="font-size: 0.8rem; font-weight: 700; color: var(--text-muted);">${t("track_checkpoints")}</div>
        <ul class="checkpoint-list">${cps}</ul>
      </div>
    `;
  }

  // -------------------- Personal Farmer, Buyer & Agent Dashboards --------------------
  function renderPersonalDashboard() {
    renderAgentDashboard();
    const root = $("#personalDashboardRoot");
    if (!root) return;
    if (state.user?.role === "agent") {
      root.innerHTML = "";
      return;
    }

    if (!state.user || !state.dashboardData) {
      root.innerHTML = `
        <div class="interactive-card dash-guest-card">
          <div style="max-width: 680px;">
            <div class="section-badge" style="margin-bottom: 8px;">${t("dash_badge")}</div>
            <h2 style="font-size: 1.55rem; margin-bottom: 8px;">${t("dash_guest_title")}</h2>
            <p style="color: var(--text-secondary); font-size: 0.96rem;">${t("dash_guest_desc")}</p>
          </div>
          <div style="display: flex; flex-wrap: wrap; gap: 10px;">
            <button type="button" id="dashOpenLoginBtn" class="btn btn-primary">
              <span>🔐</span><span>${t("tab_login")}</span><span class="btn-arrow">→</span>
            </button>
            <button type="button" id="dashOpenRegisterBtn" class="btn btn-gold">
              <span>📍</span><span>${t("tab_register")}</span><span class="btn-arrow">→</span>
            </button>
          </div>
        </div>
      `;
      $("#dashOpenLoginBtn")?.addEventListener("click", () => openAuthModal("login"));
      $("#dashOpenRegisterBtn")?.addEventListener("click", () => openAuthModal("register"));
      return;
    }

    const u = state.dashboardData.profile;
    const summary = state.dashboardData.summary;
    const coordsText = u.latitude && u.longitude ? `(${Number(u.latitude).toFixed(3)}, ${Number(u.longitude).toFixed(3)})` : "";
    const locDisplay = [u.village, u.district, u.state].filter(Boolean).join(", ");

    if (u.role === "farmer") {
      const subs = state.dashboardData.submissions || [];
      const approved = state.dashboardData.approved_crops || [];
      const bank = u.bank_details || {};
      const showBankForm = approved.length > 0 && (!bank.saved || state.editingBank);

      const bankCardHtml = approved.length
        ? showBankForm
          ? `
            <div class="interactive-card bank-setup-card">
              <strong style="font-size: 1.08rem; display: block; margin-bottom: 4px;">🏦 ${t("bank_card_title")}</strong>
              <p style="font-size: 0.88rem; color: var(--text-secondary); margin-bottom: 14px;">${t("bank_card_desc")}</p>
              <form id="farmerBankForm">
                <div class="form-row">
                  <div class="form-group" style="margin-bottom: 10px;">
                    <label for="bankHolder">${t("lbl_acc_holder")}</label>
                    <input id="bankHolder" class="form-control" type="text" required value="${escapeHtml(bank.account_holder_name || u.full_name)}" />
                  </div>
                  <div class="form-group" style="margin-bottom: 10px;">
                    <label for="bankName">${t("lbl_bank_name")}</label>
                    <input id="bankName" class="form-control" type="text" required value="${escapeHtml(bank.bank_name || "")}" placeholder="SBI / PNB / Bank of Baroda" />
                  </div>
                </div>
                <div class="form-row">
                  <div class="form-group" style="margin-bottom: 10px;">
                    <label for="bankAccNum">${t("lbl_acc_num")}</label>
                    <input id="bankAccNum" class="form-control" type="text" required minlength="6" placeholder="329001234567" />
                  </div>
                  <div class="form-group" style="margin-bottom: 10px;">
                    <label for="bankIfsc">${t("lbl_ifsc")}</label>
                    <input id="bankIfsc" class="form-control" type="text" required value="${escapeHtml(bank.ifsc_code || "")}" placeholder="SBIN0001234" />
                  </div>
                </div>
                <div class="form-group" style="margin-bottom: 12px;">
                  <label for="bankUpi">${t("lbl_upi")}</label>
                  <input id="bankUpi" class="form-control" type="text" value="${escapeHtml(bank.upi_id || "")}" placeholder="ramlal@upi" />
                </div>
                <button type="submit" class="btn btn-primary" style="min-height: 44px;">
                  <span>🏦</span><span>${t("btn_save_bank")}</span><span class="btn-arrow">→</span>
                </button>
              </form>
            </div>
          `
          : `
            <div class="interactive-card bank-setup-card" style="border-color: var(--brand-emerald); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px;">
              <div>
                <strong style="color: var(--brand-emerald);">✅ ${t("bank_saved_badge")}</strong>
                <div style="font-size: 0.9rem; margin-top: 4px;">
                  🏦 ${escapeHtml(bank.bank_name)} • ${escapeHtml(bank.account_holder_name)} • <strong>${escapeHtml(bank.account_number_masked)}</strong> (${escapeHtml(bank.ifsc_code)})
                </div>
              </div>
              <button type="button" id="editBankBtn" class="chip-btn">${t("btn_edit_bank")}</button>
            </div>
          `
        : "";

      const approvedHtml = approved.length
        ? approved
            .map((s) => {
              const cropName = state.lang === "hi" ? s.crop_name_hi : s.crop_name_en;
              const p = s.payout || {};
              let payBadge = `<span class="status-pill status-open">⏳ ${t("payout_pending_loading")}</span>`;
              if (p.payout_status === "paid") {
                payBadge = `<span class="status-pill status-ready">✅ ${t("payout_paid")} (${escapeHtml(p.tx_ref)})</span>`;
              } else if (p.payout_status === "awaiting_bank_details") {
                payBadge = `<span class="status-pill status-open">⚠️ ${t("payout_awaiting_bank")}</span>`;
              }
              return `
                <article class="interactive-card pool-card" style="border-color: var(--brand-emerald);">
                  <div class="pool-card-top">
                    <div>
                      <div class="pool-crop-badge">${s.crop_emoji} ${escapeHtml(cropName)} — ${formatNumber(s.quantity_kg)} kg</div>
                      <div style="font-size: 0.84rem; color: var(--text-muted);">${escapeHtml(s.tracking_code)} • Pool ${escapeHtml(s.pool?.pool_code || "")}</div>
                    </div>
                    <span class="status-pill status-ready">✅ ${t("status_approved_badge")}</span>
                  </div>
                  <div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px;">
                    <strong style="font-size: 1.05rem; color: var(--brand-emerald);">💰 ₹${formatNumber(p.net_payout_inr || 0)} (Net)</strong>
                    ${payBadge}
                  </div>
                  ${renderLiveTrackingHtml(s.shipment, true)}
                </article>
              `;
            })
            .join("")
        : `<div class="interactive-card" style="padding: 22px; grid-column: 1/-1; color: var(--text-muted);">${t("dash_no_approved")}</div>`;

      const cardsHtml = subs.length
        ? subs
            .map((s) => {
              const cropName = state.lang === "hi" ? s.crop_name_hi : s.crop_name_en;
              const agName = s.agent ? (state.lang === "hi" ? s.agent.name_hi : s.agent.name_en) : "";
              const poolInfo = s.pool
                ? `${s.pool.pool_code} • ${formatNumber(s.pool.current_quantity_kg)} / ${formatNumber(s.pool.target_quantity_kg)} kg (${s.pool.progress_pct}%)`
                : "";
              const asg = s.assignment;
              let asgBadge = "";
              if (asg) {
                if (asg.status === "approved") {
                  asgBadge = `<span class="status-pill status-ready">✅ ${t("status_approved_badge")}</span>`;
                } else if (asg.status === "quality_checked") {
                  asgBadge = `<span class="status-pill status-ready">🔍 ${t("status_quality_badge")} ${escapeHtml(asg.quality_grade)}</span>`;
                } else if (asg.status === "visit_scheduled") {
                  asgBadge = `<span class="status-pill status-open">📅 ${t("status_visit_badge")} ${escapeHtml(asg.visit_scheduled_at)}</span>`;
                }
              }
              return `
                <article class="interactive-card pool-card">
                  <div class="pool-card-top">
                    <div>
                      <div class="pool-crop-badge">${s.crop_emoji} ${escapeHtml(cropName)} — ${formatNumber(s.quantity_kg)} kg</div>
                      <div style="font-size: 0.84rem; color: var(--text-muted);">${escapeHtml(s.tracking_code)} • ${escapeHtml(s.village)}</div>
                    </div>
                    ${asgBadge || `<span class="status-pill status-ready">${escapeHtml(s.source)}</span>`}
                  </div>
                  <div style="font-size: 0.88rem; font-weight: 600;">📦 ${escapeHtml(poolInfo)}</div>
                  ${
                    s.agent
                      ? `<div class="pool-privacy-note">
                          <span>🧑‍🌾 ${t("pool_agent_lbl")} ${escapeHtml(agName)}</span>
                          <a href="tel:${escapeHtml(s.agent.phone.replace(/\s+/g, ""))}" style="color: var(--brand-emerald); font-weight: 700;">📞 ${escapeHtml(s.agent.phone)}</a>
                        </div>`
                      : ""
                  }
                </article>
              `;
            })
            .join("")
        : `<div class="interactive-card" style="padding: 22px; grid-column: 1/-1; color: var(--text-muted);">${t("dash_no_crops")}</div>`;

      root.innerHTML = `
        <div class="dash-shell">
          <div class="interactive-card dash-profile-banner">
            <div>
              <div class="section-badge" style="margin-bottom: 8px;">🌾 ${t("dash_farmer_title")}</div>
              <h2 style="font-size: 1.6rem;">${escapeHtml(u.full_name)}</h2>
              <div style="color: var(--text-secondary); font-size: 0.92rem; margin-top: 6px;">
                ${u.phone ? `📞 ${escapeHtml(u.phone)}` : ""} ${u.email ? `• ✉️ ${escapeHtml(u.email)}` : ""}
              </div>
              <div style="color: var(--brand-emerald); font-weight: 700; font-size: 0.9rem; margin-top: 6px;">
                📍 ${t("dash_saved_loc")}: ${escapeHtml(locDisplay)} ${escapeHtml(coordsText)}
              </div>
            </div>
            <div class="dash-summary-pills">
              <div class="dash-mini-box">
                <strong>${summary.approved_count || 0} / ${summary.total_submissions}</strong>
                <span>${t("dash_approved_crops")}</span>
              </div>
              <div class="dash-mini-box">
                <strong>₹${formatNumber(summary.total_paid_inr || 0)}</strong>
                <span>${formatNumber(summary.total_kg_listed)} kg</span>
              </div>
            </div>
          </div>

          ${bankCardHtml}

          <div>
            <h3 style="margin-bottom: 14px;">🚛 ${t("dash_approved_crops")}</h3>
            <div class="dash-items-grid">${approvedHtml}</div>
          </div>

          <div>
            <h3 style="margin-bottom: 14px;">📦 ${t("dash_my_crops")}</h3>
            <div class="dash-items-grid">${cardsHtml}</div>
          </div>
        </div>
      `;

      $("#editBankBtn")?.addEventListener("click", () => {
        state.editingBank = true;
        renderPersonalDashboard();
      });

      $("#farmerBankForm")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const res = await apiPost("/api/account/farmer/bank-details", {
            account_holder_name: $("#bankHolder").value,
            bank_name: $("#bankName").value,
            account_number: $("#bankAccNum").value,
            ifsc_code: $("#bankIfsc").value,
            upi_id: $("#bankUpi").value,
          });
          state.user = res.user;
          state.editingBank = false;
          await fetchPersonalDashboard();
          renderPersonalDashboard();
          showToast(state.lang === "hi" ? "✅ बैंक विवरण सेव हो गया!" : "✅ Bank details saved!");
        } catch (err) {
          showToast(err.message);
        }
      });
      return;
    }

    // Corporate Buyer Personal Dashboard (Escrow 50/30/20 + Live Tracking)
    const orders = state.dashboardData.orders || [];
    const ordersHtml = orders.length
      ? orders
          .map((o) => {
            const cropName = state.lang === "hi" ? o.crop_name_hi : o.crop_name_en;
            const agName = o.agent ? (state.lang === "hi" ? o.agent.name_hi : o.agent.name_en) : "";
            const pStage = o.payment_stage || "50_percent_paid";
            const sStage = o.shipment?.current_stage || "ready_for_loading";
            const loadingDone = ["loading_completed", "in_transit", "out_for_delivery", "delivered"].includes(sStage);
            const deliveredDone = sStage === "delivered";
            const amt30 = Math.round(o.total_amount_inr * 0.30);
            const amt20 = Math.round(o.total_amount_inr - Math.round(o.total_amount_inr * 0.80));

            let payActionHtml = "";
            if (pStage === "50_percent_paid") {
              payActionHtml = `
                <button type="button" class="btn btn-gold btn-pay-milestone" data-order-code="${escapeHtml(o.order_code)}" style="width: 100%; min-height: 42px; font-size: 0.88rem; margin-top: 10px;" ${loadingDone ? "" : "disabled"}>
                  💳 ${t("btn_pay_30")} (₹${formatNumber(amt30)}) ${loadingDone ? "" : "— ⏳ Waiting Loading"}
                </button>
              `;
            } else if (pStage === "80_percent_paid") {
              payActionHtml = `
                <button type="button" class="btn btn-primary btn-pay-milestone" data-order-code="${escapeHtml(o.order_code)}" style="width: 100%; min-height: 42px; font-size: 0.88rem; margin-top: 10px;" ${deliveredDone ? "" : "disabled"}>
                  💳 ${t("btn_pay_20")} (₹${formatNumber(amt20)}) ${deliveredDone ? "" : "— ⏳ Waiting Delivery"}
                </button>
              `;
            } else {
              payActionHtml = `<div class="autofill-badge" style="margin-top: 10px; margin-bottom: 0;">✅ ${t("escrow_full_paid")}</div>`;
            }

            return `
              <article class="interactive-card pool-card">
                <div class="pool-card-top">
                  <div>
                    <div class="pool-crop-badge">${o.crop_emoji} ${escapeHtml(cropName)} • ${formatNumber(o.ordered_kg)} kg</div>
                    <div style="font-size: 0.84rem; color: var(--text-muted);">${escapeHtml(o.order_code)} • Lot ${escapeHtml(o.pool_code)}</div>
                  </div>
                  <span class="status-pill status-ready">${escapeHtml(o.status)}</span>
                </div>
                <div style="display: flex; justify-content: space-between; font-weight: 700; font-size: 0.95rem;">
                  <span style="color: var(--brand-emerald);">Paid ₹${formatNumber(o.amount_paid_inr)} / ₹${formatNumber(o.total_amount_inr)}</span>
                  <span>🚚 ${escapeHtml(o.delivery_city)}</span>
                </div>

                <div class="escrow-bar-grid">
                  <div class="escrow-pill paid">50% Booking ✓</div>
                  <div class="escrow-pill ${pStage !== "50_percent_paid" ? "paid" : ""}">+30% Loading ${pStage !== "50_percent_paid" ? "✓" : ""}</div>
                  <div class="escrow-pill ${pStage === "100_percent_paid" ? "paid" : ""}">+20% Delivery ${pStage === "100_percent_paid" ? "✓" : ""}</div>
                </div>

                ${
                  o.escrow_distribution
                    ? `<div style="font-size: 0.8rem; color: var(--text-muted);">
                        🔒 KhetSetu Escrow Pool: ${o.escrow_distribution.farmers_count} farmers (${o.escrow_distribution.distributed_records} payouts settled proportionally)
                      </div>`
                    : ""
                }

                ${renderLiveTrackingHtml(o.shipment, true)}
                ${payActionHtml}

                <div class="pool-privacy-note">
                  <span>🧑‍🌾 ${t("pool_agent_lbl")} ${escapeHtml(agName)}</span>
                  <span>📞 ${escapeHtml(o.agent?.phone || "")}</span>
                </div>
              </article>
            `;
          })
          .join("")
      : `<div class="interactive-card" style="padding: 22px; grid-column: 1/-1; color: var(--text-muted);">${t("dash_no_orders")}</div>`;

    root.innerHTML = `
      <div class="dash-shell">
        <div class="interactive-card dash-profile-banner">
          <div>
            <div class="section-badge" style="margin-bottom: 8px;">🏢 ${t("dash_buyer_title")}</div>
            <h2 style="font-size: 1.55rem;">${escapeHtml(u.company_name || u.full_name)}</h2>
            <div style="color: var(--text-secondary); font-size: 0.92rem; margin-top: 4px;">
              👤 ${escapeHtml(u.full_name)} ${u.phone ? `• 📞 ${escapeHtml(u.phone)}` : ""} ${u.email ? `• ✉️ ${escapeHtml(u.email)}` : ""}
            </div>
            <div style="color: var(--brand-emerald); font-weight: 700; font-size: 0.9rem; margin-top: 6px;">
              📍 ${t("dash_saved_loc")}: ${escapeHtml(locDisplay)} ${escapeHtml(coordsText)}
            </div>
          </div>
          <div class="dash-summary-pills">
            <div class="dash-mini-box">
              <strong>${summary.total_orders}</strong>
              <span>${t("kpi_4_lbl")}</span>
            </div>
            <div class="dash-mini-box">
              <strong>₹${formatNumber(summary.total_paid_escrow_inr || 0)}</strong>
              <span>Paid / ₹${formatNumber(summary.total_spend_inr)}</span>
            </div>
          </div>
        </div>
        <div>
          <h3 style="margin-bottom: 14px;">🧾 ${t("dash_my_orders")}</h3>
          <div class="dash-items-grid">${ordersHtml}</div>
        </div>
      </div>
    `;

    root.querySelectorAll(".btn-pay-milestone").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const code = btn.getAttribute("data-order-code");
        try {
          const res = await apiPost(`/api/buyer/orders/${encodeURIComponent(code)}/pay-milestone`, {});
          await fetchPersonalDashboard();
          renderPersonalDashboard();
          showToast(`✅ ${res.order_code}: ₹${formatNumber(res.amount_paid_inr)} / ₹${formatNumber(res.total_amount_inr)} paid to KhetSetu Escrow!`);
        } catch (err) {
          showToast(err.message);
        }
      });
    });
  }

  function renderAgentDashboard() {
    const root = $("#agentDashboardRoot");
    if (!root) return;
    if (!state.user || state.user.role !== "agent" || !state.dashboardData?.agent) {
      root.innerHTML = "";
      return;
    }

    const ag = state.dashboardData.agent;
    const summary = state.dashboardData.summary || {};
    const tasks = state.dashboardData.assignments || [];
    const agName = state.lang === "hi" ? ag.name_hi : ag.name_en;
    const agZone = state.lang === "hi" ? ag.zone_name_hi : ag.zone_name_en;
    const tomorrowDefault = new Date(Date.now() + 86400000).toISOString().split("T")[0] + " 10:00 AM";

    const tasksHtml = tasks.length
      ? tasks
          .map((item) => {
            const f = item.farmer;
            const cropName = state.lang === "hi" ? f.crop_name_hi : f.crop_name_en;
            const st = item.status;
            const visitDone = ["visit_scheduled", "quality_checked", "approved"].includes(st);
            const qualityDone = ["quality_checked", "approved"].includes(st);
            const approvedDone = st === "approved";
            const cleanPhone = (f.phone || "").replace(/[^\d+]/g, "");

            return `
              <article class="interactive-card agent-task-card" data-assignment-id="${item.assignment_id}">
                <div class="agent-task-header">
                  <div>
                    <div class="pool-crop-badge">${f.crop_emoji} ${escapeHtml(cropName)} — ${formatNumber(f.quantity_kg)} kg</div>
                    <div style="font-size: 0.9rem; font-weight: 700; margin-top: 4px;">
                      👨‍🌾 ${escapeHtml(f.farmer_name)} • 📍 ${escapeHtml(f.village)}, ${escapeHtml(f.district)}
                    </div>
                    <div style="font-size: 0.83rem; color: var(--text-muted); margin-top: 2px;">
                      ${escapeHtml(item.assignment_code)} • ${escapeHtml(f.tracking_code)} • Pool: <strong>${escapeHtml(item.pool?.pool_code || "")}</strong>
                    </div>
                  </div>
                  <div style="display: flex; flex-wrap: wrap; gap: 8px; align-items: center;">
                    <a href="tel:${cleanPhone}" class="chip-btn" style="text-decoration: none;">📞 ${escapeHtml(f.phone)}</a>
                    ${
                      approvedDone
                        ? `<span class="status-pill status-ready">✅ ${t("status_approved_badge")}</span>`
                        : `<span class="status-pill status-open">${escapeHtml(st)}</span>`
                    }
                  </div>
                </div>

                <div class="agent-stepper">
                  <!-- Step 1: Schedule Visit -->
                  <div class="agent-step-box ${visitDone ? "done" : "active"}">
                    <strong>📅 ${t("step_lbl_1")}</strong>
                    ${
                      item.visit_scheduled_at
                        ? `<div style="font-size: 0.84rem; color: var(--brand-emerald); font-weight: 700;">✓ ${t("status_visit_badge")} ${escapeHtml(item.visit_scheduled_at)}</div>`
                        : ""
                    }
                    <input type="text" class="form-control step-visit-input" value="${escapeHtml(item.visit_scheduled_at || tomorrowDefault)}" placeholder="YYYY-MM-DD 10:00 AM" style="min-height: 40px; font-size: 0.88rem;" ${approvedDone ? "disabled" : ""} />
                    <button type="button" class="btn btn-outline btn-step-visit" style="min-height: 40px; padding: 6px 14px; font-size: 0.86rem;" ${approvedDone ? "disabled" : ""}>
                      ${t("btn_schedule_visit")}
                    </button>
                  </div>

                  <!-- Step 2: Quality Check & Grade -->
                  <div class="agent-step-box ${qualityDone ? "done" : visitDone ? "active" : ""}">
                    <strong>🔍 ${t("step_lbl_2")}</strong>
                    ${
                      item.quality_grade
                        ? `<div style="font-size: 0.84rem; color: var(--brand-emerald); font-weight: 700;">✓ ${t("status_quality_badge")} ${escapeHtml(item.quality_grade)}</div>`
                        : ""
                    }
                    <select class="form-control step-grade-select" style="min-height: 40px; font-size: 0.88rem;" ${!visitDone || approvedDone ? "disabled" : ""}>
                      <option value="verified_grade_a" ${item.quality_grade === "verified_grade_a" ? "selected" : ""}>${t("qual_grade_a")}</option>
                      <option value="verified_organic" ${item.quality_grade === "verified_organic" ? "selected" : ""}>${t("qual_organic")}</option>
                      <option value="grade_b" ${item.quality_grade === "grade_b" ? "selected" : ""}>Grade-B Standard</option>
                    </select>
                    <button type="button" class="btn btn-gold btn-step-quality" style="min-height: 40px; padding: 6px 14px; font-size: 0.86rem;" ${!visitDone || approvedDone ? "disabled" : ""}>
                      ${t("btn_save_quality")}
                    </button>
                  </div>

                  <!-- Step 3: Final Approval -->
                  <div class="agent-step-box ${approvedDone ? "done" : qualityDone ? "active" : ""}">
                    <strong>✅ ${t("step_lbl_3")}</strong>
                    <p style="font-size: 0.82rem; color: var(--text-secondary); margin: 0;">
                      ${approvedDone ? `✓ ${escapeHtml(item.approved_at)}` : "Complete Steps 1 & 2, then approve for corporate pool."}
                    </p>
                    <button type="button" class="btn btn-primary btn-step-approve" style="min-height: 40px; padding: 6px 14px; font-size: 0.86rem; margin-top: auto;" ${!qualityDone || approvedDone ? "disabled" : ""}>
                      ${approvedDone ? `✓ ${t("status_approved_badge")}` : t("btn_final_approve")}
                    </button>
                  </div>
                </div>

                ${
                  approvedDone && item.pool
                    ? `
                      <div class="agent-logistics-panel" data-pool-id="${item.pool.id}">
                        <strong style="display: block; margin-bottom: 8px;">🚛 ${t("agent_logistics_title")} (${escapeHtml(item.pool.pool_code)})</strong>
                        <div class="form-row" style="margin-bottom: 8px;">
                          <select class="form-control log-stage-select" style="min-height: 40px; font-size: 0.86rem;">
                            <option value="ready_for_loading" ${item.shipment?.current_stage === "ready_for_loading" ? "selected" : ""}>${t("stage_ready_for_loading")}</option>
                            <option value="loading_completed" ${item.shipment?.current_stage === "loading_completed" ? "selected" : ""}>${t("stage_loading_completed")}</option>
                            <option value="in_transit" ${item.shipment?.current_stage === "in_transit" ? "selected" : ""}>${t("stage_in_transit")}</option>
                            <option value="out_for_delivery" ${item.shipment?.current_stage === "out_for_delivery" ? "selected" : ""}>${t("stage_out_for_delivery")}</option>
                            <option value="delivered" ${item.shipment?.current_stage === "delivered" ? "selected" : ""}>${t("stage_delivered")}</option>
                          </select>
                          <input type="text" class="form-control log-loc-input" value="${escapeHtml(item.shipment?.current_location || f.village)}" placeholder="Current location (e.g. Kanpur Toll)" style="min-height: 40px; font-size: 0.86rem;" />
                        </div>
                        <div class="form-row" style="margin-bottom: 8px;">
                          <input type="date" class="form-control log-del-input" value="${escapeHtml(item.shipment?.expected_delivery_date || "")}" style="min-height: 40px; font-size: 0.86rem;" />
                          <button type="button" class="btn btn-gold btn-update-logistics" style="min-height: 40px; padding: 6px 14px; font-size: 0.86rem;">
                            🚛 ${t("btn_update_logistics")}
                          </button>
                        </div>
                        ${renderLiveTrackingHtml(item.shipment, true)}
                      </div>
                    `
                    : ""
                }
              </article>
            `;
          })
          .join("")
      : `<div class="interactive-card" style="padding: 24px; color: var(--text-muted);">${t("agent_no_tasks")}</div>`;

    root.innerHTML = `
      <div class="dash-shell">
        <div class="interactive-card dash-profile-banner">
          <div>
            <div class="section-badge" style="margin-bottom: 8px;">🛡️ ${t("agent_dash_badge")}</div>
            <h2 style="font-size: 1.6rem;">${escapeHtml(agName)} (${escapeHtml(ag.agent_code)})</h2>
            <div style="color: var(--text-secondary); font-size: 0.92rem; margin-top: 4px;">
              📍 ${escapeHtml(agZone)} • ⭐ ${ag.rating} • 📞 ${escapeHtml(ag.phone)}
            </div>
          </div>
          <div class="dash-summary-pills">
            <div class="dash-mini-box">
              <strong>${summary.total || 0}</strong>
              <span>${t("agent_stat_total")}</span>
            </div>
            <div class="dash-mini-box">
              <strong>${summary.assigned || 0}</strong>
              <span>${t("agent_stat_pending")}</span>
            </div>
            <div class="dash-mini-box">
              <strong>${(summary.visit_scheduled || 0) + (summary.quality_checked || 0)}</strong>
              <span>${t("agent_stat_quality")}</span>
            </div>
            <div class="dash-mini-box">
              <strong>${summary.approved || 0}</strong>
              <span>${t("agent_stat_approved")}</span>
            </div>
          </div>
        </div>

        <div>
          <h3 style="margin-bottom: 14px;">📋 ${t("agent_dash_title")}</h3>
          <div class="agent-tasks-list">${tasksHtml}</div>
        </div>
      </div>
    `;

    // Bind Step 1, Step 2, Step 3 workflow buttons
    root.querySelectorAll("[data-assignment-id]").forEach((card) => {
      const asgId = card.getAttribute("data-assignment-id");
      card.querySelector(".btn-step-visit")?.addEventListener("click", async () => {
        const dt = card.querySelector(".step-visit-input")?.value.trim();
        if (!dt) return;
        try {
          await apiPost(`/api/agent/assignments/${asgId}/schedule-visit`, { visit_datetime: dt, notes: "" });
          await fetchPersonalDashboard();
          renderAgentDashboard();
          showToast(state.lang === "hi" ? "📅 विज़िट समय तय हो गया!" : "📅 Visit time scheduled!");
        } catch (err) {
          showToast(err.message);
        }
      });

      card.querySelector(".btn-step-quality")?.addEventListener("click", async () => {
        const grade = card.querySelector(".step-grade-select")?.value;
        try {
          await apiPost(`/api/agent/assignments/${asgId}/quality-check`, { quality_grade: grade, notes: "" });
          await fetchPersonalDashboard();
          await loadAllData();
          renderAgentDashboard();
          showToast(state.lang === "hi" ? "🔍 क्वालिटी ग्रेड दर्ज हो गया!" : "🔍 Quality grade saved!");
        } catch (err) {
          showToast(err.message);
        }
      });

      card.querySelector(".btn-step-approve")?.addEventListener("click", async () => {
        try {
          await apiPost(`/api/agent/assignments/${asgId}/approve`, { notes: "Approved by Area Agent" });
          await fetchPersonalDashboard();
          await loadAllData();
          renderAgentDashboard();
          showToast(state.lang === "hi" ? "✅ फसल लॉट अंतिम रूप से स्वीकृत हो गया!" : "✅ Crop lot approved!");
        } catch (err) {
          showToast(err.message);
        }
      });

      card.querySelector(".btn-update-logistics")?.addEventListener("click", async () => {
        const panel = card.querySelector(".agent-logistics-panel");
        const poolId = panel?.getAttribute("data-pool-id");
        if (!poolId) return;
        const stage = panel.querySelector(".log-stage-select")?.value;
        const loc = panel.querySelector(".log-loc-input")?.value.trim();
        const delDate = panel.querySelector(".log-del-input")?.value || "";
        try {
          const res = await apiPost(`/api/agent/pools/${poolId}/logistics`, {
            current_stage: stage,
            current_location: loc || "Transit Hub",
            expected_delivery_date: delDate,
            note: stageLabel(stage),
          });
          await fetchPersonalDashboard();
          renderAgentDashboard();
          showToast(
            state.lang === "hi"
              ? `🚛 ट्रांसपोर्ट अपडेट हो गया! (${res.payouts_released_count} किसान भुगतान जारी)`
              : `🚛 Logistics updated! (${res.payouts_released_count} farmer payouts released)`
          );
        } catch (err) {
          showToast(err.message);
        }
      });
    });
  }

  // -------------------- Interactive Map + 3-Letter Autocomplete --------------------
  function initRegMap() {
    const mapEl = $("#regMap");
    if (!mapEl || typeof window.L === "undefined") return;

    if (state.leafletMap) {
      setTimeout(() => state.leafletMap.invalidateSize(), 150);
      return;
    }

    const { lat, lng } = state.regCoords;
    const map = window.L.map("regMap").setView([lat, lng], 5);
    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap",
      maxZoom: 18,
    }).addTo(map);

    const marker = window.L.marker([lat, lng], { draggable: true }).addTo(map);
    state.leafletMap = map;
    state.leafletMarker = marker;

    async function handlePinMove(newLat, newLng) {
      state.regCoords = { lat: newLat, lng: newLng };
      if ($("#regCoordsBadge")) {
        $("#regCoordsBadge").textContent = `📌 ${newLat.toFixed(4)}, ${newLng.toFixed(4)}`;
      }
      try {
        const res = await apiGet(`/api/locations/reverse?lat=${newLat}&lng=${newLng}`);
        const loc = res.location;
        if (loc) {
          if ($("#regVillage")) $("#regVillage").value = loc.village || "";
          if ($("#regDistrict")) $("#regDistrict").value = loc.district || "";
          if ($("#regState")) $("#regState").value = loc.state || "";
        }
      } catch (_e) {}
    }

    map.on("click", (ev) => {
      marker.setLatLng(ev.latlng);
      handlePinMove(ev.latlng.lat, ev.latlng.lng);
    });

    marker.on("dragend", () => {
      const pos = marker.getLatLng();
      handlePinMove(pos.lat, pos.lng);
    });

    setTimeout(() => map.invalidateSize(), 200);
  }

  function moveMapPin(lat, lng, zoom = 11) {
    state.regCoords = { lat, lng };
    if ($("#regCoordsBadge")) {
      $("#regCoordsBadge").textContent = `📌 ${Number(lat).toFixed(4)}, ${Number(lng).toFixed(4)}`;
    }
    if (state.leafletMap && state.leafletMarker) {
      state.leafletMarker.setLatLng([lat, lng]);
      state.leafletMap.setView([lat, lng], zoom);
    }
  }

  function setupLocationAutocomplete(inputEl, dropdownEl, onSelect) {
    if (!inputEl || !dropdownEl) return;
    let timer = null;

    inputEl.addEventListener("input", () => {
      const val = inputEl.value.trim();
      clearTimeout(timer);
      if (val.length < 3) {
        dropdownEl.classList.remove("open");
        dropdownEl.innerHTML = "";
        return;
      }

      timer = setTimeout(async () => {
        try {
          const res = await apiGet(`/api/locations/search?q=${encodeURIComponent(val)}`);
          const locs = res.locations || [];
          if (!locs.length) {
            dropdownEl.classList.remove("open");
            return;
          }
          dropdownEl.innerHTML = locs
            .map(
              (loc, idx) => `
              <button type="button" class="autocomplete-item" data-loc-idx="${idx}">
                <span>📍 <strong>${escapeHtml(loc.village)}</strong>, ${escapeHtml(loc.district)}, ${escapeHtml(loc.state)}</span>
                <span style="font-size: 0.74rem; color: var(--text-muted);">${Number(loc.lat).toFixed(2)}, ${Number(loc.lng).toFixed(2)}</span>
              </button>
            `
            )
            .join("");
          dropdownEl.classList.add("open");

          dropdownEl.querySelectorAll("[data-loc-idx]").forEach((btn) => {
            btn.addEventListener("click", () => {
              const chosen = locs[Number(btn.getAttribute("data-loc-idx"))];
              dropdownEl.classList.remove("open");
              onSelect(chosen);
            });
          });
        } catch (_e) {
          dropdownEl.classList.remove("open");
        }
      }, 220);
    });

    document.addEventListener("click", (e) => {
      if (!inputEl.contains(e.target) && !dropdownEl.contains(e.target)) {
        dropdownEl.classList.remove("open");
      }
    });
  }

  function openAuthModal(tab = "login") {
    $("#authModal")?.classList.add("open");
    switchAuthTab(tab);
  }

  function switchAuthTab(tab) {
    const isRegister = tab === "register";
    $("#tabLoginBtn")?.classList.toggle("active", !isRegister);
    $("#tabRegisterBtn")?.classList.toggle("active", isRegister);
    if ($("#loginForm")) $("#loginForm").style.display = isRegister ? "none" : "block";
    if ($("#registerForm")) $("#registerForm").style.display = isRegister ? "block" : "none";
    if (isRegister) initRegMap();
  }

  // -------------------- Data Load & Renderers --------------------
  async function loadAllData() {
    try {
      const userDistrict = state.user?.district ? encodeURIComponent(state.user.district) : "";
      const pScope = state.user ? state.poolScope : "all";
      const aScope = state.user ? state.agentScope : "all";
      const poolUrl = userDistrict
        ? `/api/pools?scope=${pScope}&district=${userDistrict}`
        : "/api/pools";
      const agentUrl = userDistrict
        ? `/api/agents?scope=${aScope}&district=${userDistrict}`
        : "/api/agents";

      const isBuyer = Boolean(state.user && state.user.role === "buyer");
      const [meta, poolsRes, agentsRes, lotsRes, ordersRes] = await Promise.all([
        apiGet("/api/metadata"),
        apiGet(poolUrl),
        apiGet(agentUrl),
        isBuyer ? apiGet("/api/buyer/lots") : Promise.resolve({ lots: [] }),
        isBuyer ? apiGet("/api/buyer/orders") : Promise.resolve({ orders: [] }),
      ]);

      state.crops = meta.crops || [];
      state.pools = poolsRes.pools || [];
      state.agents = agentsRes.agents || [];
      state.buyerLots = lotsRes.lots || [];
      state.buyerOrders = ordersRes.orders || [];

      updateKPIs(meta.stats);
      applyLanguage(state.lang);
    } catch (err) {
      console.error("Failed loading KhetSetu data:", err);
      showToast(state.lang === "hi" ? "सर्वर से डेटा लोड नहीं हो सका।" : "Could not load data from server.");
    }
  }

  function updateKPIs(stats) {
    if (!stats) return;
    const totalKg = formatNumber(stats.total_pooled_kg);
    if ($("#heroPooledKg")) $("#heroPooledKg").textContent = `${totalKg} kg`;
    if ($("#kpiTotalKg")) $("#kpiTotalKg").textContent = `${totalKg}+`;
    if ($("#kpiActivePools")) $("#kpiActivePools").textContent = stats.active_pools_count;
    if ($("#kpiFarmersCount")) $("#kpiFarmersCount").textContent = `${stats.total_farmers_connected}+`;
    if ($("#kpiOrdersCount")) $("#kpiOrdersCount").textContent = stats.buyer_orders_count;
  }

  function renderCropGallery() {
    const grid = $("#cropGalleryGrid");
    if (!grid) return;

    grid.innerHTML = state.crops
      .map((crop) => {
        const name = state.lang === "hi" ? crop.name_hi : crop.name_en;
        const altName = state.lang === "hi" ? crop.name_en : crop.name_hi;
        return `
          <div class="interactive-card crop-tile" data-select-crop="${crop.key}" role="button" tabindex="0">
            <div class="crop-tile-img-wrap">
              <img src="${crop.image}" alt="${escapeHtml(name)}" loading="lazy" />
              <span class="crop-price-tag">₹${crop.price_per_kg}/kg</span>
            </div>
            <div class="crop-tile-body">
              <div>
                <div class="crop-tile-title">${crop.emoji} ${escapeHtml(name)}</div>
                <div class="crop-tile-sub">${escapeHtml(altName)} • ${t("crop_click_hint")}</div>
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    grid.querySelectorAll("[data-select-crop]").forEach((card) => {
      card.addEventListener("click", () => {
        openCropInsightsModal(card.getAttribute("data-select-crop"));
      });
    });
  }

  async function openCropInsightsModal(cropKey) {
    const modal = $("#cropInsightsModal");
    const body = $("#cropInsightsBody");
    if (!modal || !body) return;

    modal.classList.add("open");
    body.innerHTML = `<div style="padding: 28px; text-align: center; font-weight: 600;">⏳ Loading live market rates & forecast...</div>`;
    try {
      const data = await apiGet(`/api/crops/${encodeURIComponent(cropKey)}/market-insights`);
      state.activeInsights = data;
      renderCropInsightsModalBody();
    } catch (err) {
      body.innerHTML = `<div style="padding: 20px; color: #DC2626;">${escapeHtml(err.message)}</div>`;
    }
  }

  function renderCropInsightsModalBody() {
    const data = state.activeInsights;
    const body = $("#cropInsightsBody");
    const titleEl = $("#insightsModalTitle");
    if (!data || !body) return;

    const c = data.crop;
    const d = data.demand;
    const f = data.forecast;
    const cropName = state.lang === "hi" ? c.name_hi : c.name_en;
    const altName = state.lang === "hi" ? c.name_en : c.name_hi;

    if (titleEl) {
      titleEl.textContent = `${c.emoji} ${cropName} (${altName}) — ${state.lang === "hi" ? "लाइव भाव व भविष्य अनुमान" : "Live Rates & Forecast"}`;
    }

    const rowsHtml = (data.quality_tiers || [])
      .map((q) => {
        const gradeLabel = state.lang === "hi" ? q.grade_hi : q.grade_en;
        const spec = state.lang === "hi" ? q.spec_hi : q.spec_en;
        return `
          <tr>
            <td>
              <strong>${escapeHtml(gradeLabel)}</strong>
              <div style="font-size: 0.76rem; color: var(--text-muted);">${escapeHtml(spec)}</div>
            </td>
            <td>₹${q.mandi_rate_kg}/kg <div style="font-size: 0.74rem; color: var(--text-muted);">₹${formatNumber(Math.round(q.mandi_rate_kg * 100))}/qtl</div></td>
            <td style="color: var(--brand-emerald); font-weight: 800;">₹${q.khetsetu_rate_kg}/kg <div style="font-size: 0.74rem; font-weight: 600;">₹${formatNumber(Math.round(q.khetsetu_rate_kg * 100))}/qtl</div></td>
            <td><span class="status-pill status-ready">+ ₹${q.extra_per_kg}/kg</span></td>
          </tr>
        `;
      })
      .join("");

    const futureWindow = state.lang === "hi" ? d.future_demand_window_hi : d.future_demand_window_en;
    const adviceTitle = state.lang === "hi" ? f.advice_title_hi : f.advice_title_en;
    const adviceDesc = state.lang === "hi" ? f.advice_desc_hi : f.advice_desc_en;
    const isHold = f.recommendation_action === "hold" || f.recommendation_action === "hold_short";
    const isBuyer = state.user?.role === "buyer";
    const isAgent = state.user?.role === "agent";

    body.innerHTML = `
      <div>
        <h4 style="margin-bottom: 8px;">📊 ${t("insights_quality_tbl")}</h4>
        <div class="insights-table-wrap">
          <table class="insights-table">
            <thead>
              <tr>
                <th>${t("insights_th_grade")}</th>
                <th>${t("insights_th_mandi")}</th>
                <th>${t("insights_th_ks")}</th>
                <th>${t("insights_th_diff")}</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      </div>

      <div>
        <h4 style="margin-bottom: 8px;">📦 ${t("insights_demand_title")}</h4>
        <div class="insights-kpi-grid">
          <div class="dash-mini-box">
            <strong>${formatNumber(d.current_demand_kg)} kg</strong>
            <span style="font-size: 0.78rem;">${t("insights_cur_demand")}</span>
          </div>
          <div class="dash-mini-box">
            <strong>${formatNumber(d.currently_pooled_kg)} kg</strong>
            <span style="font-size: 0.78rem;">${t("insights_pooled_now")}</span>
          </div>
          <div class="dash-mini-box">
            <strong>${formatNumber(d.remaining_demand_kg)} kg</strong>
            <span style="font-size: 0.78rem;">${t("insights_gap_needed")}</span>
          </div>
          <div class="dash-mini-box" style="border-color: var(--brand-gold);">
            <strong>${formatNumber(d.future_demand_kg)} kg</strong>
            <span style="font-size: 0.78rem;">${t("insights_future_demand")}</span>
          </div>
        </div>
        <div style="font-size: 0.82rem; color: var(--brand-emerald); font-weight: 700; margin-top: 6px;">
          📈 ${escapeHtml(futureWindow)}
        </div>
      </div>

      <div>
        <h4 style="margin-bottom: 8px;">🔮 ${t("insights_forecast_title")}</h4>
        <div class="insights-forecast-grid">
          <div class="dash-mini-box">
            <span style="font-size: 0.8rem; color: var(--text-muted);">${t("insights_15d")}</span>
            <strong>₹${f.predicted_15d_kg}/kg</strong>
            <span style="font-size: 0.78rem;">₹${formatNumber(Math.round(f.predicted_15d_kg * 100))} / Quintal</span>
          </div>
          <div class="dash-mini-box">
            <span style="font-size: 0.8rem; color: var(--text-muted);">${t("insights_30d")}</span>
            <strong>₹${f.predicted_30d_kg}/kg</strong>
            <span style="font-size: 0.78rem;">₹${formatNumber(Math.round(f.predicted_30d_kg * 100))} / Quintal</span>
          </div>
        </div>
      </div>

      <div class="insights-advice-card ${isHold ? "hold" : "sell_now"}">
        <div style="font-size: 0.82rem; font-weight: 700; color: var(--text-muted); margin-bottom: 4px;">
          💡 ${t("insights_advice_heading")}
        </div>
        <strong style="font-size: 1.12rem; display: block; margin-bottom: 6px;">${escapeHtml(adviceTitle)}</strong>
        <p style="font-size: 0.92rem; color: var(--text-secondary); margin: 0;">${escapeHtml(adviceDesc)}</p>
      </div>

      ${
        isAgent
          ? ""
          : `<button type="button" id="insightsActionBtn" class="btn ${isBuyer ? "btn-gold" : "btn-primary"}" style="width: 100%;">
              <span>${isBuyer ? "📦" : "🌱"}</span>
              <span>${isBuyer ? t("insights_cta_buyer") : t("insights_cta_register")}</span>
              <span class="btn-arrow">→</span>
            </button>`
      }
    `;

    $("#insightsActionBtn")?.addEventListener("click", () => {
      $("#cropInsightsModal")?.classList.remove("open");
      if (isBuyer) {
        const filter = $("#buyerCropFilter");
        if (filter) {
          filter.value = c.key;
          fetchFilteredBuyerLots();
        }
        $("#buyer-dashboard")?.scrollIntoView({ behavior: "smooth" });
        return;
      }
      selectCropInForm(c.key);
      $("#farmer-portal")?.scrollIntoView({ behavior: "smooth" });
    });
  }

  function selectCropInForm(cropKey) {
    const select = $("#cropSelect");
    if (select) select.value = cropKey;
    $$("#quickCropChips .chip-btn").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-crop") === cropKey);
    });
    renderExpectedMulya();
  }

  function renderExpectedMulya() {
    const box = $("#expectedMulyaBox");
    if (!box || !state.crops.length) return;

    const cropKey = $("#cropSelect")?.value || "potato";
    const crop = state.crops.find((c) => c.key === cropKey) || state.crops[0];
    const rawQty = Number($("#cropQty")?.value || 0);
    const unit = $("#qtyUnit")?.value || "kg";
    const qtyKg = unit === "quintal" ? Math.round(rawQty * 100) : Math.round(rawQty);

    const rate = Number(crop.price_per_kg || 20);
    const mandiRate = Number(crop.local_mandi_price_per_kg || (rate * 0.82).toFixed(2));
    const cropName = state.lang === "hi" ? crop.name_hi : crop.name_en;

    if (qtyKg <= 0) {
      box.innerHTML = `
        <div class="mulya-header">
          <strong>💰 ${t("mulya_title")}</strong>
          <span class="local-match-pill">${crop.emoji} ₹${rate}/kg vs Mandi ₹${mandiRate}/kg</span>
        </div>
        <p style="font-size: 0.88rem; color: var(--text-secondary);">${t("mulya_enter_hint")}</p>
      `;
      return;
    }

    if (qtyKg < 200) {
      box.innerHTML = `
        <div class="mulya-header">
          <strong>💰 ${t("mulya_title")}</strong>
          <span class="local-match-pill">${crop.emoji} ${formatNumber(qtyKg)} kg</span>
        </div>
        <p style="font-size: 0.9rem; font-weight: 700; color: #B45309;">⚠️ ${t("qty_min_error")}</p>
      `;
      return;
    }

    const grossInr = Math.round(qtyKg * rate);
    const transportInr = Math.round(qtyKg * 0.65);
    const smallFeeInr = Math.round(grossInr * 0.015);
    const netInr = Math.max(0, grossInr - transportInr - smallFeeInr);

    const mandiGross = Math.round(qtyKg * mandiRate);
    const mandiDeductions = Math.round(mandiGross * 0.05 + qtyKg * 0.8);
    const mandiNet = Math.max(0, mandiGross - mandiDeductions);
    const extraProfit = Math.max(0, netInr - mandiNet);

    box.innerHTML = `
      <div class="mulya-header">
        <strong>💰 ${t("mulya_title")}</strong>
        <span class="local-match-pill">${crop.emoji} ${escapeHtml(cropName)} • ${formatNumber(qtyKg)} kg × ₹${rate}/kg</span>
      </div>

      <div class="mulya-rows">
        <div class="mulya-row">
          <span>🌾 ${t("mulya_gross")} (${formatNumber(qtyKg)} kg × ₹${rate})</span>
          <strong>₹${formatNumber(grossInr)}</strong>
        </div>
        <div class="mulya-row deduction">
          <span>🚛 ${t("mulya_transport")}</span>
          <span>- ₹${formatNumber(transportInr)}</span>
        </div>
        <div class="mulya-row deduction">
          <span>⚖️ ${t("mulya_small_fee")}</span>
          <span>- ₹${formatNumber(smallFeeInr)}</span>
        </div>
        <div class="mulya-row deduction">
          <span>🚫 ${t("mulya_middleman")}</span>
          <span style="color: var(--brand-emerald); font-weight: 700;">₹0 (0%)</span>
        </div>
      </div>

      <div class="mulya-net-row">
        <span>${t("mulya_net")}</span>
        <span class="mulya-net-amount">₹${formatNumber(netInr)}</span>
      </div>

      <div class="mulya-mandi-banner">
        <div style="font-size: 0.86rem;">
          <strong>📊 ${t("mulya_mandi_compare")}:</strong>
          <div style="color: var(--text-muted);">${t("mulya_mandi_est")} ₹${formatNumber(mandiNet)} (₹${mandiRate}/kg)</div>
        </div>
        <div class="extra-profit-pill">
          🎉 + ₹${formatNumber(extraProfit)} ${t("mulya_extra_profit")}!
        </div>
      </div>
    `;
  }

  function renderCropFormOptions() {
    const select = $("#cropSelect");
    const chips = $("#quickCropChips");
    if (!select || !chips) return;

    const currentVal = select.value || "potato";
    select.innerHTML = state.crops
      .map((c) => {
        const label = state.lang === "hi" ? `${c.emoji} ${c.name_hi} (₹${c.price_per_kg}/kg)` : `${c.emoji} ${c.name_en} (₹${c.price_per_kg}/kg)`;
        return `<option value="${c.key}">${escapeHtml(label)}</option>`;
      })
      .join("");
    select.value = currentVal;

    chips.innerHTML = state.crops
      .map((c) => {
        const label = state.lang === "hi" ? `${c.emoji} ${c.name_hi}` : `${c.emoji} ${c.name_en}`;
        const active = c.key === currentVal ? "active" : "";
        return `<button type="button" class="chip-btn ${active}" data-crop="${c.key}">${escapeHtml(label)}</button>`;
      })
      .join("");

    chips.querySelectorAll(".chip-btn").forEach((btn) => {
      btn.addEventListener("click", () => selectCropInForm(btn.getAttribute("data-crop")));
    });
  }

  function renderPoolFilterBar() {
    const bar = $("#poolFilterBar");
    if (!bar) return;

    const buttons = [
      `<button type="button" class="chip-btn ${state.activePoolFilter === "all" ? "active" : ""}" data-pool-filter="all">${t("filter_all")}</button>`,
      ...state.crops.slice(0, 6).map((c) => {
        const label = state.lang === "hi" ? `${c.emoji} ${c.name_hi}` : `${c.emoji} ${c.name_en}`;
        const active = state.activePoolFilter === c.key ? "active" : "";
        return `<button type="button" class="chip-btn ${active}" data-pool-filter="${c.key}">${escapeHtml(label)}</button>`;
      }),
    ];
    bar.innerHTML = buttons.join("");

    bar.querySelectorAll("[data-pool-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activePoolFilter = btn.getAttribute("data-pool-filter");
        renderPoolFilterBar();
        renderPools();
      });
    });
  }

  function statusBadgeHtml(status) {
    if (status === "ready_for_sale") return `<span class="status-pill status-ready">${t("status_ready")}</span>`;
    if (status === "sold") return `<span class="status-pill status-sold">${t("status_sold")}</span>`;
    return `<span class="status-pill status-open">${t("status_open")}</span>`;
  }

  function renderLocalScopeBars() {
    const poolBar = $("#localPoolScopeBar");
    const agentBar = $("#localAgentScopeBar");
    const dist = state.user?.district || "";

    if (poolBar) {
      if (!state.user || !dist) {
        poolBar.style.display = "none";
      } else {
        poolBar.style.display = "flex";
        poolBar.innerHTML = `
          <div style="font-weight: 700; font-size: 0.92rem;">
            📍 ${t("local_district_banner_hi")} <span style="color: var(--brand-emerald);">${escapeHtml(dist)}</span>
          </div>
          <div style="display: flex; gap: 8px;">
            <button type="button" class="chip-btn ${state.poolScope === "local" ? "active" : ""}" data-set-pool-scope="local">
              📍 ${t("scope_local_pools")} (${escapeHtml(dist)})
            </button>
            <button type="button" class="chip-btn ${state.poolScope === "all" ? "active" : ""}" data-set-pool-scope="all">
              🌏 ${t("scope_all_pools")}
            </button>
          </div>
        `;
        poolBar.querySelectorAll("[data-set-pool-scope]").forEach((btn) => {
          btn.addEventListener("click", () => {
            state.poolScope = btn.getAttribute("data-set-pool-scope");
            loadAllData();
          });
        });
      }
    }

    if (agentBar) {
      if (!state.user || !dist) {
        agentBar.style.display = "none";
      } else {
        agentBar.style.display = "flex";
        agentBar.innerHTML = `
          <div style="font-weight: 700; font-size: 0.92rem;">
            🧑‍🌾 ${t("scope_local_agents")}: <span style="color: var(--brand-emerald);">${escapeHtml(dist)}</span>
          </div>
          <div style="display: flex; gap: 8px;">
            <button type="button" class="chip-btn ${state.agentScope === "local" ? "active" : ""}" data-set-agent-scope="local">
              📍 ${t("scope_local_agents")} (${escapeHtml(dist)})
            </button>
            <button type="button" class="chip-btn ${state.agentScope === "all" ? "active" : ""}" data-set-agent-scope="all">
              🌏 ${t("scope_all_agents")}
            </button>
          </div>
        `;
        agentBar.querySelectorAll("[data-set-agent-scope]").forEach((btn) => {
          btn.addEventListener("click", () => {
            state.agentScope = btn.getAttribute("data-set-agent-scope");
            loadAllData();
          });
        });
      }
    }
  }

  function renderPools() {
    const grid = $("#poolsGrid");
    if (!grid) return;

    const list = state.activePoolFilter === "all"
      ? state.pools
      : state.pools.filter((p) => p.crop_key === state.activePoolFilter);

    grid.innerHTML = list
      .map((pool) => {
        const cropName = state.lang === "hi" ? pool.crop_name_hi : pool.crop_name_en;
        const village = state.lang === "hi" ? pool.village_name_hi : pool.village_name_en;
        const district = state.lang === "hi" ? pool.district_hi : pool.district_en;
        const agentName = state.lang === "hi" ? pool.agent.name_hi : pool.agent.name_en;

        return `
          <article class="interactive-card pool-card">
            <div class="pool-card-top">
              <div>
                <div class="pool-crop-badge">${pool.crop_emoji} ${escapeHtml(cropName)}</div>
                <div style="font-size: 0.86rem; color: var(--text-muted); margin-top: 2px;">
                  📍 ${escapeHtml(village)}, ${escapeHtml(district)} • <strong>${pool.pool_code}</strong>
                </div>
                ${pool.is_local_match ? `<div style="margin-top: 5px;"><span class="local-match-pill">${t("local_match_badge")}</span></div>` : ""}
              </div>
              ${statusBadgeHtml(pool.status)}
            </div>

            <div class="progress-box">
              <div class="progress-tooltip">
                ${t("tooltip_prefix")} ${formatNumber(pool.remaining_kg)} kg (${pool.progress_pct}%)
              </div>
              <div class="progress-meta">
                <span>${formatNumber(pool.current_quantity_kg)} kg ${t("pool_pooled")}</span>
                <span>${t("pool_target")}: ${formatNumber(pool.target_quantity_kg)} kg</span>
              </div>
              <div class="progress-track">
                <div class="progress-fill" style="width: ${pool.progress_pct}%;"></div>
              </div>
            </div>

            <div style="display: flex; justify-content: space-between; font-size: 0.9rem; font-weight: 600;">
              <span>🔒 ${pool.farmer_count} ${t("pool_farmers_anon")}</span>
              <span style="color: var(--brand-emerald);">₹${pool.price_per_kg_inr}/kg</span>
            </div>

            <div class="pool-privacy-note">
              <span>🧑‍🌾 ${t("pool_agent_lbl")} ${escapeHtml(agentName)}</span>
              <span>📅 ${escapeHtml(pool.expected_ready_date)}</span>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function renderAgentsDirectory() {
    const grid = $("#agentsDirectoryGrid");
    if (!grid) return;

    grid.innerHTML = state.agents
      .map((ag) => {
        const name = state.lang === "hi" ? ag.name_hi : ag.name_en;
        const zone = state.lang === "hi" ? ag.zone_name_hi : ag.zone_name_en;
        const cleanPhone = ag.phone.replace(/\s+/g, "");
        return `
          <article class="interactive-card agent-dir-card">
            <div class="agent-avatar" style="background: ${ag.avatar_color}; width: 58px; height: 58px; font-size: 1.2rem;">
              ${escapeHtml(ag.avatar_initials)}
            </div>
            <div style="flex: 1;">
              <strong style="font-size: 1.04rem; display: block;">${escapeHtml(name)}</strong>
              <div style="font-size: 0.85rem; color: var(--text-secondary);">📍 ${escapeHtml(zone)}</div>
              ${ag.is_local_match ? `<div style="margin-top: 4px;"><span class="local-match-pill">${t("local_match_badge")}</span></div>` : ""}
              <div style="font-size: 0.82rem; color: var(--text-muted); margin-top: 4px;">
                ⭐ ${ag.rating} • ${ag.verified_lots_count} ${t("agent_lots_lbl")} •
                <a href="tel:${cleanPhone}" style="color: var(--brand-emerald); font-weight: 700;">${escapeHtml(ag.phone)}</a>
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function renderAssignedAgentCard() {
    const wrapper = $("#agentResultWrapper");
    const container = $("#assignedAgentCard");
    if (!wrapper || !container) return;

    if (!state.lastAssignment) {
      wrapper.classList.remove("visible");
      return;
    }

    const { submission, pool, assigned_agent: ag } = state.lastAssignment;
    const name = state.lang === "hi" ? ag.name_hi : ag.name_en;
    const village = state.lang === "hi" ? ag.assigned_village_hi : ag.assigned_village_en;
    const cropName = state.lang === "hi" ? submission.crop_name_hi : submission.crop_name_en;
    const nextStep = state.lang === "hi" ? ag.next_step_hi : ag.next_step_en;
    const cleanPhone = ag.phone.replace(/[^\d+]/g, "");
    const waDigits = ag.whatsapp_number.replace(/[^\d]/g, "");

    container.innerHTML = `
      <div style="display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; margin-bottom: 16px;">
        <span class="section-badge" style="margin-bottom: 0;">${t("agent_assigned_badge")}</span>
        <span style="font-size: 0.88rem; font-weight: 700; color: var(--text-muted);">
          ${t("agent_tracking_lbl")} ${escapeHtml(submission.tracking_code)} •
          ${t("agent_pool_joined_lbl")} ${escapeHtml(pool.pool_code)} (${formatNumber(pool.current_quantity_kg)} / ${formatNumber(pool.target_quantity_kg)} kg)
        </span>
      </div>

      <div class="agent-card-grid">
        <div class="agent-avatar" style="background: ${ag.avatar_color};">${escapeHtml(ag.avatar_initials)}</div>
        <div>
          <h3 style="font-size: 1.35rem;">${escapeHtml(name)}</h3>
          <div style="color: var(--text-secondary); font-weight: 600; margin: 4px 0;">
            📍 ${escapeHtml(village)} • 🌾 ${submission.quantity_kg} kg ${escapeHtml(cropName)}
          </div>
          <div style="font-size: 0.9rem; color: var(--text-muted);">
            ⭐ ${ag.rating} • ${t("agent_exp_lbl")}: ${ag.experience_years} ${t("agent_years")} •
            ${ag.verified_lots_count} ${t("agent_lots_lbl")} • 📞 ${escapeHtml(ag.phone)}
          </div>
        </div>
        <div class="agent-actions">
          <a href="tel:${cleanPhone}" class="btn btn-primary" style="min-height: 44px; padding: 8px 18px;">
            📞 <span>${t("agent_call_btn")}</span>
          </a>
          <a href="https://wa.me/${waDigits}" target="_blank" rel="noopener noreferrer" class="btn btn-whatsapp" style="min-height: 44px; padding: 8px 18px;">
            💬 <span>${t("agent_wa_btn")}</span>
          </a>
        </div>
      </div>

      <div class="next-steps-box">
        <strong style="display: block; margin-bottom: 4px;">📋 ${t("agent_next_title")}</strong>
        <p style="font-size: 0.94rem; color: var(--text-secondary);">${escapeHtml(nextStep)}</p>
      </div>
    `;
    wrapper.classList.add("visible");
  }

  // -------------------- Corporate Buyer Dashboard --------------------
  function renderBuyerCropFilter() {
    const sel = $("#buyerCropFilter");
    if (!sel) return;
    const prev = sel.value || "all";
    sel.innerHTML = [
      `<option value="all">${t("buyer_all_crops")}</option>`,
      ...state.crops.map((c) => {
        const label = state.lang === "hi" ? `${c.emoji} ${c.name_hi}` : `${c.emoji} ${c.name_en}`;
        return `<option value="${c.key}">${escapeHtml(label)}</option>`;
      }),
    ].join("");
    sel.value = prev;
  }

  function qualityLabel(q) {
    if (q === "verified_grade_a") return `✅ ${t("qual_grade_a")}`;
    if (q === "verified_organic") return `🌿 ${t("qual_organic")}`;
    return `⏳ ${t("qual_pending")}`;
  }

  async function fetchFilteredBuyerLots() {
    const params = new URLSearchParams();
    const search = ($("#buyerSearchInput")?.value || "").trim();
    const crop = $("#buyerCropFilter")?.value || "all";
    const region = $("#buyerRegionFilter")?.value || "all";
    const quality = $("#buyerQualityFilter")?.value || "all";

    if (search) params.set("search", search);
    if (crop !== "all") params.set("crop_type", crop);
    if (region !== "all") params.set("region", region);
    if (quality !== "all") params.set("quality_status", quality);

    const res = await apiGet(`/api/buyer/lots?${params.toString()}`);
    state.buyerLots = res.lots || [];
    renderBuyerLots();
  }

  function renderBuyerLots() {
    const grid = $("#buyerLotsGrid");
    if (!grid) return;

    if (!state.buyerLots.length) {
      grid.innerHTML = `<div class="interactive-card" style="padding: 28px; grid-column: 1/-1; text-align: center; color: var(--text-muted);">No matching pooled lots found.</div>`;
      return;
    }

    grid.innerHTML = state.buyerLots
      .map((lot) => {
        const cropName = state.lang === "hi" ? lot.crop_name_hi : lot.crop_name_en;
        const clusterLoc = state.lang === "hi"
          ? `${lot.village_name_hi}, ${lot.state_hi}`
          : `${lot.village_name_en}, ${lot.state_en}`;
        const isSold = lot.status === "sold";

        return `
          <article class="interactive-card buyer-lot-card">
            <div class="pool-card-top">
              <div>
                <div class="pool-crop-badge">${lot.crop_emoji} ${escapeHtml(cropName)}</div>
                <div style="font-size: 0.84rem; color: var(--text-muted);">${lot.pool_code} • 🔒 ${lot.farmer_count} ${t("pool_farmers_anon")}</div>
              </div>
              ${statusBadgeHtml(lot.status)}
            </div>

            <div class="lot-specs">
              <div>
                <span>${t("buyer_available_qty")}</span>
                <strong>${formatNumber(lot.current_quantity_kg)} kg</strong>
              </div>
              <div>
                <span>${t("buyer_direct_price")}</span>
                <strong style="color: var(--brand-emerald);">₹${lot.price_per_kg_inr}/kg</strong>
              </div>
              <div>
                <span>${t("buyer_cluster_loc")}</span>
                <strong>${escapeHtml(clusterLoc)}</strong>
              </div>
              <div>
                <span>${t("buyer_quality_lbl")}</span>
                <strong>${qualityLabel(lot.quality_status)}</strong>
              </div>
            </div>

            <button
              type="button"
              class="btn ${isSold ? "btn-outline" : "btn-gold"}"
              style="width: 100%; margin-top: auto;"
              ${isSold ? "disabled" : ""}
              data-book-lot="${lot.id}"
            >
              <span>${isSold ? "✓" : "📦"}</span>
              <span>${isSold ? t("buyer_already_sold") : t("buyer_place_order")}</span>
              ${isSold ? "" : '<span class="btn-arrow">→</span>'}
            </button>
          </article>
        `;
      })
      .join("");

    grid.querySelectorAll("[data-book-lot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lotId = Number(btn.getAttribute("data-book-lot"));
        const lot = state.buyerLots.find((l) => l.id === lotId);
        if (lot) openOrderModal(lot);
      });
    });
  }

  function renderBuyerOrders() {
    const tbody = $("#ordersTableBody");
    if (!tbody) return;

    tbody.innerHTML = state.buyerOrders
      .map((ord) => {
        const cropName = state.lang === "hi" ? ord.crop_name_hi : ord.crop_name_en;
        return `
          <tr>
            <td><strong>${escapeHtml(ord.order_code)}</strong></td>
            <td>${escapeHtml(ord.buyer_company)}</td>
            <td>${ord.crop_emoji} ${escapeHtml(cropName)} (${escapeHtml(ord.pool_code)})</td>
            <td>${formatNumber(ord.ordered_kg)} kg</td>
            <td style="font-weight: 700; color: var(--brand-emerald);">₹${formatNumber(ord.total_amount_inr)}</td>
            <td>${escapeHtml(ord.delivery_city)}</td>
            <td><span class="status-pill status-ready">${escapeHtml(ord.status)}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  // -------------------- Modals (Order Auto-Fill + WhatsApp Bot) --------------------
  function renderOrderEscrowPreview() {
    const box = $("#orderEscrowPreview");
    const lot = state.activeOrderLot;
    if (!box || !lot) return;
    const qty = Math.max(0, Number($("#orderQtyKg")?.value || 0));
    const total = Math.round(qty * lot.price_per_kg_inr);
    const p50 = Math.round(total * 0.50);
    const p30 = Math.round(total * 0.30);
    const p20 = Math.max(0, total - p50 - p30);
    box.innerHTML = `
      <strong style="display: block; font-size: 0.88rem; margin-bottom: 6px;">💳 ${t("escrow_modal_title")}</strong>
      <div class="mulya-rows" style="font-size: 0.84rem;">
        <div class="mulya-row"><span>${t("escrow_50_now")}</span><strong style="color: var(--brand-emerald);">₹${formatNumber(p50)}</strong></div>
        <div class="mulya-row deduction"><span>${t("escrow_30_load")}</span><span>₹${formatNumber(p30)}</span></div>
        <div class="mulya-row deduction"><span>${t("escrow_20_del")}</span><span>₹${formatNumber(p20)}</span></div>
      </div>
    `;
  }

  function openOrderModal(lot) {
    state.activeOrderLot = lot;
    $("#orderPoolId").value = lot.id;
    const cropName = state.lang === "hi" ? lot.crop_name_hi : lot.crop_name_en;
    const loc = state.lang === "hi" ? lot.village_name_hi : lot.village_name_en;
    $("#orderLotSummary").textContent = `${lot.crop_emoji} ${cropName} (${lot.pool_code}) — ${loc} • ${formatNumber(lot.current_quantity_kg)} kg @ ₹${lot.price_per_kg_inr}/kg`;
    $("#orderQtyKg").max = lot.current_quantity_kg;
    $("#orderQtyKg").value = Math.min(1000, lot.current_quantity_kg);
    renderOrderEscrowPreview();

    // Auto-fill Buyer personal/company details & saved location if logged in
    const buyerBadge = $("#buyerAutofillBadge");
    if (state.user) {
      if ($("#buyerCompany")) $("#buyerCompany").value = state.user.company_name || `${state.user.full_name} Enterprises`;
      if ($("#contactPerson")) $("#contactPerson").value = state.user.full_name || "";
      if ($("#buyerPhone")) $("#buyerPhone").value = state.user.phone || "";
      if ($("#buyerEmail")) $("#buyerEmail").value = state.user.email || "";
      const hub = [state.user.village, state.user.state].filter(Boolean).join(", ");
      if ($("#deliveryCity") && hub) $("#deliveryCity").value = hub;
      if (buyerBadge) buyerBadge.style.display = "block";
    } else if (buyerBadge) {
      buyerBadge.style.display = "none";
    }

    $("#orderModal").classList.add("open");
  }

  function openWaModal() {
    if (state.waMessages.length === 0) {
      state.waMessages.push({
        sender: "bot",
        hi: "🙏 नमस्ते! KhetSetu WhatsApp सेवा में स्वागत है।\nअपनी फसल जोड़ने के लिए बस लिखें:\n👉 '500 kg aloo' या '2 quintal gehu, Sehore'",
        en: "🙏 Namaste! Welcome to KhetSetu WhatsApp Bot.\nTo register your crop privately, simply type:\n👉 '500 kg aloo' or '2 quintal wheat, Sehore'",
      });
    }
    renderWaChatHistory();
    $("#waModal").classList.add("open");
    setTimeout(() => $("#waChatInput")?.focus(), 120);
  }

  function renderWaChatHistory() {
    const box = $("#waChatBody");
    if (!box) return;
    box.innerHTML = state.waMessages
      .map((m) => {
        const text = m.sender === "farmer" ? m.text : (state.lang === "hi" ? m.hi : m.en);
        return `<div class="wa-chat-msg ${m.sender}">${escapeHtml(text)}</div>`;
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  async function sendWaMessage(text) {
    const trimmed = (text || "").trim();
    if (!trimmed) return;

    state.waMessages.push({ sender: "farmer", text: trimmed });
    renderWaChatHistory();

    try {
      const res = await apiPost("/webhook/whatsapp", {
        from: state.waPhone,
        body: trimmed,
        profile_name: state.user?.full_name || "किसान साथी",
        village: state.user?.village || "",
      });
      state.waMessages.push({ sender: "bot", hi: res.reply_hi, en: res.reply_en });
      renderWaChatHistory();

      if (res.status === "registered" && res.registration) {
        state.lastAssignment = res.registration;
        await loadAllData();
        showToast(state.lang === "hi" ? "WhatsApp से फसल पूल में जुड़ गई!" : "Crop registered via WhatsApp!");
      }
    } catch (err) {
      showToast(err.message);
    }
  }

  // -------------------- Event Bindings --------------------
  function bindEvents() {
    $("#themeToggleBtn")?.addEventListener("click", () => {
      applyTheme(state.theme === "light" ? "dark" : "light");
    });

    $("#langToggleBtn")?.addEventListener("click", () => {
      applyLanguage(state.lang === "hi" ? "en" : "hi");
    });

    $("#hamburgerBtn")?.addEventListener("click", () => {
      $("#mobileMenu")?.classList.toggle("open");
    });
    $$("#mobileMenu a").forEach((a) => {
      a.addEventListener("click", () => $("#mobileMenu")?.classList.remove("open"));
    });

    // Gate B2B Buyer Dashboard links: if not logged in as buyer, prompt login/register as buyer
    $$(".buyer-entry-link").forEach((el) => {
      el.addEventListener("click", (e) => {
        if (!state.user || state.user.role !== "buyer") {
          e.preventDefault();
          openAuthModal("login");
          showToast(
            state.lang === "hi"
              ? "🔒 B2B खरीदार डैशबोर्ड देखने के लिए कृपया कंपनी खरीदार (Buyer) के रूप में लॉगिन करें।"
              : "🔒 Please login as a Corporate Buyer to access the B2B Buyer Dashboard."
          );
        }
      });
    });

    // Auth Modal Events
    $("#closeAuthModal")?.addEventListener("click", () => $("#authModal")?.classList.remove("open"));
    $("#authModal")?.addEventListener("click", (e) => {
      if (e.target.id === "authModal") $("#authModal").classList.remove("open");
    });
    $("#tabLoginBtn")?.addEventListener("click", () => switchAuthTab("login"));
    $("#tabRegisterBtn")?.addEventListener("click", () => switchAuthTab("register"));

    $$("[data-reg-role]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.regRole = btn.getAttribute("data-reg-role");
        $$("[data-reg-role]").forEach((b) => b.classList.toggle("active", b === btn));
        const compGroup = $("#regCompanyGroup");
        const compInput = $("#regCompanyName");
        if (compGroup) compGroup.style.display = state.regRole === "buyer" ? "flex" : "none";
        if (compInput) compInput.required = state.regRole === "buyer";
      });
    });

    // 3-letter Location Autocomplete in Register Form
    setupLocationAutocomplete($("#regLocationSearch"), $("#regLocationDropdown"), (loc) => {
      if ($("#regLocationSearch")) $("#regLocationSearch").value = loc.label;
      if ($("#regVillage")) $("#regVillage").value = loc.village;
      if ($("#regDistrict")) $("#regDistrict").value = loc.district;
      if ($("#regState")) $("#regState").value = loc.state;
      moveMapPin(loc.lat, loc.lng, 11);
    });

    // 3-letter Location Autocomplete in Farmer Crop Form
    setupLocationAutocomplete($("#farmerVillage"), $("#farmerVillageDropdown"), (loc) => {
      if ($("#farmerVillage")) $("#farmerVillage").value = loc.village;
      if ($("#farmerDistrict")) $("#farmerDistrict").value = loc.district;
    });

    // GPS Button
    $("#useGpsBtn")?.addEventListener("click", () => {
      if (!navigator.geolocation) {
        showToast(state.lang === "hi" ? "ब्राउज़र में GPS उपलब्ध नहीं है।" : "GPS not available in browser.");
        return;
      }
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          const { latitude, longitude } = pos.coords;
          moveMapPin(latitude, longitude, 12);
          try {
            const res = await apiGet(`/api/locations/reverse?lat=${latitude}&lng=${longitude}`);
            const loc = res.location;
            if ($("#regVillage")) $("#regVillage").value = loc.village;
            if ($("#regDistrict")) $("#regDistrict").value = loc.district;
            if ($("#regState")) $("#regState").value = loc.state;
            if ($("#regLocationSearch")) $("#regLocationSearch").value = loc.label;
          } catch (_e) {}
        },
        () => {
          showToast(state.lang === "hi" ? "GPS अनुमति नहीं मिली — कृपया मैप पर क्लिक करें या 3 अक्षर लिखें।" : "GPS blocked — click on map or type 3 letters.");
        },
        { timeout: 6000 }
      );
    });

    // Login Submit
    $("#loginForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await apiPost("/api/auth/login", {
          identifier: $("#loginIdentifier").value,
          password: $("#loginPassword").value,
        });
        setSession(res.token, res.user);
        state.poolScope = "local";
        state.agentScope = "local";
        await fetchPersonalDashboard();
        await loadAllData();
        renderPersonalDashboard();
        forceAutofillFarmerForm();
        $("#authModal")?.classList.remove("open");
        showToast(
          state.lang === "hi"
            ? `✅ स्वागत है ${res.user.full_name}! डैशबोर्ड तैयार है।`
            : `✅ Welcome ${res.user.full_name}! Dashboard ready.`
        );
        const dest = res.user.role === "agent" ? "#agent-dashboard" : "#my-dashboard";
        $(dest)?.scrollIntoView({ behavior: "smooth" });
      } catch (err) {
        showToast(err.message);
      }
    });

    // Demo Logins
    async function runDemoLogin(identifier, password) {
      try {
        const res = await apiPost("/api/auth/login", { identifier, password });
        setSession(res.token, res.user);
        state.poolScope = "local";
        state.agentScope = "local";
        await fetchPersonalDashboard();
        await loadAllData();
        renderPersonalDashboard();
        forceAutofillFarmerForm();
        $("#authModal")?.classList.remove("open");
        showToast(
          state.lang === "hi"
            ? `✅ डेमो लॉगिन सफल: ${res.user.full_name}`
            : `✅ Demo login successful: ${res.user.full_name}`
        );
        const dest = res.user.role === "agent" ? "#agent-dashboard" : "#my-dashboard";
        $(dest)?.scrollIntoView({ behavior: "smooth" });
      } catch (err) {
        showToast(err.message);
      }
    }

    $("#demoFarmerLoginBtn")?.addEventListener("click", () => runDemoLogin("ramlal.kisan@gmail.com", "kisan123"));
    $("#demoBuyerLoginBtn")?.addEventListener("click", () => runDemoLogin("ananya.freshcart@gmail.com", "buyer123"));
    $("#demoAgentLoginBtn")?.addEventListener("click", () => runDemoLogin("rajesh.agent@khetsetu.in", "agent123"));

    // Registration OTP Verification Handlers
    function resetRegOtpState() {
      state.regOtpVerified = false;
      state.regOtpTarget = "";
      if ($("#regOtpVerifiedBadge")) $("#regOtpVerifiedBadge").style.display = "none";
      if ($("#regOtpVerifyRow")) $("#regOtpVerifyRow").style.display = "none";
      if ($("#regOtpDemoBanner")) $("#regOtpDemoBanner").style.display = "none";
      if ($("#regOtpInput")) $("#regOtpInput").value = "";
    }

    $("#regEmail")?.addEventListener("input", resetRegOtpState);
    $("#regPhone")?.addEventListener("input", resetRegOtpState);

    $("#sendRegOtpBtn")?.addEventListener("click", async () => {
      const email = ($("#regEmail")?.value || "").trim();
      const phone = ($("#regPhone")?.value || "").trim();
      try {
        const res = await apiPost("/api/auth/send-otp", { email, phone });
        state.regOtpTarget = res.target;
        state.regOtpVerified = false;
        if ($("#regOtpVerifyRow")) $("#regOtpVerifyRow").style.display = "grid";
        if ($("#regOtpVerifiedBadge")) $("#regOtpVerifiedBadge").style.display = "none";
        if ($("#regOtpDemoBanner")) {
          if (res.demo_otp) {
            const ch = res.channel === "phone" ? "SMS" : "Gmail";
            $("#regOtpDemoBanner").textContent =
              state.lang === "hi"
                ? `📩 ${ch} पर OTP भेजा गया (${res.target}) • डेमो OTP: ${res.demo_otp}`
                : `📩 OTP sent via ${ch} (${res.target}) • Demo OTP: ${res.demo_otp}`;
            $("#regOtpDemoBanner").style.display = "block";
          } else {
            $("#regOtpDemoBanner").style.display = "none";
          }
        }
        $("#regOtpInput")?.focus();
        showToast(state.lang === "hi" ? `📩 OTP भेजा गया (${res.target})` : `📩 OTP sent to ${res.target}`);

        // Resend cooldown timer (30s)
        const btn = $("#sendRegOtpBtn");
        if (btn) {
          clearInterval(state.regOtpTimer);
          let secs = 30;
          btn.disabled = true;
          btn.textContent = `${t("btn_resend_otp")} (${secs}s)`;
          state.regOtpTimer = setInterval(() => {
            secs -= 1;
            if (secs <= 0) {
              clearInterval(state.regOtpTimer);
              btn.disabled = false;
              btn.textContent = t("btn_resend_otp");
            } else {
              btn.textContent = `${t("btn_resend_otp")} (${secs}s)`;
            }
          }, 1000);
        }
      } catch (err) {
        showToast(err.message);
      }
    });

    $("#verifyRegOtpBtn")?.addEventListener("click", async () => {
      const code = ($("#regOtpInput")?.value || "").trim();
      if (!state.regOtpTarget || code.length !== 6) {
        showToast(state.lang === "hi" ? "कृपया 6 अंकों का OTP दर्ज करें।" : "Please enter the 6-digit OTP.");
        return;
      }
      try {
        await apiPost("/api/auth/verify-otp", { target: state.regOtpTarget, otp_code: code });
        state.regOtpVerified = true;
        if ($("#regOtpVerifiedBadge")) $("#regOtpVerifiedBadge").style.display = "block";
        if ($("#regOtpVerifyRow")) $("#regOtpVerifyRow").style.display = "none";
        showToast(t("otp_verified_msg"));
      } catch (err) {
        showToast(err.message);
      }
    });

    // Register Submit
    $("#registerForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const otpTyped = ($("#regOtpInput")?.value || "").trim();
      if (!state.regOtpVerified && otpTyped.length !== 6) {
        showToast(`⚠️ ${t("otp_required_toast")}`);
        return;
      }
      try {
        const res = await apiPost("/api/auth/register", {
          role: state.regRole,
          full_name: $("#regFullName").value,
          company_name: $("#regCompanyName")?.value || "",
          email: $("#regEmail").value,
          phone: $("#regPhone").value,
          password: $("#regPassword").value,
          otp_code: otpTyped,
          village: $("#regVillage").value,
          district: $("#regDistrict").value,
          state: $("#regState").value,
          latitude: state.regCoords.lat,
          longitude: state.regCoords.lng,
          address_label: `${$("#regVillage").value}, ${$("#regDistrict").value}, ${$("#regState").value}`,
        });
        setSession(res.token, res.user);
        state.poolScope = "local";
        state.agentScope = "local";
        await fetchPersonalDashboard();
        await loadAllData();
        renderPersonalDashboard();
        forceAutofillFarmerForm();
        $("#authModal")?.classList.remove("open");
        e.target.reset();
        resetRegOtpState();
        showToast(
          state.lang === "hi"
            ? `🎉 खाता बन गया! आपका डेटा व लोकेशन सेव है।`
            : `🎉 Account created! Profile & map location saved.`
        );
        $("#my-dashboard")?.scrollIntoView({ behavior: "smooth" });
      } catch (err) {
        showToast(err.message);
      }
    });

    // Crop dropdown, chips & live Expected Mulya inputs
    $("#cropSelect")?.addEventListener("change", (e) => selectCropInForm(e.target.value));
    $("#cropQty")?.addEventListener("input", renderExpectedMulya);
    $("#qtyUnit")?.addEventListener("change", () => {
      const qtyEl = $("#cropQty");
      if (qtyEl) {
        const isQuintal = $("#qtyUnit")?.value === "quintal";
        qtyEl.min = isQuintal ? "2" : "200";
        qtyEl.max = isQuintal ? "1000" : "100000";
      }
      renderExpectedMulya();
    });

    // Farmer Web Form Submit
    $("#farmerCropForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const rawQty = Number($("#cropQty").value || 0);
      const unit = $("#qtyUnit").value;
      const qtyKg = unit === "quintal" ? Math.round(rawQty * 100) : Math.round(rawQty);

      if (qtyKg < 200) {
        showToast(`⚠️ ${t("qty_min_error")}`);
        return;
      }

      try {
        const result = await apiPost("/api/farmers/crops", {
          farmer_name: $("#farmerName").value,
          phone: $("#farmerPhone").value,
          village: $("#farmerVillage").value,
          district: $("#farmerDistrict").value,
          crop_type: $("#cropSelect").value,
          quantity_kg: qtyKg,
          expected_ready_date: $("#readyDate").value,
          source: "web",
        });

        state.lastAssignment = result;
        if (state.user) await fetchPersonalDashboard();
        await loadAllData();
        renderAssignedAgentCard();
        $("#agentResultWrapper")?.scrollIntoView({ behavior: "smooth", block: "center" });
        showToast(
          state.lang === "hi"
            ? "✅ आपकी फसल गोपनीय पूल में जुड़ गई और क्षेत्र एजेंट नियुक्त हो गया!"
            : "✅ Crop privately pooled and local Area Agent assigned!"
        );
        e.target.reset();
        selectCropInForm("potato");
        forceAutofillFarmerForm();
      } catch (err) {
        showToast(err.message);
      }
    });

    // WhatsApp Triggers
    $("#heroWhatsappBtn")?.addEventListener("click", openWaModal);
    $("#openWaModalCardBtn")?.addEventListener("click", openWaModal);
    $("#waFab")?.addEventListener("click", openWaModal);
    $("#footerWaLink")?.addEventListener("click", (e) => {
      e.preventDefault();
      openWaModal();
    });
    $("#closeWaModal")?.addEventListener("click", () => $("#waModal")?.classList.remove("open"));
    $("#waModal")?.addEventListener("click", (e) => {
      if (e.target.id === "waModal") $("#waModal").classList.remove("open");
    });

    $("#waChatForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const input = $("#waChatInput");
      const val = input.value;
      input.value = "";
      sendWaMessage(val);
    });

    $$(".wa-sample-chip").forEach((chip) => {
      chip.addEventListener("click", () => sendWaMessage(chip.getAttribute("data-msg")));
    });

    // Corporate Buyer Filters
    $("#buyerSearchInput")?.addEventListener("input", fetchFilteredBuyerLots);
    $("#buyerCropFilter")?.addEventListener("change", fetchFilteredBuyerLots);
    $("#buyerRegionFilter")?.addEventListener("change", fetchFilteredBuyerLots);
    $("#buyerQualityFilter")?.addEventListener("change", fetchFilteredBuyerLots);

    // Order Modal & Crop Insights Modal
    $("#closeInsightsModal")?.addEventListener("click", () => $("#cropInsightsModal")?.classList.remove("open"));
    $("#cropInsightsModal")?.addEventListener("click", (e) => {
      if (e.target.id === "cropInsightsModal") $("#cropInsightsModal").classList.remove("open");
    });
    $("#closeOrderModal")?.addEventListener("click", () => $("#orderModal")?.classList.remove("open"));
    $("#orderQtyKg")?.addEventListener("input", renderOrderEscrowPreview);
    $("#orderModal")?.addEventListener("click", (e) => {
      if (e.target.id === "orderModal") $("#orderModal").classList.remove("open");
    });

    $("#buyerOrderForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await apiPost("/api/buyer/orders", {
          pool_id: Number($("#orderPoolId").value),
          buyer_company: $("#buyerCompany").value,
          contact_person: $("#contactPerson").value,
          buyer_phone: $("#buyerPhone").value,
          buyer_email: $("#buyerEmail").value,
          ordered_kg: Number($("#orderQtyKg").value),
          delivery_city: $("#deliveryCity").value,
          notes: $("#orderNotes").value,
        });

        $("#orderModal").classList.remove("open");
        e.target.reset();
        if (state.user) await fetchPersonalDashboard();
        await loadAllData();
        showToast(
          state.lang === "hi"
            ? `✅ थोक ऑर्डर ${res.order.order_code} कन्फर्म हो गया!`
            : `✅ Bulk order ${res.order.order_code} confirmed!`
        );
      } catch (err) {
        showToast(err.message);
      }
    });

    const readyDateInput = $("#readyDate");
    if (readyDateInput && !readyDateInput.value) {
      const d = new Date(Date.now() + 5 * 86400000);
      readyDateInput.value = d.toISOString().split("T")[0];
    }
  }

  // -------------------- Initialize --------------------
  (async function init() {
    applyTheme(state.theme);
    bindEvents();
    await restoreSessionAndDashboard();
    await loadAllData();
  })();
})();
