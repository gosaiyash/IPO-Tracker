/**
 * PAN Profiles management module.
 * Provides complete CRUD operations for PAN cards:
 * - Create: Encrypt & store new PAN
 * - Read: List profiles, unmask/reveal PAN, view decrypted PAN on edit
 * - Update: Modify display name, active status, and edit PAN number directly
 * - Delete: Remove PAN profile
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

    const closeBtn = document.getElementById("modal-pan-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => this.closeAddModal());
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

    tbody.innerHTML = this.profiles.map(p => {
      const safeName = (p.display_name || p.masked_pan).replace(/'/g, "\\'");
      return `
      <tr>
        <td>
          <strong>${p.display_name || "Unnamed Profile"}</strong>
        </td>
        <td>
          <div style="display: inline-flex; align-items: center; gap: 8px;">
            <span class="mono-text" id="pan-display-${p.id}">${p.masked_pan}</span>
            <button class="btn btn-outline btn-sm" style="padding: 1px 6px; font-size: 0.75rem; border-radius: 4px;" onclick="Pans.toggleReveal(${p.id})" title="Click to view/hide full PAN">
              👁
            </button>
          </div>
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
          <button class="btn btn-outline btn-sm" onclick="Pans.openEditModal(${p.id})" title="Edit Profile Details or PAN">
            Edit
          </button>
          <button class="btn btn-outline btn-sm" onclick="Pans.toggleActive(${p.id}, ${!p.is_active})">
            ${p.is_active ? 'Disable' : 'Enable'}
          </button>
          <button class="btn btn-danger btn-sm" onclick="Pans.deleteProfile(${p.id}, '${safeName}')">
            Delete
          </button>
        </td>
      </tr>
      `;
    }).join("");
  },

  async toggleReveal(profileId) {
    const el = document.getElementById(`pan-display-${profileId}`);
    if (!el) return;
    if (el.dataset.revealed === "true") {
      el.innerText = el.dataset.masked;
      el.dataset.revealed = "false";
    } else {
      try {
        const detail = await API.get(`/api/pans/${profileId}`);
        el.dataset.masked = el.innerText;
        el.innerText = detail.pan;
        el.dataset.revealed = "true";
      } catch (e) {
        window.Dashboard.showToast("Failed to fetch PAN: " + e.message, "danger");
      }
    }
  },

  openAddModal() {
    const modal = document.getElementById("modal-pan-overlay");
    const editIdInput = document.getElementById("pan-edit-id");
    const titleEl = document.getElementById("modal-pan-title");
    const labelPan = document.getElementById("pan-label-pan");
    const panInput = document.getElementById("pan-input-pan");
    const helpText = document.getElementById("pan-help-text");
    const activeGroup = document.getElementById("pan-active-group");
    const submitBtn = document.getElementById("btn-pan-submit");

    if (editIdInput) editIdInput.value = "";
    if (titleEl) titleEl.innerText = "Add PAN Profile";
    if (labelPan) labelPan.innerText = "Permanent Account Number (PAN) *";
    if (panInput) {
      panInput.value = "";
      panInput.placeholder = "ABCDE1234F";
      panInput.required = true;
    }
    if (helpText) {
      helpText.innerText = "Must be 10 characters: 5 letters, 4 numbers, 1 letter. Will be encrypted immediately.";
    }
    if (activeGroup) activeGroup.style.display = "none";
    if (submitBtn) submitBtn.innerText = "Encrypt & Save Profile";

    document.getElementById("pan-input-name").value = "";
    modal.classList.add("active");
    document.getElementById("pan-input-name").focus();
  },

  async openEditModal(profileId) {
    const profile = this.profiles.find(p => p.id === profileId);
    if (!profile) return;

    const modal = document.getElementById("modal-pan-overlay");
    const editIdInput = document.getElementById("pan-edit-id");
    const titleEl = document.getElementById("modal-pan-title");
    const nameInput = document.getElementById("pan-input-name");
    const labelPan = document.getElementById("pan-label-pan");
    const panInput = document.getElementById("pan-input-pan");
    const helpText = document.getElementById("pan-help-text");
    const activeGroup = document.getElementById("pan-active-group");
    const activeCheck = document.getElementById("pan-input-active");
    const submitBtn = document.getElementById("btn-pan-submit");

    if (editIdInput) editIdInput.value = profile.id;
    if (titleEl) titleEl.innerText = "Edit PAN Profile";
    if (nameInput) nameInput.value = profile.display_name || "";
    if (labelPan) labelPan.innerText = "Permanent Account Number (PAN) *";
    if (panInput) {
      panInput.value = "";
      panInput.placeholder = "Loading PAN...";
      panInput.required = true;
    }
    if (helpText) {
      helpText.innerText = "Decrypted PAN loaded. You can read, modify, or update it directly.";
    }
    if (activeGroup) activeGroup.style.display = "block";
    if (activeCheck) activeCheck.checked = !!profile.is_active;
    if (submitBtn) submitBtn.innerText = "Update Profile";

    modal.classList.add("active");

    // Fetch decrypted PAN from single-profile endpoint
    try {
      const detail = await API.get(`/api/pans/${profileId}`);
      if (detail && detail.pan) {
        panInput.value = detail.pan;
      }
    } catch (e) {
      console.error("Failed to load PAN detail:", e);
      panInput.placeholder = profile.masked_pan;
    }

    nameInput.focus();
  },

  closeAddModal() {
    document.getElementById("modal-pan-overlay")?.classList.remove("active");
  },

  async savePan() {
    const editId = document.getElementById("pan-edit-id")?.value;
    const name = document.getElementById("pan-input-name").value.trim();
    const pan = document.getElementById("pan-input-pan").value.trim().toUpperCase();
    const panRegex = /^[A-Z]{5}[0-9]{4}[A-Z]{1}$/;

    if (!panRegex.test(pan)) {
      window.Dashboard.showToast("Invalid PAN format. Must be 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F).", "danger");
      return;
    }

    if (editId) {
      // Edit existing profile
      const payload = {
        display_name: name,
        pan: pan
      };
      const activeCheck = document.getElementById("pan-input-active");
      if (activeCheck) {
        payload.is_active = activeCheck.checked;
      }

      try {
        await API.patch(`/api/pans/${editId}`, payload);
        this.closeAddModal();
        window.Dashboard.showToast("PAN profile updated successfully.", "success");
        this.load();
      } catch (e) {
        window.Dashboard.showToast(e.message || "Failed to update PAN profile.", "danger");
      }
    } else {
      // Create new profile
      try {
        await API.post("/api/pans", { display_name: name, pan: pan });
        this.closeAddModal();
        window.Dashboard.showToast("PAN profile encrypted and saved successfully.", "success");
        this.load();
      } catch (e) {
        window.Dashboard.showToast(e.message || "Failed to save PAN profile.", "danger");
      }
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
