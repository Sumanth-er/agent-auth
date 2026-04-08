(function () {
  const appConfig = window.APP_CONFIG;
  if (!appConfig || !appConfig.keycloak || !appConfig.apiBaseUrl) {
    alert("Missing frontend config. Update frontend/config.js");
    return;
  }

  const userInfoEl = document.getElementById("user-info");
  const logoutBtn = document.getElementById("logout-btn");
  const agentsGrid = document.getElementById("agents-grid");
  const chatTitle = document.getElementById("chat-title");
  const chatLog = document.getElementById("chat-log");
  const chatForm = document.getElementById("chat-form");
  const chatInput = document.getElementById("chat-input");

  let keycloak;
  let selectedAgent = null;
  let agents = [];

  function appendMessage(role, text) {
    const row = document.createElement("div");
    row.className = "msg " + role;
    row.textContent = text;
    chatLog.appendChild(row);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function renderAgents() {
    agentsGrid.innerHTML = "";
    if (!agents.length) {
      agentsGrid.innerHTML = '<p class="muted">No agents available for your account.</p>';
      return;
    }

    for (const agent of agents) {
      const card = document.createElement("article");
      card.className = "agent-card" + (selectedAgent && selectedAgent.id === agent.id ? " active" : "");
      card.innerHTML = `<h3>${agent.name}</h3><p>${agent.details}</p>`;
      card.onclick = () => {
        selectedAgent = agent;
        chatTitle.textContent = "Chat with " + agent.name;
        chatLog.innerHTML = "";
        appendMessage("agent", `You are now connected to ${agent.name}.`);
        renderAgents();
      };
      agentsGrid.appendChild(card);
    }
  }

  async function api(path, options) {
    const token = keycloak.token;
    const res = await fetch(appConfig.apiBaseUrl + path, {
      ...(options || {}),
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + token,
        ...((options && options.headers) || {})
      }
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || "API error");
    }
    return await res.json();
  }

  async function loadProfileAndAgents() {
    const me = await api("/api/me");
    userInfoEl.textContent = `${me.username || "user"} (${me.roles.length} roles)`;
    agents = await api("/api/agents");
    renderAgents();
  }

  async function setupAuth() {
    keycloak = new Keycloak(appConfig.keycloak);
    const authenticated = await keycloak.init({
      onLoad: "login-required",
      checkLoginIframe: false,
      pkceMethod: "S256"
    });

    if (!authenticated) {
      await keycloak.login();
      return;
    }

    setInterval(async () => {
      try {
        await keycloak.updateToken(30);
      } catch (_e) {
        await keycloak.login();
      }
    }, 20000);

    logoutBtn.onclick = () => keycloak.logout({ redirectUri: window.location.origin + window.location.pathname });
  }

  chatForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const text = chatInput.value.trim();
    if (!text || !selectedAgent) {
      return;
    }

    appendMessage("user", text);
    chatInput.value = "";

    try {
      const data = await api(`/api/agents/${selectedAgent.id}/chat`, {
        method: "POST",
        body: JSON.stringify({ message: text, history: [] })
      });
      appendMessage("agent", data.reply || "(empty response)");
    } catch (error) {
      appendMessage("agent", "Request failed: " + error.message);
    }
  });

  async function boot() {
    try {
      await setupAuth();
      await loadProfileAndAgents();
    } catch (error) {
      alert("Startup failed: " + error.message);
    }
  }

  boot();
})();
