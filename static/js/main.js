// Served at /static/js/main.js and linked from templates/base.html.
console.log("ClinicQ starter app loaded");

// 8a. Stop double submits on the New Order form.
const joinForm = document.getElementById("join-form");
if (joinForm) {
  const button = joinForm.querySelector("button[type=submit]");
  const originalText = button.textContent;
  joinForm.addEventListener("submit", () => {
    button.disabled = true;
    button.textContent = "Getting your ticket…";
  });
  // If the browser's Back button restores this page, un-freeze the button.
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.textContent = originalText;
  });
}

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});


// Customer pages: turn "start time + turnaround hours" into "Today, 6:00 PM".
function pickupText(startIso, hours) {
  const d = new Date(new Date(startIso).getTime() + hours * 3600 * 1000);
  if (isNaN(d)) return "\u2014";
  const dayStart = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const diff = Math.round((dayStart(d) - dayStart(new Date())) / 86400000);
  const time = d.toLocaleTimeString("en-PH", { hour: "numeric", minute: "2-digit" });
  if (diff === 0) return "Today, " + time;
  if (diff === 1) return "Tomorrow, " + time;
  return d.toLocaleDateString("en-PH", { month: "short", day: "numeric" }) + ", " + time;
}
document.querySelectorAll("[data-pickup-start]").forEach((el) => {
  el.textContent = pickupText(el.dataset.pickupStart, parseFloat(el.dataset.pickupHours));
});