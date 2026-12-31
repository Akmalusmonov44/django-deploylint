"use strict";

const platforms = {
  windows: "py",
  unix: "python3"
};
const repo = "git+https://github.com/Akmalusmonov44/django-deploylint.git@v0.3.0";
const status = document.getElementById("copy-status");
const platformButtons = [...document.querySelectorAll("[data-platform]")];

function selectPlatform(platform) {
  const python = platforms[platform];
  if (!python) return;
  for (const button of platformButtons) {
    const selected = button.dataset.platform === platform;
    button.setAttribute("aria-pressed", String(selected));
    button.classList.toggle("active", selected);
  }
  document.getElementById("install-command").textContent =
    `${python} -m pip install --upgrade "${repo}"`;
  document.getElementById("scan-command").textContent =
    `${python} -m django_deploylint scan --html --open`;
  status.textContent = "";
}

for (const button of platformButtons) {
  button.addEventListener("click", () => selectPlatform(button.dataset.platform));
}

for (const button of document.querySelectorAll("[data-copy]")) {
  button.addEventListener("click", async () => {
    const source = document.getElementById(button.dataset.copy);
    if (!source) return;
    try {
      if (!navigator.clipboard) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(source.textContent);
      status.textContent = "Command copied.";
    } catch {
      const selection = window.getSelection();
      if (selection) {
        const range = document.createRange();
        range.selectNodeContents(source);
        selection.removeAllRanges();
        selection.addRange(range);
      }
      status.textContent = "Command selected. Copy it with Ctrl+C or Command+C.";
    }
  });
}
