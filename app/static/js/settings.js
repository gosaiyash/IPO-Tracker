/**
 * Settings and local security preferences module.
 */
const Settings = {
  init() {
    this.bindEvents();
  },

  bindEvents() {
    const saveBtn = document.getElementById("btn-save-settings");
    if (saveBtn) {
      saveBtn.addEventListener("click", () => this.saveSettings());
    }
  },

  async load() {
    try {
      const data = await API.get("/api/settings");
      document.getElementById("setting-cooldown-min").value = data.cooldown_min_seconds;
      document.getElementById("setting-cooldown-max").value = data.cooldown_max_seconds;
      document.getElementById("setting-batch-pause").value = data.batch_pause_seconds;
      document.getElementById("setting-headless").checked = data.headless;
    } catch (e) {
      console.error("Failed to load settings:", e);
    }
  },

  async saveSettings() {
    const minVal = parseFloat(document.getElementById("setting-cooldown-min").value);
    const maxVal = parseFloat(document.getElementById("setting-cooldown-max").value);
    const pauseVal = parseFloat(document.getElementById("setting-batch-pause").value);
    const headless = document.getElementById("setting-headless").checked;

    if (isNaN(minVal) || isNaN(maxVal) || minVal >= maxVal) {
      window.Dashboard.showToast("Minimum cooldown must be less than maximum cooldown.", "danger");
      return;
    }

    try {
      await API.put("/api/settings", {
        cooldown_min_seconds: minVal,
        cooldown_max_seconds: maxVal,
        batch_pause_seconds: pauseVal,
        headless: headless
      });
      window.Dashboard.showToast("Settings updated successfully.", "success");
    } catch (e) {
      window.Dashboard.showToast(e.message || "Failed to update settings.", "danger");
    }
  }
};

window.Settings = Settings;
document.addEventListener("DOMContentLoaded", () => Settings.init());
