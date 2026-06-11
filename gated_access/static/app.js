/* Gated Access demo client — drives the public API and the step flow. */
(() => {
  const CFG = window.GATED_ACCESS || { demoMode: false, action: "", product: "App" };
  const CODE_RE = /[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{6,12}/;
  const $ = (id) => document.getElementById(id);

  // Let branding.accent flow from the server through to the CSS.
  const accent = document.body.dataset.accent;
  if (accent) document.documentElement.style.setProperty("--accent", accent);

  let session = null;
  let accessToken = null;

  async function api(method, path, body) {
    const opts = { method, credentials: "same-origin", headers: {} };
    if (body) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
    const res = await fetch(path, opts);
    let data = {};
    try { data = await res.json(); } catch (_) {}
    return { status: res.status, ok: res.ok, data };
  }

  function setStep(step) {
    document.querySelectorAll("[data-card]").forEach((c) => {
      c.hidden = Number(c.dataset.card) !== step;
    });
    document.querySelectorAll("#rail li").forEach((li) => {
      const n = Number(li.dataset.step);
      li.dataset.state = n < step ? "done" : n === step ? "active" : "";
    });
  }

  function status(el, msg, kind) {
    el.textContent = msg || "";
    el.className = "status" + (kind ? " " + kind : "");
  }

  // ---- step 1 ---- //
  $("btn-login").addEventListener("click", () => { window.location.href = "/auth/login"; });

  // ---- step 2 ---- //
  if (CFG.demoMode) {
    const sim = $("demo-sim");
    sim.hidden = false;
    $("sim-toggle").addEventListener("change", async (e) => {
      if (e.target.checked) {
        const r = await api("POST", "/dev/perform-action");
        if (!r.ok) { e.target.checked = false; status($("verify-status"), r.data.error || "Could not simulate.", "err"); }
      }
    });
  }

  $("btn-verify").addEventListener("click", async () => {
    const btn = $("btn-verify");
    btn.disabled = true; status($("verify-status"), "Checking…");
    const r = await api("POST", "/api/verify");
    btn.disabled = false;
    if (r.ok && r.data.verified) {
      status($("verify-status"), "");
      await enterStep3();
    } else if (r.ok) {
      status($("verify-status"), "Not done yet — complete the action above, then check again.", "err");
    } else {
      status($("verify-status"), r.data.error || "Something went wrong.", "err");
    }
  });

  // ---- step 3 ---- //
  async function enterStep3() {
    setStep(3);
    const lede = $("code-lede");
    if (CFG.demoMode) {
      const r = await api("GET", "/dev/inbox");
      const msg = r.data.messages && r.data.messages[0];
      const match = msg && (msg.text || "").match(CODE_RE);
      if (msg && match) {
        $("mail-subject").textContent = msg.subject;
        $("mail-to").textContent = "to " + msg.to;
        $("mail-code").textContent = match[0];
        $("inbox").hidden = false;
        $("btn-fill").dataset.code = match[0];
        lede.textContent = "We emailed a one-time code — here it is in your demo inbox.";
      }
    } else {
      const to = session && session.email ? session.email : "your email";
      lede.textContent = `We emailed a one-time code to ${to}. Enter it below.`;
    }
    $("code-input").focus();
  }

  $("btn-fill").addEventListener("click", (e) => {
    const code = e.target.dataset.code || "";
    $("code-input").value = code;
    $("code-input").focus();
  });

  $("btn-redeem").addEventListener("click", async () => {
    const code = $("code-input").value.trim().toUpperCase();
    if (!code) { status($("redeem-status"), "Enter the code first.", "err"); return; }
    const btn = $("btn-redeem"); btn.disabled = true; status($("redeem-status"), "Unlocking…");
    const r = await api("POST", "/api/redeem", { code });
    btn.disabled = false;
    if (r.ok && r.data.access) {
      accessToken = r.data.token;
      await enterStep4();
    } else {
      status($("redeem-status"), r.data.error || "That code was rejected.", "err");
    }
  });

  // ---- step 4 ---- //
  async function enterStep4() {
    setStep(4);
    if (session && session.username) $("who").textContent = session.username;
    $("token").textContent = accessToken;
    // Prove the token actually unlocks the protected resource.
    const r = await fetch("/api/me", { headers: { Authorization: "Bearer " + accessToken } });
    if (r.ok) {
      const d = await r.json();
      $("me").textContent = `GET /api/me → 200 · authenticated as ${d.username}`;
    } else {
      $("me").textContent = "GET /api/me → " + r.status;
    }
  }

  $("btn-copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(accessToken || ""); $("btn-copy").textContent = "Copied"; setTimeout(() => ($("btn-copy").textContent = "Copy"), 1400); } catch (_) {}
  });

  $("btn-restart").addEventListener("click", async () => {
    await api("POST", "/auth/logout");
    window.location.href = "/";
  });

  // ---- boot ---- //
  (async function init() {
    $("action-text").textContent = CFG.action;
    if (CFG.demoMode) {
      $("login-label").textContent = "Continue with GitHub";
      $("login-note").textContent = "Demo mode — this simulates the GitHub sign-in so the flow runs end-to-end.";
    }
    const r = await api("GET", "/api/session");
    session = r.data;
    if (!r.data.authenticated) { setStep(1); return; }
    if (r.data.action_done && !r.data.verified) $("sim-toggle") && ($("sim-toggle").checked = true);
    if (r.data.verified) { await enterStep3(); } else { setStep(2); }
  })();
})();
