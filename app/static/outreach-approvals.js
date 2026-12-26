// Owner outreach approval queue. No external resources, no innerHTML:
// every draft field is rendered with textContent.
// Two ways in:
// - a verified GitHub owner session (cookie + CSRF header): approvals are
//   recorded under the GitHub login, whatever name is typed;
// - the admin token, kept only in sessionStorage for this tab and sent as
//   X-Federation-Admin: approvals are recorded as "admin-token:<your name>".
// Every approval sends the content hash shown on the page, so the server
// refuses it if the draft changed after you reviewed it.
// Approving records a decision; it never sends anything.
(function () {
  "use strict";
  var TOKEN_KEY = "ghostcorp.ownerAdminToken";
  var NAME_KEY = "ghostcorp.ownerApproverName";
  var $ = function (id) { return document.getElementById(id); };
  var statusEl = $("status");
  var list = $("drafts");
  var session = null; // {owner, csrf} when a verified owner session exists

  function say(msg) { statusEl.textContent = msg; }
  function token() { return sessionStorage.getItem(TOKEN_KEY) || ""; }

  function api(method, path, body) {
    var opts = { method: method, cache: "no-store", headers: {} };
    if (session) {
      opts.credentials = "same-origin";
      opts.headers["X-CSRF-Token"] = session.csrf;
    } else {
      opts.credentials = "omit";
      opts.headers["X-Federation-Admin"] = token();
    }
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) {
          var detail = typeof data.detail === "string" ? data.detail : ("HTTP " + r.status);
          throw new Error(detail);
        }
        return data;
      });
    });
  }

  function el(tag, text, cls) {
    var n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  }

  function preview(body) {
    body = body || "";
    return body.length > 1200 ? body.slice(0, 1200) + "\n…" : body;
  }

  function renderDraft(d) {
    var li = el("li", null, "draft");
    var headingId = "draft-" + d.id + "-subject";
    var h = el("h3", d.subject || "(no subject)");
    h.id = headingId;
    li.setAttribute("aria-labelledby", headingId);
    li.appendChild(h);
    li.appendChild(el("p", "To: " + d.email, "meta"));
    li.appendChild(el("p", "Touch " + d.touch_number + " · planned for " + (d.planned_for || "—") + " · queue #" + d.id, "meta"));
    var flags = (d.quality_flags || []).join(", ");
    li.appendChild(el("p", "Quality flags: " + (flags || "none"), flags ? "meta flags" : "meta"));
    li.appendChild(el("h4", "Body preview"));
    li.appendChild(el("pre", preview(d.body)));
    li.appendChild(el("h4", "Compliance footer"));
    li.appendChild(el("pre", d.footer || "(missing)"));
    li.appendChild(el("p", "Content hash: " + d.content_hash, "hash"));

    var row = el("div", null, "row");
    var approve = el("button", "Approve (does not send)");
    approve.type = "button";
    approve.setAttribute("aria-describedby", headingId);
    var reasonId = "reason-" + d.id;
    var reasonLabel = el("label", "Reason to reject");
    reasonLabel.htmlFor = reasonId;
    var reason = el("input");
    reason.type = "text"; reason.id = reasonId; reason.maxLength = 500;
    var reject = el("button", "Reject", "reject");
    reject.type = "button";
    reject.setAttribute("aria-describedby", headingId);

    approve.addEventListener("click", function () {
      var who = ($("approver").value || "").trim();
      if (!session && !who) { say("Enter your name before approving."); $("approver").focus(); return; }
      if (!/^[0-9a-f]{64}$/.test(d.content_hash || "")) { say("Draft #" + d.id + " has no content hash; reload."); return; }
      approve.disabled = reject.disabled = true;
      // expected_hash is the hash displayed above: the server approves only that content.
      api("POST", "/api/outreach/queue/" + d.id + "/approve",
          { approved_by: who, expected_hash: d.content_hash })
        .then(function (data) {
          var by = (data && data.draft && data.draft.approved_by) || "";
          say("Approved #" + d.id + (by ? " as " + by : "") + ". Nothing was sent.");
          load();
        })
        .catch(function (e) { say("Could not approve #" + d.id + ": " + e.message); approve.disabled = reject.disabled = false; });
    });
    reject.addEventListener("click", function () {
      var why = (reason.value || "").trim();
      if (!why) { say("Enter a reason before rejecting #" + d.id + "."); reason.focus(); return; }
      approve.disabled = reject.disabled = true;
      api("POST", "/api/outreach/queue/" + d.id + "/reject", { reason: why })
        .then(function () { say("Rejected #" + d.id + "."); load(); })
        .catch(function (e) { say("Could not reject #" + d.id + ": " + e.message); approve.disabled = reject.disabled = false; });
    });

    row.appendChild(approve);
    li.appendChild(row);
    li.appendChild(reasonLabel);
    var row2 = el("div", null, "row");
    row2.appendChild(reason);
    row2.appendChild(reject);
    li.appendChild(row2);
    return li;
  }

  function load() {
    if (!session && !token()) { say("Sign in with GitHub or enter the admin token to load drafts."); return; }
    say("Loading…");
    api("GET", "/api/outreach/queue").then(function (data) {
      list.textContent = "";
      var items = data.pending || [];
      $("pending-count").textContent = "(" + items.length + ")";
      items.forEach(function (d) { list.appendChild(renderDraft(d)); });
      say(items.length ? items.length + " draft(s) awaiting your decision." : "No drafts are waiting.");
    }).catch(function (e) { say("Could not load drafts: " + e.message); });
  }

  $("access-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var t = $("admin-token").value;
    if (t) sessionStorage.setItem(TOKEN_KEY, t);
    $("admin-token").value = "";
    $("admin-token").required = !token();
    sessionStorage.setItem(NAME_KEY, ($("approver").value || "").trim());
    load();
  });
  $("forget-token").addEventListener("click", function () {
    sessionStorage.removeItem(TOKEN_KEY);
    $("admin-token").required = true;
    list.textContent = "";
    $("pending-count").textContent = "";
    say("Token forgotten for this tab.");
  });

  function showIdentity() {
    var idEl = $("identity");
    if (session) {
      idEl.textContent = "Signed in as " + session.owner + " (GitHub). Approvals are recorded under this login.";
      $("admin-token").required = false;
      $("approver").required = false;
    } else {
      idEl.textContent = "Not signed in with GitHub. With the admin token, approvals are recorded as \"admin-token:\" plus the name you enter.";
    }
  }

  $("approver").value = sessionStorage.getItem(NAME_KEY) || "";
  fetch("/auth/me", { credentials: "same-origin", cache: "no-store" })
    .then(function (r) { return r.ok ? r.json() : {}; })
    .catch(function () { return {}; })
    .then(function (me) {
      if (me && me.authenticated && me.owner && me.csrf_token) {
        session = { owner: String(me.owner), csrf: String(me.csrf_token) };
      }
      showIdentity();
      if (session || token()) { $("admin-token").required = !session && !token(); load(); }
    });
})();
