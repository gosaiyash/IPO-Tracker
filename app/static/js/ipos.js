/**
 * IPO listings, filtering, and live registrar refresh module.
 */
const Ipos = {
  ipos: [],
  isRefreshing: false,

  init() {
    this.bindEvents();
  },

  bindEvents() {
    // Refresh Button
    const refreshBtn = document.getElementById("btn-refresh-ipos");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => this.triggerRefresh());
    }

    // Search and Filters
    const searchInput = document.getElementById("ipo-search-input");
    if (searchInput) {
      searchInput.addEventListener("input", () => this.render());
    }

    const regFilter = document.getElementById("ipo-registrar-filter");
    if (regFilter) {
      regFilter.addEventListener("change", () => this.render());
    }

    const sortSelect = document.getElementById("ipo-sort-select");
    if (sortSelect) {
      sortSelect.addEventListener("change", () => this.render());
    }

    // Refresh Modal OK
    const modalOk = document.getElementById("btn-refresh-summary-ok");
    const modalClose = document.getElementById("modal-refresh-close");
    if (modalOk) modalOk.addEventListener("click", () => this.closeRefreshModal());
    if (modalClose) modalClose.addEventListener("click", () => this.closeRefreshModal());
  },

  async load() {
    try {
      const data = await API.get("/api/ipos");
      this.ipos = data || [];
      this.render();
      this.updateSyncBanner();
    } catch (e) {
      console.error("Failed to load IPOs:", e);
    }
  },

  updateSyncBanner() {
    const kfinIpos = this.ipos.filter(i => i.registrar_name.toLowerCase().includes("kfin"));
    const mufgIpos = this.ipos.filter(i => i.registrar_name.toLowerCase().includes("mufg"));
    const bigshareIpos = this.ipos.filter(i => i.registrar_name.toLowerCase().includes("bigshare"));

    const kfinTimeEl = document.getElementById("kfin-last-sync");
    const mufgTimeEl = document.getElementById("mufg-last-sync");
    const bigshareTimeEl = document.getElementById("bigshare-last-sync");

    if (kfinIpos.length > 0 && kfinIpos[0].last_successful_refresh_at && kfinTimeEl) {
      kfinTimeEl.innerText = `Last refreshed: ${window.formatTime(kfinIpos[0].last_successful_refresh_at)}`;
    }

    if (mufgIpos.length > 0 && mufgIpos[0].last_successful_refresh_at && mufgTimeEl) {
      mufgTimeEl.innerText = `Last refreshed: ${window.formatTime(mufgIpos[0].last_successful_refresh_at)}`;
    }

    if (bigshareIpos.length > 0 && bigshareIpos[0].last_successful_refresh_at && bigshareTimeEl) {
      bigshareTimeEl.innerText = `Last refreshed: ${window.formatTime(bigshareIpos[0].last_successful_refresh_at)}`;
    }
  },

  render() {
    const container = document.getElementById("ipo-cards-container");
    if (!container) return;

    const searchTerm = (document.getElementById("ipo-search-input")?.value || "").trim().toLowerCase();
    const regFilter = document.getElementById("ipo-registrar-filter")?.value;
    const sortVal = document.getElementById("ipo-sort-select")?.value;

    let filtered = [...this.ipos];

    if (searchTerm) {
      filtered = filtered.filter(i => i.name.toLowerCase().includes(searchTerm));
    }

    if (regFilter) {
      filtered = filtered.filter(i => String(i.registrar_id) === String(regFilter));
    }

    if (sortVal === "name") {
      filtered.sort((a, b) => a.name.localeCompare(b.name));
    } else {
      filtered.sort((a, b) => new Date(b.last_seen_at) - new Date(a.last_seen_at));
    }

    if (filtered.length === 0) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>
          </div>
          <h3>No Matching IPOs</h3>
          <p>Try adjusting your search query, or click "Refresh IPO List" to fetch current options from official registrars.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = filtered.map(ipo => {
      const reg = ipo.registrar_name.toLowerCase();
      let badgeClass = "badge-muted";
      if (reg.includes("kfin")) badgeClass = "badge-kfin";
      else if (reg.includes("mufg")) badgeClass = "badge-mufg";
      else if (reg.includes("bigshare")) badgeClass = "badge-bigshare";
      const availablePans = window.Pans?.profiles?.filter(p => p.is_active).length || 0;

      return `
        <div class="ipo-card">
          <div>
            <div class="ipo-card-header">
              <span class="badge ${badgeClass}">${ipo.registrar_name}</span>
              <span class="badge ${ipo.is_active ? 'badge-success' : 'badge-muted'}">
                ${ipo.is_active ? 'Active' : 'Stale'}
              </span>
            </div>
            <h3 class="ipo-card-title">${ipo.name}</h3>
          </div>

          <div class="ipo-meta-list">
            <div class="ipo-meta-row">
              <span class="ipo-meta-label">Option ID</span>
              <span class="ipo-meta-val mono-text">${ipo.source_option_id}</span>
            </div>
            <div class="ipo-meta-row">
              <span class="ipo-meta-label">Last Discovered</span>
              <span class="ipo-meta-val">${new Date(ipo.last_seen_at).toLocaleDateString()}</span>
            </div>
            <div class="ipo-meta-row">
              <span class="ipo-meta-label">Ready Profiles</span>
              <span class="ipo-meta-val">${availablePans} Active PANs</span>
            </div>
          </div>

          <div class="ipo-card-actions">
            <button class="btn btn-outline btn-sm" onclick="Ipos.viewHistory(${ipo.id})">History</button>
            <button class="btn btn-primary btn-sm" onclick="Ipos.startCheck(${ipo.id})" ${availablePans === 0 ? 'disabled' : ''}>
              Check Allotment
            </button>
          </div>
        </div>
      `;
    }).join("");
  },

  async triggerRefresh() {
    if (this.isRefreshing) return;

    const btn = document.getElementById("btn-refresh-ipos");
    const icon = btn.querySelector("svg");
    const text = document.getElementById("refresh-btn-text");

    this.isRefreshing = true;
    btn.disabled = true;
    icon.classList.add("spinning");
    text.innerText = "Syncing with Registrars...";

    try {
      const summary = await API.post("/api/ipos/refresh", {});
      this.showRefreshModal(summary);
      window.Dashboard.showToast("IPO refresh completed.", "success");
      await this.load();
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to refresh IPO listings.", "danger");
    } finally {
      this.isRefreshing = false;
      btn.disabled = false;
      icon.classList.remove("spinning");
      text.innerText = "Refresh IPO List";
    }
  },

  showRefreshModal(summary) {
    const modal = document.getElementById("modal-refresh-summary-overlay");
    const title = document.getElementById("refresh-summary-title");
    const body = document.getElementById("refresh-summary-body");

    title.innerText = `Refresh ${summary.status}`;

    body.innerHTML = `
      <p style="margin-bottom: 16px; color: var(--text-secondary);">${summary.message}</p>
      <div style="display: flex; flex-direction: column; gap: 12px;">
        ${summary.registrars.map(r => `
          <div style="padding: 14px; border-radius: var(--radius-sm); background-color: var(--bg-surface-elevated); border: 1px solid var(--border-subtle);">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
              <strong>${r.name}</strong>
              <span class="badge ${r.last_refresh_status === 'SUCCESS' ? 'badge-success' : 'badge-danger'}">
                ${r.last_refresh_status}
              </span>
            </div>
            <div style="font-size: 0.82rem; color: var(--text-muted); display: flex; gap: 16px;">
              <span>Discovered: <strong>${r.discovered_count}</strong></span>
              <span>New: <strong>${r.new_count}</strong></span>
              <span>Stale: <strong>${r.stale_count}</strong></span>
            </div>
            ${r.error ? `<p style="margin-top: 8px; color: var(--color-danger); font-size: 0.8rem;">${r.error}</p>` : ''}
          </div>
        `).join("")}
      </div>
    `;

    modal.classList.add("active");
  },

  closeRefreshModal() {
    document.getElementById("modal-refresh-summary-overlay")?.classList.remove("active");
  },

  startCheck(ipoId) {
    const ipo = this.ipos.find(i => i.id === ipoId);
    if (!ipo) return;
    window.Checks.openCheckModal(ipo);
  },

  viewHistory(ipoId) {
    window.Dashboard.switchTab("history");
    window.History.filterByIpo(ipoId);
  }
};

window.Ipos = Ipos;
document.addEventListener("DOMContentLoaded", () => Ipos.init());
