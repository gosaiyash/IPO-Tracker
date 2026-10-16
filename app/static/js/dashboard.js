/**
 * Main dashboard coordinator and UI manager.
 */
const Dashboard = {
  activeTab: "dashboard",

  init() {
    this.bindEvents();
    this.refreshAll();
  },

  bindEvents() {
    // Nav Items
    document.querySelectorAll(".nav-item").forEach(btn => {
      btn.addEventListener("click", () => {
        const tab = btn.getAttribute("data-tab");
        this.switchTab(tab);
      });
    });

    // Modal Close buttons
    document.querySelectorAll(".modal-close, .modal-overlay").forEach(el => {
      el.addEventListener("click", (e) => {
        if (e.target === el) {
          el.closest(".modal-overlay")?.classList.remove("active");
        }
      });
    });
  },

  switchTab(tabId) {
    this.activeTab = tabId;

    // Update Nav buttons
    document.querySelectorAll(".nav-item").forEach(b => {
      if (b.getAttribute("data-tab") === tabId) {
        b.classList.add("active");
      } else {
        b.classList.remove("active");
      }
    });

    // Update Panes
    document.querySelectorAll(".tab-pane").forEach(pane => {
      if (pane.id === `pane-${tabId}`) {
        pane.classList.add("active");
      } else {
        pane.classList.remove("active");
      }
    });

    // Update Title
    const titleEl = document.getElementById("page-title");
    const subEl = document.getElementById("page-subtitle");
    if (tabId === "dashboard") {
      titleEl.innerText = "Dashboard";
      subEl.innerText = "Track and verify IPO allotment across KFintech and MUFG Intime";
      window.Ipos?.load();
    } else if (tabId === "pans") {
      titleEl.innerText = "PAN Profiles";
      subEl.innerText = "Manage encrypted PAN records and profiles";
      window.Pans?.load();
    } else if (tabId === "active-batch") {
      titleEl.innerText = "Active Allotment Batch";
      subEl.innerText = "Sequential verification progress and real-time results";
    } else if (tabId === "history") {
      titleEl.innerText = "Allotment History";
      subEl.innerText = "Browse and export past allotment checks";
      window.History?.load();
    } else if (tabId === "settings") {
      titleEl.innerText = "Settings";
      subEl.innerText = "Configure automation cooldowns and local security";
      window.Settings?.load();
    }
  },

  refreshAll() {
    window.Pans?.load();
    window.Ipos?.load();
    window.Checks?.checkActiveBatch();
  },

  showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.innerText = message;

    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(16px)";
      setTimeout(() => toast.remove(), 250);
    }, 4000);
  }
};

window.Dashboard = Dashboard;

document.addEventListener("DOMContentLoaded", () => {
  Dashboard.init();
});
