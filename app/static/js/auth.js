/**
 * Authentication & session guard module (Password protection disabled for frictionless local usage).
 */
const Auth = {
  isPasswordSet: false,

  async checkStatus() {
    this.hideModal();
    return true;
  },

  requireLogin() {
    this.hideModal();
  },

  hideModal() {
    const modal = document.getElementById("modal-auth-overlay");
    if (modal) modal.classList.remove("active");
  },

  async handleAuthSubmit(password) {
    this.hideModal();
  },

  async lockApp() {
    // Password protection removed for frictionless local usage
  }
};

window.Auth = Auth;
