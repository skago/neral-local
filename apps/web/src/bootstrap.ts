const fragment = window.location.hash;
history.replaceState(null, "", "/bootstrap");
const params = new URLSearchParams(fragment.startsWith("#") ? fragment.slice(1) : fragment);
const nonce = params.get("n");
// `status` would collide with the global window.status (string) in this
// global script; use a distinct name (fixes the long-standing tsc drift).
const statusLine = document.getElementById("status");
if (!nonce) {
  if (statusLine) statusLine.textContent = "Bootstrap link is invalid.";
} else {
  fetch("/api/local/bootstrap", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ nonce }),
    credentials: "same-origin",
  })
    .then(async (r) => {
      if (!r.ok) throw new Error("bootstrap rejected");
      // LOCAL-P1-UX-PARITY-01: the Local app lives at "/", not the
      // retired POC route.
      window.location.replace("/");
    })
    .catch(() => { if (statusLine) statusLine.textContent = "Bootstrap failed. Return to Neral and try again."; });
}
