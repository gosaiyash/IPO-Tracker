/**
 * Centralized API client with session management, CSRF headers, and error handling.
 */
const API = {
  token: localStorage.getItem("ipo_session_token") || "",

  setToken(token) {
    this.token = token;
    if (token) {
      localStorage.setItem("ipo_session_token", token);
    } else {
      localStorage.removeItem("ipo_session_token");
    }
  },

  async request(endpoint, options = {}) {
    const headers = {
      "Content-Type": "application/json",
      "X-Requested-With": "Fetch",
      ...(options.headers || {})
    };

    if (this.token) {
      headers["X-Session-Token"] = this.token;
    }

    try {
      const response = await fetch(endpoint, {
        ...options,
        headers
      });

      // Password protection removed for local personal use

      const contentType = response.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || data.message || "Request failed");
        }
        return data;
      } else if (contentType.includes("text/csv")) {
        if (!response.ok) {
          throw new Error("CSV Export failed");
        }
        return await response.blob();
      } else {
        const text = await response.text();
        if (!response.ok) {
          throw new Error(text || "Request failed");
        }
        return text;
      }
    } catch (err) {
      console.error(`API Error on [${options.method || 'GET'}] ${endpoint}:`, err);
      throw err;
    }
  },

  get(endpoint) {
    return this.request(endpoint, { method: "GET" });
  },

  post(endpoint, body) {
    return this.request(endpoint, {
      method: "POST",
      body: JSON.stringify(body)
    });
  },

  patch(endpoint, body) {
    return this.request(endpoint, {
      method: "PATCH",
      body: JSON.stringify(body)
    });
  },

  put(endpoint, body) {
    return this.request(endpoint, {
      method: "PUT",
      body: JSON.stringify(body)
    });
  },

  delete(endpoint) {
    return this.request(endpoint, { method: "DELETE" });
  }
};

window.API = API;

// Timezone-aware date/time formatting utilities
window.formatTime = function(dateVal) {
  if (!dateVal) return "In Queue";
  let s = String(dateVal).trim();
  if (!s.endsWith("Z") && !s.includes("+") && !(s.includes("-") && s.length > 19)) {
    s = s.replace(" ", "T") + "Z";
  }
  const d = new Date(s);
  return isNaN(d.getTime()) ? dateVal : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true });
};

window.formatDateTime = function(dateVal) {
  if (!dateVal) return "—";
  let s = String(dateVal).trim();
  if (!s.endsWith("Z") && !s.includes("+") && !(s.includes("-") && s.length > 19)) {
    s = s.replace(" ", "T") + "Z";
  }
  const d = new Date(s);
  return isNaN(d.getTime()) ? dateVal : d.toLocaleString([], { dateStyle: 'short', timeStyle: 'medium', hour12: true });
};

