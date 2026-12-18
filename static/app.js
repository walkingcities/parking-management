"use strict";
const one = (selector) => document.querySelector(selector);
const all = (selector) => document.querySelectorAll(selector);

if (one("#detect-zone")) {
  const name = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const zone = one("#id_tz");
  if ([...zone.options].some((x) => x.value === name)) zone.value = name;
}
one("#fill-example")?.addEventListener("click", () => {
  const labels = one("#id_labels");
  if (!labels.value || confirm("Replace the list with three examples?")) {
    labels.value = "Home 101\nHome 102\nHome 103";
    labels.focus();
  }
});
all("[data-hours]").forEach((button) => button.addEventListener("click", () => {
  one("#id_hours").value = button.dataset.hours;
  all("[data-hours]").forEach((option) => option.classList.toggle("selected", button === option));
}));
one("#id_hours")?.addEventListener("input", () => {
  all("[data-hours]").forEach((option) => option.classList.remove("selected"));
});
all("[data-copy]").forEach((button) => button.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(button.dataset.copy);
    const before = button.textContent;
    button.textContent = "Link copied ✓";
    setTimeout(() => button.textContent = before, 2400);
  } catch {
    prompt("Copy this link", button.dataset.copy);
  }
}));
all("[data-print]").forEach(button => button.addEventListener("click", () => {
  document.body.dataset.print = button.dataset.print;
  window.print();
}));
window.addEventListener("afterprint", () => delete document.body.dataset.print);
const offline = one("#offline");
const showConnectivity = () => offline.hidden = navigator.onLine;
showConnectivity();
window.addEventListener("online", showConnectivity);
window.addEventListener("offline", showConnectivity);
all("form").forEach(form => form.addEventListener("submit", event => {
  const question = event.submitter?.dataset.ask || form.dataset.confirm;
  if (!navigator.onLine || (question && !confirm(question))) event.preventDefault();
}));
const lookup = one("[data-fresh]");
if (lookup) {
  const expire = () => {
    lookup.textContent = "This result is out of date. Check the plate again before taking action.";
    all("button[name=mode]").forEach(button => button.disabled = true);
  };
  setTimeout(expire, 300000);
  window.addEventListener("offline", expire);
}
window.addEventListener("pageshow", event => {
  if (event.persisted && lookup) location.replace(location.pathname);
});
one("a[aria-current]")?.scrollIntoView({block:"nearest",inline:"nearest"});
const zoneSelect = one("#id_zone");
if (zoneSelect && one("[data-zone]")) {
  const changeZone = () => {
    all("[data-zone]").forEach(hint => hint.hidden = hint.dataset.zone !== zoneSelect.value);
    if (one("#issue_area")) one("#issue_area").value = zoneSelect.value;
  };
  changeZone();
  zoneSelect.addEventListener("change", changeZone);
}

const range = one("#generate-homes");
if (range) {
  range.hidden = false;
  one("#add-range").addEventListener("click", () => {
    const prefix = one("#unit-prefix").value;
    const first = one("#unit-start").value.trim();
    const last = one("#unit-end").value.trim();
    const labels = one("#id_labels");
    const feedback = one("#range-status");
    const size = Number(last) - Number(first) + 1;
    const source = labels.value.trim();
    if (one("#id_upload").files.length) {
      feedback.textContent = "Remove the CSV before adding a numbered list.";
      return;
    }
    if (![first,last].every(x => /^\d{1,8}$/.test(x)) || size < 1 ||
        size + (source ? source.split("\n").length : 0) > 2500) {
      feedback.textContent = "Use a range of whole numbers in order, up to 2,500 homes per list.";
      return;
    }
    const added = Array.from({length:size}, (_, i) =>
      prefix + String(Number(first) + i).padStart(first.length, "0"));
    labels.value = [source, ...added].filter(Boolean).join("\n");
    feedback.textContent = "Added " + added.length + " to the list. Preview it below.";
  });
}
