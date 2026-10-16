/**
 * Historical allotment queries and CSV export module.
 */
const History = {
  records: [],
  selectedIpoId: null,

  init() {
    this.bindEvents();
  },

  bindEvents() {
    const exportBtn = document.getElementById("btn-export-csv");
    if (exportBtn) {
      exportBtn.addEventListener("click", () => this.exportCsv());
    }
  },

  async load() {
    try {
      let url = "/api/history?limit=100";
      if (this.selectedIpoId) {
        url += `&ipo_id=${this.selectedIpoId}`;
      }
      const data = await API.get(url);
      this.records = data || [];
      this.render();
    } catch (e) {
      console.error("Failed to load history:", e);
    }
  },

  filterByIpo(ipoId) {
    this.selectedIpoId = ipoId;
    this.load();
  },

  render() {
    const tbody = document.getElementById("history-table-tbody");
    if (!tbody) return;

    if (this.records.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="9" style="text-align: center; padding: 40px; color: var(--text-muted);">
            No historical allotment checks recorded yet. Run a check from the Dashboard to see results here.
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = this.records.map(r => {
      let statusBadge = "badge-muted";
      if (r.status === "ALLOTTED") statusBadge = "badge-success";
      if (r.status === "NOT_ALLOTTED") statusBadge = "badge-muted";
      if (r.status === "CHECK_FAILED") statusBadge = "badge-danger";
      if (r.status === "MANUAL_VERIFICATION_REQUIRED") statusBadge = "badge-warning";

      const regLower = r.registrar_name.toLowerCase();
      let regBadge = "badge-muted";
      if (regLower.includes("kfin")) regBadge = "badge-kfin";
      else if (regLower.includes("mufg")) regBadge = "badge-mufg";
      else if (regLower.includes("bigshare")) regBadge = "badge-bigshare";

      const serverInfo = r.successful_server || r.server_attempted || r.source_url || '—';

      return `
        <tr>
          <td><span class="mono-text" style="font-size: 0.8rem;">${window.formatDateTime(r.checked_at || r.created_at)}</span></td>
          <td><strong>${r.ipo_name}</strong></td>
          <td><span class="badge ${regBadge}">${r.registrar_name}</span></td>
          <td><span class="mono-text text-muted" style="font-size: 0.78rem;">${serverInfo}</span></td>
          <td>${r.profile_name || 'Profile'}</td>
          <td><span class="mono-text">${r.masked_pan}</span></td>
          <td><span class="badge ${statusBadge}">${r.status}</span></td>
          <td><span style="font-size: 0.82rem;">${r.result_details || r.sanitized_error || '—'}</span></td>
          <td class="text-right">
            <button class="btn btn-outline btn-sm" onclick="History.deleteRecord('${r.id}')">Delete</button>
          </td>
        </tr>
      `;
    }).join("");
  },

  async exportCsv() {
    try {
      let url = "/api/history/export";
      if (this.selectedIpoId) {
        url += `?ipo_id=${this.selectedIpoId}`;
      }
      const blob = await API.get(url);
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = `ipo_allotment_history_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
      window.Dashboard.showToast("CSV exported with masked PANs.", "success");
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to export CSV.", "danger");
    }
  },

  async deleteRecord(checkId) {
    if (!confirm("Are you sure you want to delete this historical record?")) {
      return;
    }

    try {
      await API.delete(`/api/history/${checkId}`);
      window.Dashboard.showToast("Record deleted.", "info");
      this.load();
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to delete record.", "danger");
    }
  }
};

window.History = History;
document.addEventListener("DOMContentLoaded", () => History.init());
