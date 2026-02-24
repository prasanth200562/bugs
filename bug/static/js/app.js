const state = {
  role: "none",
  developerName: "",
  refreshToken: 0,
};

const screens = {
  login: document.getElementById("login-screen"),
  user: document.getElementById("user-screen"),
  developer: document.getElementById("developer-screen"),
};

const showScreen = (name) => {
  Object.values(screens).forEach((screen) => screen.classList.add("hidden"));
  screens[name].classList.remove("hidden");
};

const api = async (url, options = {}) => {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
};

const fmt = (value) => (value == null ? "-" : `${Number(value).toFixed(2)}%`);

function renderLoginScreen() {
  const template = document.getElementById("login-template").content.cloneNode(true);
  screens.login.innerHTML = "";
  screens.login.appendChild(template);

  const userLoginBtn = document.getElementById("user-login-btn");
  const developerStartBtn = document.getElementById("developer-start-btn");
  const loginChoice = document.getElementById("login-choice");
  const devForm = document.getElementById("developer-login-form");
  const devSelect = document.getElementById("developer-select");
  const devPassword = document.getElementById("developer-password");
  const devBackBtn = document.getElementById("dev-back-btn");
  const devLoginBtn = document.getElementById("dev-login-btn");

  userLoginBtn.onclick = () => {
    state.role = "user";
    renderUserScreen();
  };

  developerStartBtn.onclick = async () => {
    const developers = await api("/api/developers");
    devSelect.innerHTML = "<option value=''>Choose developer...</option>";
    developers.forEach((developer) => {
      const option = document.createElement("option");
      option.value = developer.name;
      option.textContent = developer.name;
      devSelect.appendChild(option);
    });
    loginChoice.classList.add("hidden");
    devForm.classList.remove("hidden");
  };

  devBackBtn.onclick = () => {
    devForm.classList.add("hidden");
    loginChoice.classList.remove("hidden");
  };

  devLoginBtn.onclick = async () => {
    try {
      await api("/api/login/developer", {
        method: "POST",
        body: JSON.stringify({ name: devSelect.value, password: devPassword.value }),
      });
      state.role = "developer";
      state.developerName = devSelect.value;
      renderDeveloperScreen();
    } catch (error) {
      alert(error.message);
    }
  };

  showScreen("login");
}

function userContentContainer(tab) {
  return document.querySelector(`section[data-content='${tab}']`);
}

async function renderUserSubmit() {
  const content = userContentContainer("submit");
  content.innerHTML = `
    <div class='panel'>
      <h3>Submit Bug Report</h3>
      <label>Title</label>
      <input id='bug-title' />
      <label>Description</label>
      <textarea id='bug-body'></textarea>
      <button id='submit-bug' class='primary'>Classify & Assign</button>
      <div id='prediction-result' class='notice'></div>
    </div>
  `;

  document.getElementById("submit-bug").onclick = async () => {
    const title = document.getElementById("bug-title").value.trim();
    const body = document.getElementById("bug-body").value.trim();
    if (!title) return alert("Enter a bug title");

    try {
      const prediction = await api("/api/bugs/manual", {
        method: "POST",
        body: JSON.stringify({ title, body, labels: [] }),
      });
      const result = document.getElementById("prediction-result");
      result.innerHTML = `
        Developer: <strong>${prediction.assigned_developer}</strong><br/>
        Confidence: <strong>${prediction.confidence}%</strong><br/>
        Model: <strong>${prediction.model_used}</strong><br/>
        Keywords: ${(prediction.tfidf_keywords || []).join(", ")}<br/>
        ${prediction.explanation || ""}
      `;
      document.getElementById("bug-title").value = "";
      document.getElementById("bug-body").value = "";
      state.refreshToken += 1;
    } catch (error) {
      alert(error.message);
    }
  };
}

async function renderUserGitHub() {
  const content = userContentContainer("github");
  content.innerHTML = `
    <div class='panel'>
      <h3>Fetch GitHub Issues (VS Code)</h3>
      <label>Issue count (1-100)</label>
      <input id='issue-count' type='number' min='1' max='100' value='10' />
      <button id='fetch-github' class='primary'>Fetch Bugs</button>
      <div id='fetch-status' class='notice'></div>
    </div>
  `;

  document.getElementById("fetch-github").onclick = async () => {
    const count = Number(document.getElementById("issue-count").value || 10);
    const status = document.getElementById("fetch-status");
    status.textContent = "Fetching and classifying issues...";
    try {
      const data = await api("/api/github/fetch", {
        method: "POST",
        body: JSON.stringify({ count }),
      });
      status.textContent = `Fetched & classified ${data.inserted} bugs`;
      state.refreshToken += 1;
    } catch (error) {
      status.textContent = error.message;
    }
  };
}

async function renderUserData() {
  const content = userContentContainer("data");
  const bugs = await api("/api/bugs");

  content.innerHTML = `
    <div class='panel'>
      <h3>Stored Bugs (${bugs.length})</h3>
      <div class='card-list'>
        ${bugs
          .map(
            (bug) => `
              <div class='item'>
                <div class='item-title'>${bug.title}</div>
                <div class='small'>${bug.assigned_developer || "Unassigned"} • ${fmt(bug.confidence)} • <span class='status-${bug.status}'>${bug.status}</span></div>
                <div class='row'>
                  ${
                    bug.github_url
                      ? `<a href='${bug.github_url}' target='_blank' class='small'>Open GitHub</a>`
                      : ""
                  }
                  <button data-delete='${bug.id}' class='danger'>Delete</button>
                </div>
              </div>
            `
          )
          .join("")}
      </div>
    </div>
  `;

  content.querySelectorAll("button[data-delete]").forEach((button) => {
    button.onclick = async () => {
      await api(`/api/bugs/${button.dataset.delete}?actor=user`, { method: "DELETE" });
      renderUserData();
      state.refreshToken += 1;
    };
  });
}

async function renderUserManual() {
  const content = userContentContainer("manual");
  const bugs = await api("/api/manual-bugs");

  if (!bugs.length) {
    content.innerHTML = `<div class='panel'><h3>Manual Assignment Required (0)</h3><p class='small'>No items pending.</p></div>`;
    return;
  }

  content.innerHTML = `
    <div class='panel'>
      <h3>Manual Assignment Required (${bugs.length})</h3>
      <div class='card-list'>
        ${bugs
          .map(
            (bug) => `
              <div class='item'>
                <div class='item-title'>${bug.title}</div>
                <div class='small'>Confidence: ${fmt(bug.confidence)} (below 70% threshold)</div>
                <div class='row'>
                  ${(bug.top_predictions || [])
                    .slice(0, 4)
                    .map(
                      (prediction) =>
                        `<button data-assign='${bug.id}' data-dev='${prediction.developer}' class='warn'>${prediction.developer} (${prediction.score}%)</button>`
                    )
                    .join("")}
                </div>
              </div>
            `
          )
          .join("")}
      </div>
    </div>
  `;

  content.querySelectorAll("button[data-assign]").forEach((button) => {
    button.onclick = async () => {
      await api("/api/manual-assign", {
        method: "POST",
        body: JSON.stringify({ bug_id: Number(button.dataset.assign), developer_name: button.dataset.dev }),
      });
      renderUserManual();
      state.refreshToken += 1;
    };
  });
}

async function renderUserModels() {
  const content = userContentContainer("models");
  const metrics = await api("/api/model-metrics");
  const maxF1 = Math.max(...metrics.map((item) => Number(item.f1_score || 0)), 1);

  content.innerHTML = `
    <div class='panel'>
      <h3>Model Comparison Dashboard</h3>
      <p class='small'>F1-Score used as primary metric</p>
      ${metrics
        .map(
          (item) => `
            <div class='item'>
              <div class='row'><strong>${item.model_name}</strong><span>${fmt(item.f1_score)}</span></div>
              <div class='progress'><span style='width:${(Number(item.f1_score || 0) / maxF1) * 100}%'></span></div>
              <div class='small'>Acc: ${fmt(item.accuracy)} • Pre: ${fmt(item.precision_score)} • Rec: ${fmt(item.recall)}</div>
            </div>
          `
        )
        .join("")}
    </div>
  `;
}

async function renderUserAudit() {
  const content = userContentContainer("audit");
  const entries = await api("/api/audit");

  content.innerHTML = `
    <div class='panel'>
      <h3>Audit Log</h3>
      <div class='card-list'>
        ${entries
          .map(
            (entry) => `
              <div class='item'>
                <div><strong>${entry.action}</strong></div>
                <div class='small'>${entry.details || ""}</div>
                <div class='small'>${new Date(entry.created_at).toLocaleTimeString()}</div>
              </div>
            `
          )
          .join("")}
      </div>
    </div>
  `;
}

function activateTab(tabName) {
  document.querySelectorAll("#user-tabs button").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tabName);
  });
  document.querySelectorAll("section[data-content]").forEach((section) => {
    section.classList.toggle("hidden", section.dataset.content !== tabName);
  });
}

async function renderUserScreen() {
  const template = document.getElementById("user-template").content.cloneNode(true);
  screens.user.innerHTML = "";
  screens.user.appendChild(template);

  document.getElementById("user-logout").onclick = () => {
    state.role = "none";
    state.developerName = "";
    renderLoginScreen();
  };

  const renderMap = {
    submit: renderUserSubmit,
    github: renderUserGitHub,
    data: renderUserData,
    manual: renderUserManual,
    models: renderUserModels,
    audit: renderUserAudit,
  };

  let currentTab = "submit";

  document.querySelectorAll("#user-tabs button").forEach((button) => {
    button.onclick = async () => {
      currentTab = button.dataset.tab;
      activateTab(currentTab);
      await renderMap[currentTab]();
    };
  });

  await renderUserSubmit();
  activateTab("submit");
  showScreen("user");
}

async function renderDeveloperScreen() {
  const template = document.getElementById("developer-template").content.cloneNode(true);
  screens.developer.innerHTML = "";
  screens.developer.appendChild(template);

  document.getElementById("developer-name").textContent = state.developerName;
  document.getElementById("developer-logout").onclick = () => {
    state.role = "none";
    state.developerName = "";
    renderLoginScreen();
  };

  const data = await api(`/api/developer/bugs?name=${encodeURIComponent(state.developerName)}`);
  const stats = data.stats || { total: 0, solved: 0, accuracy: 0 };
  const bugs = data.bugs || [];

  const statsContainer = document.getElementById("developer-stats");
  statsContainer.innerHTML = `
    <div><h3>${stats.total}</h3><p class='small'>Assigned</p></div>
    <div><h3>${stats.solved}</h3><p class='small'>Solved</p></div>
    <div><h3>${Number(stats.accuracy).toFixed(2)}%</h3><p class='small'>Accuracy</p></div>
  `;

  const bugsContainer = document.getElementById("developer-bugs");
  bugsContainer.innerHTML = `
    <h3>Assigned Bugs</h3>
    <div class='card-list'>
      ${
        bugs.length
          ? bugs
              .map(
                (bug) => `
              <div class='item'>
                <div class='item-title'>${bug.title}</div>
                <div class='small'>${bug.body || ""}</div>
                <div class='small'>
                  <span class='status-${bug.status}'>${bug.status}</span>
                  • ${fmt(bug.confidence)}
                </div>
                <div>
                  ${(bug.tfidf_keywords || [])
                    .slice(0, 3)
                    .map((keyword) => `<span class='tag'>${keyword}</span>`)
                    .join("")}
                </div>
                <div class='row'>
                  ${
                    bug.status !== "solved"
                      ? `<button data-solve='${bug.id}' class='primary'>Mark Solved</button>`
                      : ""
                  }
                  <button data-delete='${bug.id}' class='danger'>Delete</button>
                </div>
              </div>
            `
              )
              .join("")
          : "<p class='small'>No bugs assigned yet.</p>"
      }
    </div>
  `;

  bugsContainer.querySelectorAll("button[data-solve]").forEach((button) => {
    button.onclick = async () => {
      await api(`/api/bugs/${button.dataset.solve}/solve`, {
        method: "POST",
        body: JSON.stringify({ developer_name: state.developerName }),
      });
      renderDeveloperScreen();
    };
  });

  bugsContainer.querySelectorAll("button[data-delete]").forEach((button) => {
    button.onclick = async () => {
      await api(
        `/api/bugs/${button.dataset.delete}?actor=developer&developer_name=${encodeURIComponent(state.developerName)}`,
        { method: "DELETE" }
      );
      renderDeveloperScreen();
    };
  });

  showScreen("developer");
}

renderLoginScreen();
