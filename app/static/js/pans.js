/**
 * PAN Profiles management module.
 */
const Pans = {
  profiles: [],

  init() {
    this.bindEvents();
  },

  bindEvents() {
    const addBtn = document.getElementById("btn-add-pan");
    if (addBtn) {
      addBtn.addEventListener("click", () => this.openAddModal());
    }

    const cancelBtn = document.getElementById("btn-cancel-pan");
    if (cancelBtn) {
      cancelBtn.addEventListener("click", () => this.closeAddModal());
    }

    const form = document.getElementById("form-add-pan");
    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        this.savePan();
      });
    }

    const panInput = document.getElementById("pan-input-pan");
    if (panInput) {
      panInput.addEventListener("input", (e) => {
        e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
      });
    }
  },

  async load() {
    try {
      const data = await API.get("/api/pans");
      this.profiles = data || [];
      this.render();
      this.updateBadges();
    } catch (e) {
      console.error("Failed to load PAN profiles:", e);
    }
  },

  updateBadges() {
    const activeCount = this.profiles.filter(p => p.is_active).length;
    const navBadge = document.getElementById("nav-pan-count");
    if (navBadge) navBadge.innerText = activeCount;
  },

  render() {
    const tbody = document.getElementById("pan-table-body");
    if (!tbody) return;

    if (this.profiles.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="5" style="text-align: center; padding: 40px; color: var(--text-muted);">
            No PAN profiles stored yet. Click "Add PAN Profile" above to save your first profile securely.
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = this.profiles.map(p => `
      <tr>
        <td>
          <strong>${p.display_name || "Unnamed Profile"}</strong>
        </td>
        <td>
          <span class="mono-text">${p.masked_pan}</span>
        </td>
        <td>
          <span class="badge ${p.is_active ? 'badge-success' : 'badge-muted'}">
            ${p.is_active ? 'Active' : 'Disabled'}
          </span>
        </td>
        <td>
          <span class="text-muted">${new Date(p.created_at).toLocaleDateString()}</span>
        </td>
        <td class="text-right">
          <button class="btn btn-outline btn-sm" onclick="Pans.toggleActive(${p.id}, ${!p.is_active})">
            ${p.is_active ? 'Disable' : 'Enable'}
          </button>
          <button class="btn btn-danger btn-sm" onclick="Pans.deleteProfile(${p.id}, '${p.display_name || p.masked_pan}')">
            Delete
          </button>
        </td>
      </tr>
    `).join("");
  },

  openAddModal() {
    const modal = document.getElementById("modal-pan-overlay");
    document.getElementById("pan-input-name").value = "";
    document.getElementById("pan-input-pan").value = "";
    modal.classList.add("active");
    document.getElementById("pan-input-name").focus();
  },

  closeAddModal() {
    document.getElementById("modal-pan-overlay")?.classList.remove("active");
  },

  async savePan() {
    const name = document.getElementById("pan-input-name").value.trim();
    const pan = document.getElementById("pan-input-pan").value.trim().toUpperCase();

    const panRegex = /^[A-Z]{5}[0-9]{4}[A-Z]{1}$/;
    if (!panRegex.test(pan)) {
      window.Dashboard.showToast("Invalid PAN format. Must be 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F).", "danger");
      return;
    }

    try {
      await API.post("/api/pans", { display_name: name, pan: pan });
      this.closeAddModal();
      window.Dashboard.showToast("PAN profile encrypted and saved successfully.", "success");
      this.load();
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to save PAN profile.", "danger");
    }
  },

  async toggleActive(profileId, newActiveState) {
    try {
      await API.patch(`/api/pans/${profileId}`, { is_active: newActiveState });
      window.Dashboard.showToast(`Profile ${newActiveState ? 'activated' : 'disabled'}.`, "info");
      this.load();
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to update profile.", "danger");
    }
  },

  async deleteProfile(profileId, name) {
    if (!confirm(`Are you sure you want to delete profile "${name}"? This action cannot be undone.`)) {
      return;
    }

    try {
      await API.delete(`/api/pans/${profileId}`);
      window.Dashboard.showToast("Profile deleted successfully.", "success");
      this.load();
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to delete profile.", "danger");
    }
  }
};

window.Pans = Pans;
document.addEventListener("DOMContentLoaded", () => Pans.init());
