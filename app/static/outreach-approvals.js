// GhostCorp owner console: the revenue loop without curl.
// No external resources, no innerHTML: every value from the API is rendered
// with textContent (or an input's value).
// Two ways in:
// - a verified GitHub owner session (cookie + CSRF header): decisions are
//   recorded under the GitHub login, whatever name is typed;
// - the admin token, kept only in sessionStorage for this tab and sent as
//   X-Federation-Admin: decisions are recorded as "admin-token:<your name>".
// Every approval sends the content hash shown on the page, so the server
// refuses it if the draft changed after you reviewed it.
// Nothing here sends email, creates a Gmail draft, charges money or contacts
// anyone: approving records a decision, the Gmail payload is JSON for you to
// use, "Record as sent" records what you already did in Gmail.
(function () {
  "use strict";
  var TOKEN_KEY = "ghostcorp.ownerAdminToken";
  var NAME_KEY = "ghostcorp.ownerApproverName";
  var FROM_KEY = "ghostcorp.ownerGmailAddress";
  var $ = function (id) { return document.getElementById(id); };
  var statusEl = $("status");
  var list = $("drafts");
  var session = null; // {owner, csrf} when a verified owner session exists
  var uid = 0;

  var STAGE_LABELS = { "new": "New", replied: "Replied", demo_booked: "Demo booked",
                       proposal_sent: "Proposal sent", won: "Won", lost: "Lost" };

  function say(msg) { statusEl.textContent = msg; }
  function token() { return sessionStorage.getItem(TOKEN_KEY) || ""; }
  function hasAccess() { return !!(session || token()); }
  function actorName() { return ($("approver").value || "").trim(); }
  function stageLabel(s) { return STAGE_LABELS[s] || String(s); }
  function money(n) { return "$" + Number(n || 0).toLocaleString("en-US"); }
  function show(v) { return v === null || v === undefined || v === "" ? "—" : String(v); }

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
          var d = data.detail;
          var detail = typeof d === "string" ? d
            : (d && typeof d.message === "string") ? d.message
            : (Array.isArray(d) && d[0] && d[0].msg) ? String(d[0].msg)
            : ("HTTP " + r.status);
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

  function button(text, cls) {
    var b = el("button", text, cls);
    b.type = "button";
    return b;
  }

  // A labelled input: returns {label, input}. The id is unique on the page.
  function field(labelText, type, attrs) {
    var id = "f" + (++uid);
    var label = el("label", labelText);
    label.htmlFor = id;
    var tag = (type === "textarea" || type === "select") ? type : "input";
    var input = el(tag);
    if (tag === "input") input.type = type || "text";
    input.id = id;
    Object.keys(attrs || {}).forEach(function (k) { input.setAttribute(k, attrs[k]); });
    return { label: label, input: input };
  }

  function preview(body) {
    body = body || "";
    return body.length > 1200 ? body.slice(0, 1200) + "\n…" : body;
  }

  function needAccess() {
    if (hasAccess()) return true;
    say("Sign in with GitHub or enter the admin token first.");
    $("admin-token").focus();
    return false;
  }

  function needName(what) {
    if (session || actorName()) return true;
    say("Enter your name before " + what + ".");
    $("approver").focus();
    return false;
  }

  function copyText(text, btn, out) {
    function done(ok) {
      out.textContent = ok ? "Copied to the clipboard." : "Copy failed; select the text and copy it yourself.";
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
    } else {
      done(false);
    }
    btn.focus();
  }

  // A read-only text box with a Copy button, for drafts and payloads.
  function copyBlock(container, labelText, text, rows) {
    var f = field(labelText, "textarea", { readonly: "readonly", rows: String(rows || 6), spellcheck: "false" });
    f.input.value = text;
    container.appendChild(f.label);
    container.appendChild(f.input);
    var row = el("div", null, "row");
    var copy = button("Copy", "secondary");
    copy.setAttribute("aria-describedby", f.input.id);
    var out = el("span", "", "hint");
    out.setAttribute("role", "status");
    copy.addEventListener("click", function () { copyText(f.input.value, copy, out); });
    row.appendChild(copy);
    row.appendChild(out);
    container.appendChild(row);
  }

  function dl(target, pairs) {
    target.textContent = "";
    pairs.forEach(function (p) {
      target.appendChild(el("dt", p[0]));
      target.appendChild(el("dd", show(p[1])));
    });
  }

  // ------------------------------------------------------------------ tabs
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
  var loaders = {};
  var loaded = {};

  function activate(tab, focus) {
    tabs.forEach(function (t) {
      var on = t === tab;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      $(t.getAttribute("aria-controls")).hidden = !on;
    });
    if (focus) tab.focus();
    var name = tab.id.replace("tab-", "");
    if (hasAccess() && loaders[name] && !loaded[name]) { loaded[name] = true; loaders[name](); }
  }

  tabs.forEach(function (t, i) {
    t.addEventListener("click", function () { activate(t, false); });
    t.addEventListener("keydown", function (ev) {
      var next = null;
      if (ev.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
      else if (ev.key === "ArrowLeft") next = tabs[(i - 1 + tabs.length) % tabs.length];
      else if (ev.key === "Home") next = tabs[0];
      else if (ev.key === "End") next = tabs[tabs.length - 1];
      if (next) { ev.preventDefault(); activate(next, true); }
    });
  });

  function currentTab() {
    return tabs.filter(function (t) { return t.getAttribute("aria-selected") === "true"; })[0] || tabs[0];
  }

  // ----------------------------------------------------------------- today
  function renderFunnel(target, funnel) {
    target.textContent = "";
    (funnel || []).forEach(function (f) {
      target.appendChild(el("li", stageLabel(f.stage) + ": " + f.deal_count));
    });
    if (!(funnel || []).length) target.appendChild(el("li", "No deals yet."));
  }

  function renderFlags(target, flags, empty) {
    target.textContent = "";
    (flags || []).forEach(function (f) {
      var li = el("li", null, "flag " + (f.severity === "critical" ? "critical" : "warning"));
      li.appendChild(el("strong", String(f.severity || "warning").toUpperCase() + ": "));
      li.appendChild(document.createTextNode(String(f.message || f.code || "")));
      if (f.action) li.appendChild(el("span", " Next step: " + f.action, "hint"));
      target.appendChild(li);
    });
    if (!(flags || []).length && empty) target.appendChild(el("li", empty));
  }

  function loadToday() {
    if (!needAccess()) return;
    say("Loading today…");
    var pause = api("GET", "/api/outreach/pause-state").then(function (p) {
      var summary = $("pause-summary");
      summary.textContent = p.paused
        ? "Queueing and Gmail payloads are PAUSED by sending health."
        : "Queueing is running.";
      summary.className = "pause-summary " + (p.paused ? "paused" : "running");
      renderFlags($("health-flags"), p.health_flags,
                  "No sending-health flags" + (p.latest_metrics_day ? " for " + p.latest_metrics_day : "") + ".");
      var w = p.window || {};
      var t = w.totals || {};
      $("window-summary").textContent = w.first_day
        ? "Last " + w.days + " days (" + w.first_day + " to " + w.last_day + "): " + show(t.emails_sent) +
          " sent, " + show(t.opt_outs) + " opt-outs and " + show(t.bounces) + " bounces not yet reviewed" +
          (w.acknowledged_through ? " (reviewed through " + w.acknowledged_through + ")" : "") +
          ". This 7-day check decides the pause."
        : "";
      renderFlags($("window-flags"), p.window_flags, "");
      var last = p.last_event;
      $("pause-last").textContent = last
        ? "Last event: " + last.action + " by " + show(last.actor) + " at " + show(last.created_at) +
          (last.metrics_day ? " (metrics day " + last.metrics_day + ")" : "") +
          (last.detail ? " — " + last.detail : "")
        : "No pause or resume has been recorded.";
      $("resume-form").hidden = !p.paused;
    });
    var digest = api("GET", "/api/revenue/digest").then(function (d) {
      var n = d.numbers || {};
      dl($("digest-numbers"), [
        ["Week", d.week_start + " to " + d.week_ending],
        ["Emails sent", n.emails_sent], ["Replies", n.replies],
        ["Positive replies", n.positive_replies],
        ["Positive per 100 sends", n.positive_replies_per_100_sends],
        ["Bounce rate %", n.bounce_rate_pct], ["Opt-out rate %", n.opt_out_rate_pct],
        ["Demos booked", n.demos_booked], ["Proposals sent", n.proposals_sent],
        ["Deals won", n.deals_won], ["MRR", n.mrr_usd === undefined ? null : money(n.mrr_usd)],
        ["New MRR", n.new_mrr_usd === undefined ? null : money(n.new_mrr_usd)],
        ["Open deals", n.open_deals]
      ]);
      $("digest-action").textContent = d.next_action ? "Next step: " + d.next_action.message : "";
      $("digest-text").textContent = d.text || "";
    });
    var funnel = api("GET", "/api/revenue/funnel").then(function (f) { renderFunnel($("funnel"), f.funnel); });
    Promise.all([pause, digest, funnel])
      .then(function () { say("Today is up to date."); })
      .catch(function (e) { say("Could not load everything for today: " + e.message); });
  }

  $("resume-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var reason = ($("resume-reason").value || "").trim();
    if (!reason) { say("Type a reason before resuming."); $("resume-reason").focus(); return; }
    if (!needAccess() || !needName("resuming")) return;
    api("POST", "/api/outreach/resume", { resumed_by: actorName(), note: reason })
      .then(function (r) {
        $("resume-reason").value = "";
        say(r.resumed ? "Resumed as " + r.resumed_by + ". Nothing was sent." : "Queueing was not paused.");
        loadToday();
      })
      .catch(function (e) { say("Could not resume: " + e.message); });
  });

  $("rollup-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (!needAccess()) return;
    var day = ($("rollup-day").value || "").trim();
    if (day && !/^\d{4}-\d{2}-\d{2}$/.test(day)) { say("Day must look like 2026-12-28."); $("rollup-day").focus(); return; }
    var out = $("rollup-result");
    out.textContent = "Running…";
    api("POST", "/api/revenue/rollup/auto", { day: day })
      .then(function (r) {
        var m = r.metrics || {};
        out.textContent = "Day " + show(m.day) + ": " + show(r.events_counted) + " events, " +
          show(m.emails_sent) + " sent, " + show(m.replies) + " replies. " +
          (r.should_pause_sending ? "Sending health says PAUSE." : "No pause needed.");
        loadToday();
      })
      .catch(function (e) { out.textContent = "Rollup failed: " + e.message; });
  });

  // ------------------------------------------------------------- approvals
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
    var approve = button("Approve (does not send)");
    approve.setAttribute("aria-describedby", headingId);
    var reasonId = "reason-" + d.id;
    var reasonLabel = el("label", "Reason to reject");
    reasonLabel.htmlFor = reasonId;
    var reason = el("input");
    reason.type = "text"; reason.id = reasonId; reason.maxLength = 500;
    var reject = button("Reject", "reject");
    reject.setAttribute("aria-describedby", headingId);

    approve.addEventListener("click", function () {
      if (!needName("approving")) return;
      if (!/^[0-9a-f]{64}$/.test(d.content_hash || "")) { say("Draft #" + d.id + " has no content hash; reload."); return; }
      approve.disabled = reject.disabled = true;
      // expected_hash is the hash displayed above: the server approves only that content.
      api("POST", "/api/outreach/queue/" + d.id + "/approve",
          { approved_by: actorName(), expected_hash: d.content_hash })
        .then(function (data) {
          var by = (data && data.draft && data.draft.approved_by) || "";
          say("Approved #" + d.id + (by ? " as " + by : "") + ". Nothing was sent.");
          loaded.approved = false;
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
    if (!needAccess()) return;
    say("Loading drafts…");
    api("GET", "/api/outreach/queue").then(function (data) {
      list.textContent = "";
      var items = data.pending || [];
      $("pending-count").textContent = "(" + items.length + ")";
      items.forEach(function (d) { list.appendChild(renderDraft(d)); });
      say(items.length ? items.length + " draft(s) awaiting your decision." : "No drafts are waiting.");
    }).catch(function (e) { say("Could not load drafts: " + e.message); });
  }

  $("queue-plan").addEventListener("click", function () {
    if (!needAccess()) return;
    var b = $("queue-plan");
    b.disabled = true;
    say("Planning today's drafts…");
    api("POST", "/api/outreach/queue", {})
      .then(function (r) {
        var cap = r.daily_cap || {};
        say("Queued " + (r.enqueued || []).length + " draft(s), skipped " + (r.skipped || []).length +
            "; " + show(cap.remaining) + " left under today's cap of " + show(cap.cap) + ". Nothing was sent.");
        load();
      })
      .catch(function (e) { say("Could not plan drafts: " + e.message); })
      .then(function () { b.disabled = false; });
  });

  // -------------------------------------------------------------- approved
  function renderApproved(item) {
    var d = item.draft || {};
    var id = item.queue_id;
    var li = el("li", null, "draft");
    var headingId = "approved-" + id + "-subject";
    var h = el("h3", d.subject || "(no subject)");
    h.id = headingId;
    li.setAttribute("aria-labelledby", headingId);
    li.appendChild(h);
    li.appendChild(el("p", "To: " + show(d.email), "meta"));
    li.appendChild(el("p", "Touch " + show(d.touch_number) + " · touch #" + id +
                      " · approved by " + show(d.approved_by) + " at " + show(d.approved_at), "meta"));
    if (item.sendable_now) {
      li.appendChild(el("p", "Passes the send-time checks now.", "meta ok"));
    } else {
      li.appendChild(el("p", "Not sendable now: " + show(item.problem), "meta flags"));
    }
    var det = el("details");
    det.appendChild(el("summary", "Body and footer"));
    det.appendChild(el("pre", preview(d.body)));
    det.appendChild(el("pre", d.footer || "(missing)"));
    li.appendChild(det);

    // Build the Gmail draft payload (creates nothing in Gmail).
    li.appendChild(el("h4", "Gmail draft payload"));
    li.appendChild(el("p", "Builds JSON for Gmail drafts.create. This does not create anything in Gmail and sends nothing.", "hint"));
    var build = button("Build Gmail draft payload", "secondary");
    build.setAttribute("aria-describedby", headingId);
    var payloadOut = el("div");
    build.addEventListener("click", function () {
      var from = ($("from-addr").value || "").trim();
      if (!from) { say("Enter your Gmail address (the From line) first."); $("from-addr").focus(); return; }
      sessionStorage.setItem(FROM_KEY, from);
      build.disabled = true;
      api("POST", "/api/outreach/approved/" + id + "/gmail-draft-payload", { from_addr: from })
        .then(function (r) {
          payloadOut.textContent = "";
          var json = JSON.stringify(r.payload);
          var raw = (r.payload && r.payload.message && r.payload.message.raw) || "";
          payloadOut.appendChild(el("p", "Payload built: " + json.length + " characters of JSON (raw message " +
                                    raw.length + " characters, base64url). Nothing was created in Gmail and nothing was sent.", "meta"));
          payloadOut.appendChild(el("p", "Gmail endpoint: " + show(r.gmail_endpoint), "hint"));
          copyBlock(payloadOut, "Payload JSON for drafts.create", json, 4);
          say("Built the Gmail draft payload for touch #" + id + ". Nothing was created or sent.");
        })
        .catch(function (e) { say("Could not build the payload for touch #" + id + ": " + e.message); })
        .then(function () { build.disabled = false; });
    });
    var brow = el("div", null, "row");
    brow.appendChild(build);
    li.appendChild(brow);
    li.appendChild(payloadOut);

    // Record as sent (after the owner sent it from Gmail).
    var form = el("form", null, "subform");
    form.setAttribute("autocomplete", "off");
    form.appendChild(el("h4", "Record as sent"));
    form.appendChild(el("p", "Only after you sent this email from Gmail yourself. This records it; it sends nothing.", "hint"));
    var msg = field("Gmail message id", "text", { maxlength: "300", required: "required", spellcheck: "false" });
    var thr = field("Gmail thread id (letters, digits, - and _)", "text",
                    { maxlength: "300", pattern: "[A-Za-z0-9_\\-]*", spellcheck: "false" });
    var confirmId = "f" + (++uid);
    var confirm = el("input");
    confirm.type = "checkbox"; confirm.id = confirmId;
    var confirmLabel = el("label", " I already sent this email from Gmail", "inline");
    confirmLabel.htmlFor = confirmId;
    confirmLabel.insertBefore(confirm, confirmLabel.firstChild);
    var rec = el("button", "Record as sent");
    rec.type = "submit";
    [msg.label, msg.input, thr.label, thr.input, confirmLabel].forEach(function (n) { form.appendChild(n); });
    var rrow = el("div", null, "row");
    rrow.appendChild(rec);
    form.appendChild(rrow);
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var m = (msg.input.value || "").trim();
      var t = (thr.input.value || "").trim();
      if (!m) { say("Enter the Gmail message id."); msg.input.focus(); return; }
      if (!/^[A-Za-z0-9_-]*$/.test(t)) { say("The thread id may contain only letters, digits, - and _."); thr.input.focus(); return; }
      if (!confirm.checked) { say("Tick \"I already sent this email from Gmail\" first."); confirm.focus(); return; }
      rec.disabled = true;
      api("POST", "/api/outreach/approved/" + id + "/mark-sent", { provider_message_id: m, thread_id: t })
        .then(function () { say("Recorded touch #" + id + " as sent. Nothing was sent by this page."); loadApproved(); })
        .catch(function (e) { say("Could not record touch #" + id + ": " + e.message); rec.disabled = false; });
    });
    li.appendChild(form);
    return li;
  }

  function loadApproved() {
    if (!needAccess()) return;
    say("Loading approved drafts…");
    api("GET", "/api/outreach/approved").then(function (data) {
      var target = $("approved");
      target.textContent = "";
      var items = data.approved || [];
      $("approved-count").textContent = "(" + items.length + ")";
      items.forEach(function (item) { target.appendChild(renderApproved(item)); });
      say(items.length ? items.length + " approved draft(s) not yet recorded as sent." : "No approved drafts are waiting.");
    }).catch(function (e) { say("Could not load approved drafts: " + e.message); });
  }

  // --------------------------------------------------------------- inbound
  function hours(seconds) {
    var h = Math.floor((seconds || 0) / 3600);
    var m = Math.floor(((seconds || 0) % 3600) / 60);
    return h + "h " + m + "m";
  }

  function renderInbound(r) {
    var li = el("li", null, "draft");
    var headingId = "inbound-" + r.request_id;
    var h = el("h3", show(r.business_name));
    h.id = headingId;
    li.setAttribute("aria-labelledby", headingId);
    if (r.older_than_1_business_hour) {
      var badge = el("span", "Overdue: older than 1 business hour", "badge");
      h.appendChild(document.createTextNode(" "));
      h.appendChild(badge);
    }
    li.appendChild(h);
    li.appendChild(el("p", "Request #" + r.request_id + " · status " + show(r.status) + " · package " + show(r.package), "meta"));
    li.appendChild(el("p", "Website: " + show(r.website_url), "meta"));
    li.appendChild(el("p", "Contact: " + show(r.contact_email) + " · permission " + show(r.contact_permission), "meta"));
    li.appendChild(el("p", "Waiting " + hours(r.age_business_seconds) + " of business hours (" + hours(r.age_seconds) + " in all)", "meta"));
    li.appendChild(el("p", "Audit findings: " + show(r.audit_findings) + " · reply draft " + (r.reply_draft_ready ? "ready" : "not drafted") +
                      " · " + (r.promoted ? "promoted to deal #" + r.deal_id : "not promoted"), "meta"));
    if (r.next_step) li.appendChild(el("p", "Next step: " + show(r.next_step.action) + " — " + show(r.next_step.guidance), "hint"));

    var out = el("div");
    var row = el("div", null, "row");
    var draft = button("Draft reply", "secondary");
    draft.setAttribute("aria-describedby", headingId);
    var promote = button(r.promoted ? "Promoted" : "Promote to deal", "secondary");
    promote.setAttribute("aria-describedby", headingId);
    promote.disabled = !!r.promoted;
    draft.addEventListener("click", function () {
      draft.disabled = true;
      api("POST", "/api/inbound/requests/" + r.request_id + "/draft-reply", {})
        .then(function (res) {
          var d = res.draft || {};
          out.textContent = "";
          out.appendChild(el("h4", "Reply draft (not sent)"));
          out.appendChild(el("p", "To: " + show(d.to) + " · Subject: " + show(d.subject), "meta"));
          out.appendChild(el("p", "Audit: " + show(d.audit_status) + " · contact permission " + show(res.contact_permission), "meta"));
          copyBlock(out, "Reply body (review, then send it yourself from Gmail)", d.body || "", 12);
          out.appendChild(el("p", "Content hash: " + show(d.content_hash), "hash"));
          say("Drafted a reply for request #" + r.request_id + ". Nothing was sent.");
        })
        .catch(function (e) { say("Could not draft a reply for request #" + r.request_id + ": " + e.message); })
        .then(function () { draft.disabled = false; });
    });
    promote.addEventListener("click", function () {
      promote.disabled = true;
      api("POST", "/api/inbound/requests/" + r.request_id + "/promote")
        .then(function (res) {
          var deal = res.deal || {};
          out.appendChild(el("p", (res.created ? "Opened deal #" : "Already a deal: #") + show(deal.id) +
                             " (" + stageLabel(deal.stage) + ", " + show(deal.package) + "). " +
                             show(res.package_reason) + (res.notes && res.notes.length ? " " + res.notes.join(" ") : ""), "meta"));
          promote.textContent = "Promoted";
          loaded.deals = false;
          say("Promoted request #" + r.request_id + ". Nothing was sent.");
        })
        .catch(function (e) { say("Could not promote request #" + r.request_id + ": " + e.message); promote.disabled = false; });
    });
    row.appendChild(draft);
    row.appendChild(promote);
    li.appendChild(row);
    li.appendChild(out);
    return li;
  }

  function loadInbound() {
    if (!needAccess()) return;
    say("Loading inbound requests…");
    api("GET", "/api/inbound/requests").then(function (data) {
      var target = $("inbound");
      target.textContent = "";
      var items = data.items || [];
      $("inbound-count").textContent = "(" + items.length + (data.overdue ? ", " + data.overdue + " overdue" : "") + ")";
      items.forEach(function (r) { target.appendChild(renderInbound(r)); });
      say(items.length ? items.length + " open inbound request(s)." : "No open inbound requests.");
    }).catch(function (e) { say("Could not load inbound requests: " + e.message); });
  }

  // ----------------------------------------------------------------- deals
  function renderInvoice(out, res) {
    var inv = res.invoice || {};
    out.textContent = "";
    out.appendChild(el("h4", "Invoice draft #" + show(res.invoice_id) + (res.created ? " (new)" : " (existing draft)")));
    var table = el("table");
    var cap = el("caption", "Lines (" + show(inv.currency) + ")");
    table.appendChild(cap);
    var head = el("tr");
    head.appendChild(el("th", "Description"));
    head.appendChild(el("th", "Amount"));
    head.firstChild.scope = "col"; head.lastChild.scope = "col";
    var thead = el("thead"); thead.appendChild(head); table.appendChild(thead);
    var tbody = el("tbody");
    (inv.lines || []).forEach(function (line) {
      var tr = el("tr");
      tr.appendChild(el("td", line.description));
      tr.appendChild(el("td", money(line.amount_usd), "num"));
      tbody.appendChild(tr);
    });
    var total = el("tr", null, "total");
    var th = el("th", "Total"); th.scope = "row";
    total.appendChild(th);
    total.appendChild(el("td", money(inv.amount_usd), "num"));
    tbody.appendChild(total);
    table.appendChild(tbody);
    out.appendChild(table);
    if (inv.requires_owner_pricing_approval) out.appendChild(el("p", "Pilot pricing: needs your pricing approval.", "meta flags"));
    out.appendChild(el("p", "No checkout was created and nothing was charged or sent. " + show(inv.next_step), "hint"));
  }

  function renderDeal(d) {
    var li = el("li", null, "draft");
    var headingId = "deal-" + d.id;
    var h = el("h3", "Deal #" + d.id + " · " + (d.lead_name || "lead #" + d.lead_id));
    h.id = headingId;
    li.setAttribute("aria-labelledby", headingId);
    li.appendChild(h);
    li.appendChild(el("p", "Stage: " + stageLabel(d.stage) + " · " + show(d.package) + " · " +
                      money(d.upfront_usd) + " upfront + " + money(d.monthly_usd) + "/month · lead #" + d.lead_id, "meta"));
    li.appendChild(el("p", "Opened " + show(d.created_at) + " · updated " + show(d.updated_at) +
                      (d.booked_at ? " · demo booked " + d.booked_at : "") + (d.won_at ? " · won " + d.won_at : ""), "meta"));
    if (d.lost_reason) li.appendChild(el("p", "Lost: " + d.lost_reason, "meta"));
    var out = el("div");

    var next = d.allowed_next || [];
    if (next.length) {
      var form = el("form", null, "subform");
      form.setAttribute("autocomplete", "off");
      var sel = field("Move to", "select");
      var select = sel.input;
      next.forEach(function (s) {
        var o = el("option", stageLabel(s));
        o.value = s;
        select.appendChild(o);
      });
      var lost = field("Reason it was lost (required for Lost)", "text", { maxlength: "500" });
      lost.label.hidden = lost.input.hidden = select.value !== "lost";
      select.addEventListener("change", function () {
        lost.label.hidden = lost.input.hidden = select.value !== "lost";
      });
      var go = el("button", "Advance");
      go.type = "submit";
      go.setAttribute("aria-describedby", headingId);
      [sel.label, select, lost.label, lost.input].forEach(function (n) { form.appendChild(n); });
      var row = el("div", null, "row");
      row.appendChild(go);
      form.appendChild(row);
      form.addEventListener("submit", function (ev) {
        ev.preventDefault();
        var to = select.value;
        if (next.indexOf(to) < 0) { say("That stage is not allowed from " + stageLabel(d.stage) + "."); return; }
        var why = (lost.input.value || "").trim();
        if (to === "lost" && !why) { say("Enter why deal #" + d.id + " was lost."); lost.input.focus(); return; }
        go.disabled = true;
        api("POST", "/api/deals/" + d.id + "/advance", { to_stage: to, lost_reason: to === "lost" ? why : "" })
          .then(function (res) {
            say("Deal #" + d.id + " is now " + stageLabel((res.deal || {}).stage || to) + ".");
            loadDeals();
          })
          .catch(function (e) { say("Could not advance deal #" + d.id + ": " + e.message); go.disabled = false; });
      });
      li.appendChild(form);
    }

    if (d.invoice_draft_allowed) {
      var inv = el("form", null, "subform");
      inv.setAttribute("autocomplete", "off");
      inv.appendChild(el("h4", "Invoice draft"));
      var opts = {};
      function check(name, text) {
        var id = "f" + (++uid);
        var c = el("input"); c.type = "checkbox"; c.id = id;
        var lab = el("label", " " + text, "inline"); lab.htmlFor = id;
        lab.insertBefore(c, lab.firstChild);
        inv.appendChild(lab);
        opts[name] = c;
      }
      if (d.package === "AI Front Desk") check("pilot", "Pilot offer ($0 setup; not on the published rate card)");
      if (d.package === "AI Website") check("care_plan", "Include the first month of the care plan");
      var make = el("button", "Draft invoice (no checkout)", "secondary");
      make.type = "submit";
      make.setAttribute("aria-describedby", headingId);
      var irow = el("div", null, "row");
      irow.appendChild(make);
      inv.appendChild(irow);
      inv.addEventListener("submit", function (ev) {
        ev.preventDefault();
        make.disabled = true;
        api("POST", "/api/deals/" + d.id + "/invoice-draft",
            { pilot: !!(opts.pilot && opts.pilot.checked), care_plan: !!(opts.care_plan && opts.care_plan.checked) })
          .then(function (res) { renderInvoice(out, res); say("Invoice draft ready for deal #" + d.id + ". No checkout, nothing charged."); })
          .catch(function (e) { say("Could not draft an invoice for deal #" + d.id + ": " + e.message); })
          .then(function () { make.disabled = false; });
      });
      li.appendChild(inv);
    }
    li.appendChild(out);
    return li;
  }

  function loadDeals() {
    if (!needAccess()) return;
    say("Loading deals…");
    var openOnly = $("deals-open-only").checked;
    var deals = api("GET", "/api/deals?include_closed=" + (openOnly ? "false" : "true")).then(function (data) {
      var target = $("deals");
      target.textContent = "";
      var items = data.deals || [];
      $("deals-count").textContent = "(" + items.length + ")";
      items.forEach(function (d) { target.appendChild(renderDeal(d)); });
      return items.length;
    });
    var funnel = api("GET", "/api/revenue/funnel").then(function (f) { renderFunnel($("deal-funnel"), f.funnel); });
    Promise.all([deals, funnel])
      .then(function (r) { say(r[0] ? r[0] + " deal(s)." : "No deals yet."); })
      .catch(function (e) { say("Could not load deals: " + e.message); });
  }

  // --------------------------------------------------------------- replies
  function renderBooking(b) {
    var li = el("li", null, "draft");
    var headingId = "booking-" + (++uid);
    var h = el("h3", "Reply to " + show(b.to) + " (" + show(b.label) + ")");
    h.id = headingId;
    li.setAttribute("aria-labelledby", headingId);
    li.appendChild(h);
    li.appendChild(el("p", "Lead #" + show(b.lead_id) + " · Gmail message " + show(b.message_id), "meta"));
    if (b.needs_owner_edit) li.appendChild(el("p", "Needs your edit before sending.", "meta flags"));
    (b.warnings || []).forEach(function (w) { li.appendChild(el("p", "Warning: " + w, "meta flags")); });
    copyBlock(li, "Booking reply draft (edit, then send it yourself from Gmail)", b.draft || "", 8);
    var out = el("p", "", "meta");
    out.setAttribute("role", "status");
    if (b.lead_id) {
      var open = button("Open a deal for lead #" + b.lead_id, "secondary");
      open.setAttribute("aria-describedby", headingId);
      open.addEventListener("click", function () {
        open.disabled = true;
        api("POST", "/api/deals", { lead_id: Number(b.lead_id) })
          .then(function (res) {
            var deal = res.deal || {};
            out.textContent = (res.created ? "Opened deal #" : "Lead already has open deal #") + show(deal.id) +
              " (" + stageLabel(deal.stage) + ", " + show(deal.package) + ").";
            loaded.deals = false;
          })
          .catch(function (e) { out.textContent = "Could not open a deal: " + e.message; open.disabled = false; });
      });
      var row = el("div", null, "row");
      row.appendChild(open);
      li.appendChild(row);
    }
    li.appendChild(out);
    return li;
  }

  $("replies-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (!needAccess()) return;
    var parsed;
    try { parsed = JSON.parse($("replies-json").value || ""); }
    catch (e) { say("The messages are not valid JSON: " + e.message); $("replies-json").focus(); return; }
    var messages = Array.isArray(parsed) ? parsed : (parsed && Array.isArray(parsed.messages) ? parsed.messages : null);
    if (!messages) { say("Paste a JSON array of messages (or an object with a \"messages\" array)."); $("replies-json").focus(); return; }
    if (messages.length > 500) { say("At most 500 messages per ingest; split the batch."); return; }
    if (messages.some(function (m) { return !m || typeof m !== "object" || Array.isArray(m); })) {
      say("Every message must be a JSON object."); return;
    }
    var owner = ($("owner-address").value || "").trim();
    if (owner) sessionStorage.setItem(FROM_KEY, owner);
    say("Ingesting " + messages.length + " message(s)…");
    api("POST", "/api/replies/ingest", { messages: messages, owner_address: owner })
      .then(function (r) {
        dl($("replies-counts"), [
          ["Recorded replies", (r.processed || []).length],
          ["Booking drafts", (r.booking_drafts || []).length],
          ["Suppressed (stop or bounce)", (r.processed || []).filter(function (p) { return p.suppressed; }).length],
          ["Unmatched", r.unmatched], ["Already ingested", r.skipped_processed], ["Your own mail", r.skipped_own]
        ]);
        renderFlags($("replies-warnings"), (r.warnings || []).map(function (w) { return { severity: "warning", message: w }; }), "");
        var target = $("booking-drafts");
        target.textContent = "";
        (r.booking_drafts || []).forEach(function (b) { target.appendChild(renderBooking(b)); });
        if (!(r.booking_drafts || []).length) target.appendChild(el("li", "No booking drafts in this batch."));
        say("Ingested: " + (r.processed || []).length + " recorded, " + show(r.unmatched) + " unmatched, " +
            show(r.skipped_processed) + " already seen. Nothing was sent.");
        loaded.today = false; loaded.deals = false;
      })
      .catch(function (e) { say("Could not ingest replies: " + e.message); });
  });

  // ---------------------------------------------------------------- wiring
  loaders = { today: loadToday, approvals: load, approved: loadApproved,
              inbound: loadInbound, deals: loadDeals };
  $("today-refresh").addEventListener("click", loadToday);
  $("queue-refresh").addEventListener("click", load);
  $("approved-refresh").addEventListener("click", loadApproved);
  $("inbound-refresh").addEventListener("click", loadInbound);
  $("deals-refresh").addEventListener("click", loadDeals);
  $("deals-open-only").addEventListener("change", loadDeals);

  function reloadCurrent() {
    loaded = {};
    activate(currentTab(), false);
  }

  $("access-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var t = $("admin-token").value;
    if (t) sessionStorage.setItem(TOKEN_KEY, t);
    $("admin-token").value = "";
    $("admin-token").required = !token() && !session;
    sessionStorage.setItem(NAME_KEY, actorName());
    if (!needAccess()) return;
    reloadCurrent();
  });
  $("forget-token").addEventListener("click", function () {
    sessionStorage.removeItem(TOKEN_KEY);
    $("admin-token").required = !session;
    ["drafts", "approved", "inbound", "deals", "booking-drafts"].forEach(function (id) { $(id).textContent = ""; });
    ["pending-count", "approved-count", "inbound-count", "deals-count"].forEach(function (id) { $(id).textContent = ""; });
    loaded = {};
    say("Token forgotten for this tab.");
  });

  function showIdentity() {
    var idEl = $("identity");
    if (session) {
      idEl.textContent = "Signed in as " + session.owner + " (GitHub). Decisions are recorded under this login.";
      $("admin-token").required = false;
      $("approver").required = false;
    } else {
      idEl.textContent = "Not signed in with GitHub. With the admin token, decisions are recorded as \"admin-token:\" plus the name you enter.";
    }
  }

  $("approver").value = sessionStorage.getItem(NAME_KEY) || "";
  $("from-addr").value = $("owner-address").value = sessionStorage.getItem(FROM_KEY) || "";
  fetch("/auth/me", { credentials: "same-origin", cache: "no-store" })
    .then(function (r) { return r.ok ? r.json() : {}; })
    .catch(function () { return {}; })
    .then(function (me) {
      if (me && me.authenticated && me.owner && me.csrf_token) {
        session = { owner: String(me.owner), csrf: String(me.csrf_token) };
      }
      showIdentity();
      if (hasAccess()) { $("admin-token").required = false; reloadCurrent(); }
      else say("Sign in with GitHub or enter the admin token to load the console.");
    });
})();
