const html = document.documentElement;
const savedTheme = localStorage.getItem("managedb-theme");
if (savedTheme) html.setAttribute("data-bs-theme", savedTheme);

function updateThemeButton() {
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.textContent = html.getAttribute("data-bs-theme") === "dark" ? "Light" : "Dark";
  });
}
updateThemeButton();

document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
  button.addEventListener("click", () => {
    const next = html.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
    html.setAttribute("data-bs-theme", next);
    localStorage.setItem("managedb-theme", next);
    updateThemeButton();
  });
});

document.querySelectorAll("[data-confirm]").forEach((element) => {
  element.addEventListener("click", (event) => {
    if (!window.confirm(element.dataset.confirm)) event.preventDefault();
  });
});

document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const text = button.dataset.copy || "";
    try {
      await copyText(text);
      const oldText = button.textContent;
      button.textContent = "Copied";
      showToast("Đã copy JSON");
      setTimeout(() => {
        button.textContent = oldText;
      }, 1400);
    } catch (error) {
      showToast("Không copy được. Hãy mở bằng http://localhost hoặc HTTPS.", "danger");
    }
  });
});

async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);
  textarea.select();
  const copied = document.execCommand("copy");
  textarea.remove();
  if (!copied) throw new Error("copy failed");
}

document.querySelectorAll("[data-quick-filter]").forEach((input) => {
  const selector = input.dataset.quickFilter;
  input.addEventListener("input", () => {
    const query = input.value.toLowerCase();
    document.querySelectorAll(selector).forEach((item) => {
      item.style.display = item.textContent.toLowerCase().includes(query) ? "" : "none";
    });
  });
});

document.querySelectorAll("[data-json-validate]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    for (const input of form.querySelectorAll(".json-input")) {
      const value = input.value.trim();
      if (!value) continue;
      try {
        JSON.parse(value);
        input.classList.remove("is-invalid");
      } catch (error) {
        input.classList.add("is-invalid");
        showToast(`JSON không hợp lệ: ${error.message}`, "danger");
        event.preventDefault();
        return;
      }
    }
  });
});

const viewKey = `managedb-view:${location.pathname}`;
const savedView = localStorage.getItem(viewKey);
if (savedView) setDocumentView(savedView);

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => {
    const view = button.dataset.view;
    localStorage.setItem(viewKey, view);
    setDocumentView(view);
  });
});

function setDocumentView(view) {
  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  document.querySelectorAll("[data-panel]").forEach((panel) => {
    panel.classList.toggle("d-none", panel.dataset.panel !== view);
  });
}

function showToast(message, type = "success") {
  const container = document.querySelector(".toast-container");
  if (!container || !window.bootstrap) return;
  const wrapper = document.createElement("div");
  wrapper.className = `toast align-items-center text-bg-${type} border-0`;
  wrapper.role = "alert";
  wrapper.innerHTML = `<div class="d-flex"><div class="toast-body"></div><button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
  wrapper.querySelector(".toast-body").textContent = message;
  container.appendChild(wrapper);
  const toast = new bootstrap.Toast(wrapper, { delay: 2400 });
  toast.show();
  wrapper.addEventListener("hidden.bs.toast", () => wrapper.remove());
}
