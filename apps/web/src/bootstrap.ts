const fragment = window.location.hash;
history.replaceState(null, "", "/bootstrap");
const params = new URLSearchParams(fragment.startsWith("#") ? fragment.slice(1) : fragment);
const nonce = params.get("n");
const status = document.getElementById("status");
if (!nonce) {
  if (status) status.textContent = "Bootstrap link is invalid.";
} else {
  fetch("/api/local/bootstrap", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ nonce }),
    credentials: "same-origin",
  })
    .then(async (r) => {
      if (!r.ok) throw new Error("bootstrap rejected");
      window.location.replace("/pcos");
    })
    .catch(() => { if (status) status.textContent = "Bootstrap failed. Return to Neral and try again."; });
}
