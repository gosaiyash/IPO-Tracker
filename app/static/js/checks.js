/**
 * Allotment Check Workflow & Real-Time Batch Progress Module.
 */
const Checks = {
  currentIpo: null,
  activeBatchId: null,
  pollingInterval: null,
  activeFilter: "ALL",

  init() {
    this.bindEvents();
  },

  bindEvents() {
    // Select All Checkbox
    const selectAll = document.getElementById("check-select-all");
    if (selectAll) {
      selectAll.addEventListener("change", (e) => {
        const checked = e.target.checked;
        document.querySelectorAll(".pan-checkbox-item").forEach(cb => {
          cb.checked = checked;
        });
        this.updateSelectionCount();
      });
    }

    // Modal close & cancel
    const closeBtn = document.getElementById("modal-check-close");
    const cancelBtn = document.getElementById("btn-cancel-check");
    if (closeBtn) closeBtn.addEventListener("click", () => this.closeCheckModal());
    if (cancelBtn) cancelBtn.addEventListener("click", () => this.closeCheckModal());

    // Confirm start check button
    const startBtn = document.getElementById("btn-confirm-start-check");
    if (startBtn) {
      startBtn.addEventListener("click", () => this.startBatch());
    }

    // Batch Actions: Pause & Cancel
    const pauseBtn = document.getElementById("btn-batch-pause");
    const batchCancelBtn = document.getElementById("btn-batch-cancel");
    if (pauseBtn) pauseBtn.addEventListener("click", () => this.togglePauseBatch());
    if (batchCancelBtn) batchCancelBtn.addEventListener("click", () => this.cancelActiveBatch());

    // Status Filter Pills
    document.querySelectorAll("#batch-status-filters .pill").forEach(p => {
      p.addEventListener("click", (e) => {
        document.querySelectorAll("#batch-status-filters .pill").forEach(el => el.classList.remove("active"));
        e.target.classList.add("active");
        this.activeFilter = e.target.getAttribute("data-filter");
        this.filterResultsTable();
      });
    });
  },

  openCheckModal(ipo) {
    this.currentIpo = ipo;
    const modal = document.getElementById("modal-check-overlay");
    const title = document.getElementById("modal-check-ipo-name");
    const regBadge = document.getElementById("modal-check-registrar");
    const list = document.getElementById("modal-pan-checkbox-list");

    title.innerText = ipo.name;
    regBadge.innerText = ipo.registrar_name;

    const profiles = window.Pans?.profiles?.filter(p => p.is_active) || [];

    if (profiles.length === 0) {
      list.innerHTML = `<p style="padding: 20px; text-align: center; color: var(--text-muted);">No active PAN profiles available. Please activate or add a profile first.</p>`;
      document.getElementById("btn-confirm-start-check").disabled = true;
    } else {
      list.innerHTML = profiles.map(p => `
        <label class="pan-select-item">
          <div style="display: flex; align-items: center; gap: 12px;">
            <input type="checkbox" class="pan-checkbox-item" value="${p.id}" checked>
            <div>
              <strong>${p.display_name || "Unnamed Profile"}</strong>
              <div class="mono-text" style="font-size: 0.8rem; color: var(--text-muted);">${p.masked_pan}</div>
            </div>
          </div>
          <span class="badge badge-success">Ready</span>
        </label>
      `).join("");

      document.querySelectorAll(".pan-checkbox-item").forEach(cb => {
        cb.addEventListener("change", () => this.updateSelectionCount());
      });

      document.getElementById("check-select-all").checked = true;
      document.getElementById("btn-confirm-start-check").disabled = false;
      this.updateSelectionCount();
    }

    modal.classList.add("active");
  },

  closeCheckModal() {
    document.getElementById("modal-check-overlay")?.classList.remove("active");
  },

  updateSelectionCount() {
    const selected = document.querySelectorAll(".pan-checkbox-item:checked");
    const count = selected.length;
    document.getElementById("pan-selection-count").innerText = `${count} profiles selected`;
    document.getElementById("btn-check-count").innerText = count;
    document.getElementById("btn-confirm-start-check").disabled = count === 0;
  },

  async startBatch() {
    if (!this.currentIpo) return;

    const selectedIds = Array.from(document.querySelectorAll(".pan-checkbox-item:checked")).map(cb => parseInt(cb.value));
    if (selectedIds.length === 0) {
      window.Dashboard.showToast("Please select at least one PAN profile.", "warning");
      return;
    }

    try {
      const batch = await API.post("/api/checks", {
        ipo_id: this.currentIpo.id,
        pan_profile_ids: selectedIds
      });

      this.closeCheckModal();
      this.activeBatchId = batch.id;
      window.Dashboard.showToast("Allotment check batch started.", "info");
      window.Dashboard.switchTab("active-batch");
      this.startPolling(batch.id);
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to start batch.", "danger");
    }
  },

  startPolling(batchId) {
    if (this.pollingInterval) clearInterval(this.pollingInterval);

    this.activeBatchId = batchId;
    document.getElementById("batch-live-dot").style.display = "inline-block";
    document.getElementById("batch-actions-bar").style.display = "flex";

    this.pollBatch();
    this.pollingInterval = setInterval(() => this.pollBatch(), 1500);
  },

  async pollBatch() {
    if (!this.activeBatchId) return;

    try {
      const data = await API.get(`/api/batches/${this.activeBatchId}`);
      this.renderBatchStatus(data);

      if (["COMPLETED", "CANCELLED", "CHECK_FAILED", "INTERRUPTED"].includes(data.status)) {
        clearInterval(this.pollingInterval);
        this.pollingInterval = null;
        document.getElementById("batch-live-dot").style.display = "none";
        document.getElementById("batch-actions-bar").style.display = "none";
        window.Dashboard.showToast(`Batch ${data.status.toLowerCase()}.`, data.status === "COMPLETED" ? "success" : "info");
      }
    } catch (e) {
      console.error("Polling batch error:", e);
    }
  },

  renderBatchStatus(data) {
    const regBadge = document.getElementById("batch-registrar-badge");
    if (regBadge) {
      regBadge.innerText = data.registrar_name;
      const regLower = data.registrar_name.toLowerCase();
      regBadge.className = "badge";
      if (regLower.includes("kfin")) regBadge.classList.add("badge-kfin");
      else if (regLower.includes("mufg")) regBadge.classList.add("badge-mufg");
      else if (regLower.includes("bigshare")) regBadge.classList.add("badge-bigshare");
      else regBadge.classList.add("badge-accent");
    }
    document.getElementById("batch-id-text").innerText = data.id.slice(0, 8);

    // Metrics
    document.getElementById("metric-total").innerText = data.total_jobs;
    document.getElementById("metric-completed").innerText = data.completed_jobs;
    document.getElementById("metric-remaining").innerText = data.remaining_jobs;
    document.getElementById("metric-failed").innerText = data.failed_jobs;
    document.getElementById("metric-elapsed").innerText = `${data.elapsed_seconds || 0}s`;

    // Progress Bar
    const total = data.total_jobs || 1;
    const done = (data.completed_jobs + data.failed_jobs);
    const percent = Math.min(100, Math.round((done / total) * 100));

    document.getElementById("batch-progress-bar").style.width = `${percent}%`;
    document.getElementById("batch-progress-percent").innerText = `${percent}%`;

    const statusTextEl = document.getElementById("batch-current-job-text");
    if (data.status === "RUNNING") {
      statusTextEl.innerText = data.current_masked_pan
        ? `Checking PAN ${data.current_masked_pan}...`
        : "Automating browser verification...";
    } else {
      statusTextEl.innerText = `Batch ${data.status}`;
    }

    // Results Table
    this.latestChecks = data.checks || [];
    this.filterResultsTable();
  },

  filterResultsTable() {
    const tbody = document.getElementById("batch-results-tbody");
    if (!tbody || !this.latestChecks) return;

    let checks = this.latestChecks;
    if (this.activeFilter !== "ALL") {
      checks = checks.filter(c => c.status === this.activeFilter);
    }

    if (checks.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 24px;">No checks match this filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = checks.map(c => {
      let statusBadge = "badge-muted";
      if (c.status === "ALLOTTED") statusBadge = "badge-success";
      if (c.status === "NOT_ALLOTTED") statusBadge = "badge-muted";
      if (c.status === "CHECK_FAILED") statusBadge = "badge-danger";
      if (c.status === "MANUAL_VERIFICATION_REQUIRED") statusBadge = "badge-warning";
      if (c.status === "RUNNING") statusBadge = "badge-accent";

      const serverInfo = c.successful_server || c.server_attempted || '—';

      return `
        <tr>
          <td><strong>${c.profile_name || "Profile"}</strong></td>
          <td><span class="mono-text">${c.masked_pan}</span></td>
          <td><span class="badge ${statusBadge}">${c.status}</span></td>
          <td><span style="font-size: 0.78rem;" class="text-muted mono-text">${serverInfo}</span></td>
          <td><span style="font-size: 0.82rem;">${c.result_details || c.sanitized_error || '—'}</span></td>
          <td><span class="text-muted" style="font-size: 0.8rem;">${window.formatTime(c.checked_at)}</span></td>
        </tr>
      `;
    }).join("");
  },

  async togglePauseBatch() {
    if (!this.activeBatchId) return;
    const btn = document.getElementById("btn-batch-pause");
    const isPaused = btn.innerText === "Resume";

    try {
      if (isPaused) {
        await API.post(`/api/batches/${this.activeBatchId}/resume`, {});
        btn.innerText = "Pause";
        window.Dashboard.showToast("Batch resumed.", "info");
      } else {
        await API.post(`/api/batches/${this.activeBatchId}/pause`, {});
        btn.innerText = "Resume";
        window.Dashboard.showToast("Batch paused.", "info");
      }
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to update batch state.", "danger");
    }
  },

  async cancelActiveBatch() {
    if (!this.activeBatchId) return;
    if (!confirm("Are you sure you want to cancel this batch? Any completed checks will be preserved.")) {
      return;
    }

    try {
      await API.post(`/api/batches/${this.activeBatchId}/cancel`, {});
      window.Dashboard.showToast("Cancellation signal sent.", "warning");
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to cancel batch.", "danger");
    }
  },

  async checkActiveBatch() {
    try {
      const batches = await API.get("/api/batches");
      const active = batches.find(b => b.status === "RUNNING" || b.status === "PENDING");
      if (active) {
        this.startPolling(active.id);
      }
    } catch (e) {}
  }
};

window.Checks = Checks;
document.addEventListener("DOMContentLoaded", () => Checks.init());
