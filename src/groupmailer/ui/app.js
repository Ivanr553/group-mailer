/* Group Mailer UI. Vanilla JS, no build step.
 * Talks to Python through window.pywebview.api.<method>(...), which returns a
 * Promise of {ok: true, data} or {error: {type, message}} (docs/v1-design.md).
 */
(function () {
  "use strict";

  // ------------------------------------------------------------------ text
  var GENERIC = "Something went wrong and that didn't work. Please try again.";
  var CONFLICT_MSG = "This was changed on another computer, so I reloaded it.";
  var BUILTINS = ["first_name", "last_name", "email"];

  // --------------------------------------------------------------- helpers
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s === null || s === undefined ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }
  function people(n) { return plural(n, "person", "people"); }
  function humanize(v) {
    var s = String(v || "").replace(/_/g, " ");
    return s.charAt(0).toUpperCase() + s.slice(1);
  }
  function snake(s) {
    return String(s || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  }
  var VAR_RE = /\{\{\s*([A-Za-z0-9_]+)\s*\}\}/g;
  function variablesIn() {
    var seen = [], m;
    for (var i = 0; i < arguments.length; i++) {
      var s = arguments[i] || "";
      VAR_RE.lastIndex = 0;
      while ((m = VAR_RE.exec(s))) {
        var v = m[1].toLowerCase();
        if (seen.indexOf(v) < 0) seen.push(v);
      }
    }
    return seen;
  }
  function highlightVars(escaped) {
    return escaped.replace(/\{\{\s*([A-Za-z0-9_]+)\s*\}\}/g, '<span class="var-missing">{{$1}}</span>');
  }
  function renderBody(text) {
    var paras = String(text || "").replace(/\r\n/g, "\n").split(/\n\s*\n/);
    return paras.map(function (p) {
      return "<p>" + highlightVars(esc(p)).replace(/\n/g, "<br>") + "</p>";
    }).join("");
  }
  function titleFromFile(name) {
    var stem = String(name || "").replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
    return stem.replace(/\s+/g, " ").replace(/\b([a-z])/g, function (c) { return c.toUpperCase(); });
  }
  // History stores the subject as typed; show it with the per-email values filled in.
  function sendSubject(s) {
    var vars = s.emailVars || {};
    var text = String(s.subject || "").replace(VAR_RE, function (all, name) {
      var v = vars[name.toLowerCase()];
      return v ? v : all;
    });
    return text || "(no subject)";
  }
  function firstWord(s) { return String(s || "").trim().split(/\s+/)[0] || ""; }

  function parseDate(iso) { var d = new Date(iso); return isNaN(d) ? null : d; }
  function fmtDate(iso) {
    var d = parseDate(iso); if (!d) return "";
    var today = new Date(), y = new Date(); y.setDate(today.getDate() - 1);
    if (d.toDateString() === today.toDateString()) return "Today";
    if (d.toDateString() === y.toDateString()) return "Yesterday";
    var opts = { month: "short", day: "numeric" };
    if (d.getFullYear() !== today.getFullYear()) opts.year = "numeric";
    return d.toLocaleDateString(undefined, opts);
  }
  function fmtDateInline(iso) { return fmtDate(iso).replace(/^(Today|Yesterday)$/, function (m) { return m.toLowerCase(); }); }
  function fmtTime(iso) {
    var d = parseDate(iso); return d ? d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" }) : "";
  }
  function fmtDateTime(iso) {
    var d = parseDate(iso); if (!d) return "";
    return d.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" }) + " at " + fmtTime(iso);
  }
  function fmtWhen(iso) {
    var day = fmtDate(iso);
    return day + ", " + fmtTime(iso);
  }

  var ICONS = {
    send: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.4 20.4a1 1 0 0 1-1.3-1.2L4.3 12 2.1 4.8a1 1 0 0 1 1.3-1.2l18 7.5a1 1 0 0 1 0 1.8l-18 7.5ZM6 13l-1.4 4.6L17.4 12 4.6 6.4 6 11h6a1 1 0 1 1 0 2H6Z"/></svg>',
    sheet: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 2h8l6 6v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm7 1.5V8a1 1 0 0 0 1 1h4.5L13 3.5ZM7 12v7h10v-7H7Zm2 2h2v1.5H9V14Zm4 0h2v1.5h-2V14Zm-4 3h2v1H9v-1Zm4 0h2v1h-2v-1Z"/></svg>',
    groups: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 11a4 4 0 1 1 0-8 4 4 0 0 1 0 8Zm0-2a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm8 3a3 3 0 1 1 0-6 3 3 0 0 1 0 6Zm0-2a1 1 0 1 0 0-2 1 1 0 0 0 0 2ZM1 20c0-3.3 3.6-6 8-6s8 2.7 8 6a1 1 0 1 1-2 0c0-2-2.7-4-6-4s-6 2-6 4a1 1 0 1 1-2 0Zm17.5-5.8a1 1 0 0 1 1.3-.5C21.7 14.6 23 16.2 23 18a1 1 0 1 1-2 0c0-.9-.7-1.9-2-2.5a1 1 0 0 1-.5-1.3Z"/></svg>',
    template: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm0 2v14h14V5H5Zm2 3h10v2H7V8Zm0 4h10v2H7v-2Zm0 4h6v2H7v-2Z"/></svg>',
    check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20Zm4.3 6.3-5.8 5.8-2.8-2.8a1 1 0 1 0-1.4 1.4l3.5 3.5a1 1 0 0 0 1.4 0l6.5-6.5a1 1 0 0 0-1.4-1.4Z"/></svg>'
  };

  // ------------------------------------------------------------------ api
  var isMock = !!(window.pywebview && window.pywebview.__mock);
  var apiReady = new Promise(function (resolve) {
    function ready() { return window.pywebview && window.pywebview.api && typeof window.pywebview.api.get_status === "function"; }
    if (ready()) { resolve(); return; }
    window.addEventListener("pywebviewready", function () { resolve(); });
    var poll = setInterval(function () { if (ready()) { clearInterval(poll); resolve(); } }, 200);
    setTimeout(function () {
      if (!ready()) {
        var main = $("#main");
        if (main) main.innerHTML = '<div class="box warning"><p class="box-title">Still starting…</p><p>Group Mailer is taking longer than usual to start. If nothing happens, close it and open it again.</p></div>';
      }
    }, 10000);
  });

  function call(method) {
    var args = Array.prototype.slice.call(arguments, 1);
    return apiReady.then(function () {
      var fn = window.pywebview.api[method];
      if (typeof fn !== "function") return { error: { type: "UnexpectedError", message: GENERIC } };
      return Promise.resolve(fn.apply(window.pywebview.api, args)).then(function (res) {
        if (res && (res.ok || res.error)) return res;
        return { error: { type: "UnexpectedError", message: GENERIC } };
      });
    }).catch(function (e) {
      if (window.console) console.error(method, e);
      return { error: { type: "UnexpectedError", message: GENERIC } };
    });
  }
  function errMsg(res) { return (res && res.error && res.error.message) || GENERIC; }
  function isConflict(res) { return res && res.error && res.error.type === "ConflictError"; }

  // ---------------------------------------------------------------- state
  function emptyCompose() {
    return { groupId: null, group: null, templateId: null, templateName: "", subject: "", body: "", emailVars: {} };
  }
  var state = {
    status: null,
    settings: null,
    compose: emptyCompose(),
    preview: null,
    lastSend: null,
    scan: null,
    notice: null,      // shown once at the top of the next screen render
    history: null
  };

  // ------------------------------------------------------------ ui pieces
  function toast(msg) {
    var t = $("#toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove("show"); }, 4200);
  }
  function errorBox(msg) {
    return '<div class="box danger" role="alert"><p>' + esc(msg) + "</p></div>";
  }
  function showError(el, msg) { if (el) el.innerHTML = msg ? errorBox(msg) : ""; }
  function noticeHtml() {
    if (!state.notice) return "";
    var n = state.notice; state.notice = null;
    return '<div class="box info" role="status" style="margin:0 0 20px"><p>' + esc(n) + "</p></div>";
  }
  function busy(btn, label) {
    var old = btn.innerHTML, wasDisabled = btn.disabled;
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner" aria-hidden="true"></span> ' + esc(label);
    return function () { btn.disabled = wasDisabled; btn.innerHTML = old; };
  }
  function on(sel, evt, fn, root) {
    $$(sel, root).forEach(function (el) { el.addEventListener(evt, fn); });
  }
  function practice() { return state.settings ? state.settings.senderMode === "dryrun" : (state.status && state.status.senderMode === "dryrun"); }

  function renderBanners(routeName) {
    var b = [];
    var s = state.status;
    if (s && practice() && routeName !== "preview" && routeName !== "sent") {
      b.push('<div class="banner practice" role="note"><span><strong>Practice mode:</strong> emails are saved, not sent.</span> <a href="#settings">Change in Settings</a></div>');
    }
    if (s && s.dataFolderExists === false) {
      b.push('<div class="banner warning" role="alert"><span>Group Mailer can\'t find its data folder.</span> <a href="#settings">Check Settings</a></div>');
    }
    if (s && s.conflicts && s.conflicts.length) {
      b.push('<div class="banner warning" role="note"><span>OneDrive made duplicate copies of ' + plural(s.conflicts.length, "file", "files") + '.</span> <a href="#settings">See what to do</a></div>');
    }
    $("#banners").innerHTML = b.join("");
    var foot = [];
    if (isMock) foot.push('<span class="pill practice">Sample data</span>');
    if (s && s.computerName) foot.push("<div>This computer: " + esc(s.computerName) + "</div>");
    $("#sidebar-foot").innerHTML = foot.join("");
  }

  function refreshStatus() {
    return Promise.all([call("get_status"), call("get_settings")]).then(function (r) {
      if (r[0].ok) state.status = r[0].data;
      if (r[1].ok) state.settings = r[1].data;
      return r;
    });
  }

  // --------------------------------------------------------------- router
  var NAV_FOR = {
    home: "home", send: "send", preview: "send", sent: "send",
    groups: "groups", group: "groups", "import": "import", "import-summary": "import",
    templates: "templates", template: "templates", history: "history", settings: "settings"
  };
  var renderToken = 0;
  var lastRoute = null;

  function parseRoute() {
    var h = (location.hash || "#home").replace(/^#/, "");
    var i = h.indexOf("/");
    var name = i < 0 ? h : h.slice(0, i);
    var arg = i < 0 ? null : decodeURIComponent(h.slice(i + 1));
    if (!SCREENS[name]) name = "home";
    return { name: name, arg: arg, key: h };
  }

  function go(hash, replace) {
    if (location.hash === hash) { render(); return; }
    if (replace) location.replace(hash); else location.hash = hash;
  }

  function render() {
    var r = parseRoute();
    var token = ++renderToken;
    var navName = NAV_FOR[r.name] || "home";
    $$(".nav-list a").forEach(function (a) {
      if (a.getAttribute("data-nav") === navName) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    renderBanners(r.name);
    var main = $("#main");
    var routeChanged = r.key !== lastRoute;
    lastRoute = r.key;
    var ctx = {
      main: main,
      arg: r.arg,
      alive: function () { return token === renderToken; }
    };
    Promise.resolve(SCREENS[r.name](ctx)).then(function () {
      if (!ctx.alive()) return;
      if (routeChanged) {
        window.scrollTo(0, 0);
        var h1 = $("h1", main);
        if (h1) { h1.setAttribute("tabindex", "-1"); h1.focus({ preventScroll: true }); }
      }
    }).catch(function (e) {
      if (window.console) console.error(e);
      main.innerHTML = errorBox(GENERIC);
    });
  }

  // ================================================================ HOME
  function screenHome(ctx) {
    return call("list_history", 3).then(function (res) {
      if (!ctx.alive()) return;
      var h = new Date().getHours();
      var greet = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
      var sends = res.ok ? res.data.slice(0, 3) : [];
      var recent;
      if (!res.ok) recent = errorBox(errMsg(res));
      else if (!sends.length) recent = '<div class="empty">Nothing sent yet. When you send an email it shows up here.</div>';
      else recent = '<ul class="list">' + sends.map(sendRow).join("") + "</ul>";

      ctx.main.innerHTML = noticeHtml() +
        '<div class="page-head"><div><h1>' + greet + '</h1><p class="sub">What would you like to do?</p></div></div>' +
        '<div class="tiles">' +
        tile("#send", "send", "Send an email", "Pick a group and an email, check it, then send.", true) +
        tile("#import", "sheet", "Import a spreadsheet", "Turn an Excel or CSV file into a group.") +
        tile("#groups", "groups", "Groups", "See who's in each group and make changes.") +
        tile("#templates", "template", "Templates", "Emails you can reuse, with names filled in for you.") +
        "</div>" +
        '<section class="section" aria-labelledby="recent-h"><div class="section-head"><h2 id="recent-h">Recent emails</h2>' +
        (sends.length ? '<a href="#history">See all</a>' : "") + "</div>" + recent + "</section>";
      on(".tile[href='#send']", "click", function () { state.compose = emptyCompose(); state.preview = null; }, ctx.main);
    });
  }
  function tile(href, icon, title, sub, main) {
    return '<a class="tile' + (main ? " main" : "") + '" href="' + href + '"><span class="tile-icon">' + ICONS[icon] +
      '</span><span><span class="tile-title">' + esc(title) + '</span><span class="tile-sub" style="display:block">' + esc(sub) + "</span></span></a>";
  }
  function modePill(mode) {
    return mode === "dryrun" ? '<span class="pill practice">Practice</span>' : '<span class="pill sent">Sent</span>';
  }
  function sendRow(s) {
    return '<li><a class="list-item" href="#history/' + encodeURIComponent(s.id) + '"><span class="li-main"><span class="li-title">' +
      esc(sendSubject(s)) + '</span><span class="li-sub" style="display:block">To ' + esc(s.groupName) + " · " +
      people(s.sentCount) + (s.failedCount ? ", " + s.failedCount + " failed" : "") + '</span></span><span class="li-side">' +
      esc(fmtDate(s.sentAt)) + "<br>" + modePill(s.mode) + '</span><span class="chev" aria-hidden="true">›</span></a></li>';
  }

  // ============================================================== GROUPS
  function screenGroups(ctx) {
    return call("list_groups").then(function (res) {
      if (!ctx.alive()) return;
      var head = '<div class="page-head"><div><h1>Groups</h1><p class="sub">Everyone who uses this OneDrive folder sees the same groups.</p></div>' +
        '<div class="actions"><a class="btn" href="#import">Import a spreadsheet</a><button class="btn primary" id="new-group">New group</button></div></div>';
      var form = '<div class="card" id="new-group-form" hidden><h2>New group</h2>' +
        '<div class="inline-form" style="margin-top:14px"><div class="field"><label for="ng-name">Group name</label>' +
        '<input type="text" id="ng-name" placeholder="For example: Spring Volunteers" maxlength="255"></div>' +
        '<button class="btn primary" id="ng-create">Create group</button><button class="btn" id="ng-cancel">Cancel</button></div>' +
        '<p class="hint subtle small" style="margin-top:8px">You can add people after it\'s created, or import them from a spreadsheet.</p>' +
        '<div class="alert" id="ng-alert"></div></div>';
      var body;
      if (!res.ok) body = errorBox(errMsg(res));
      else if (!res.data.length) body = '<div class="empty"><p>You don\'t have any groups yet.</p><a class="btn primary" href="#import">Import a spreadsheet</a></div>';
      else body = '<ul class="list" style="margin-top:20px">' + res.data.map(function (g) {
        return '<li><a class="list-item" href="#group/' + encodeURIComponent(g.id) + '"><span class="li-main"><span class="li-title">' + esc(g.name) +
          '</span><span class="li-sub" style="display:block">Changed ' + esc(fmtDateInline(g.updatedAt)) +
          (g.updatedBy ? " on " + esc(g.updatedBy) : "") + '</span></span><span class="li-side">' + people(g.memberCount) +
          '</span><span class="chev" aria-hidden="true">›</span></a></li>';
      }).join("") + "</ul>";
      ctx.main.innerHTML = noticeHtml() + head + form + body;

      var formEl = $("#new-group-form");
      $("#new-group").addEventListener("click", function () { formEl.hidden = false; $("#ng-name").focus(); });
      $("#ng-cancel").addEventListener("click", function () { formEl.hidden = true; showError($("#ng-alert"), ""); });
      function create() {
        var name = $("#ng-name").value.trim();
        if (!name) { showError($("#ng-alert"), "Give the group a name."); $("#ng-name").focus(); return; }
        var done = busy($("#ng-create"), "Creating…");
        call("create_group", name, []).then(function (r) {
          done();
          if (!r.ok) { showError($("#ng-alert"), errMsg(r)); return; }
          toast(r.data.name + " created.");
          go("#group/" + encodeURIComponent(r.data.id));
        });
      }
      $("#ng-create").addEventListener("click", create);
      $("#ng-name").addEventListener("keydown", function (e) { if (e.key === "Enter") create(); });
    });
  }

  function screenGroup(ctx) {
    var id = ctx.arg;
    var group = null;
    var ui = { search: "", selected: {}, mode: null };

    function load() {
      return call("get_group", id).then(function (res) {
        if (!ctx.alive()) return;
        if (!res.ok) {
          ctx.main.innerHTML = '<a class="back" href="#groups">‹ All groups</a><h1>Group</h1>' + errorBox(errMsg(res));
          return;
        }
        group = res.data;
        ui.selected = {};
        draw();
      });
    }
    function conflictReload() { state.notice = CONFLICT_MSG; ui.mode = null; return load(); }

    function fieldKeys() {
      var keys = [];
      group.members.forEach(function (m) {
        Object.keys(m.fields || {}).forEach(function (k) { if (keys.indexOf(k) < 0) keys.push(k); });
      });
      return keys.slice(0, 4);
    }
    function visibleMembers() {
      var q = ui.search.trim().toLowerCase();
      if (!q) return group.members;
      return group.members.filter(function (m) {
        return (m.email + " " + m.firstName + " " + m.lastName).toLowerCase().indexOf(q) >= 0;
      });
    }
    function selectedEmails() { return Object.keys(ui.selected).filter(function (k) { return ui.selected[k]; }); }

    function rowsHtml() {
      var keys = fieldKeys();
      var list = visibleMembers();
      if (!group.members.length) return '<tr><td colspan="' + (3 + keys.length) + '" class="subtle">Nobody is in this group yet. Add someone above, or import a spreadsheet.</td></tr>';
      if (!list.length) return '<tr><td colspan="' + (3 + keys.length) + '" class="subtle">Nobody matches “' + esc(ui.search) + '”.</td></tr>';
      return list.map(function (m) {
        var sel = !!ui.selected[m.email];
        var name = (m.firstName + " " + m.lastName).trim();
        return '<tr class="' + (sel ? "selected" : "") + '"><td class="check"><input type="checkbox" data-email="' + esc(m.email) + '"' + (sel ? " checked" : "") +
          ' aria-label="Select ' + esc(name || m.email) + '"></td><td>' + (name ? esc(name) : '<span class="subtle">No name</span>') + "</td><td>" + esc(m.email) + "</td>" +
          keys.map(function (k) { return "<td>" + esc((m.fields || {})[k] || "") + "</td>"; }).join("") + "</tr>";
      }).join("");
    }

    function draw() {
      var n = group.members.length;
      var keys = fieldKeys();
      var sel = selectedEmails();
      var modeHtml = "";
      if (ui.mode === "rename") {
        modeHtml = '<div class="card"><h2>Rename this group</h2><div class="inline-form" style="margin-top:14px"><div class="field"><label for="rn-name">New name</label>' +
          '<input type="text" id="rn-name" maxlength="255" value="' + esc(group.name) + '"></div><button class="btn primary" id="rn-save">Save name</button>' +
          '<button class="btn" data-cancel>Cancel</button></div><div class="alert" id="rn-alert"></div></div>';
      } else if (ui.mode === "delete") {
        modeHtml = '<div class="box danger confirm" role="alertdialog" aria-labelledby="del-h"><p class="box-title" id="del-h">Delete ' + esc(group.name) + "?</p>" +
          "<p>This removes the group and its " + people(n) + " from every computer that uses this OneDrive folder. Emails you've already sent aren't affected.</p>" +
          '<div class="box-actions"><button class="btn danger" id="del-yes">Yes, delete this group</button><button class="btn" data-cancel>Cancel</button></div>' +
          '<div class="alert" id="del-alert"></div></div>';
      }
      var removeConfirm = "";
      if (ui.mode === "remove" && sel.length) {
        removeConfirm = '<div class="box warning confirm" role="alertdialog" aria-labelledby="rm-h"><p class="box-title" id="rm-h">Remove ' + people(sel.length) + " from " + esc(group.name) + "?</p>" +
          "<p>" + esc(sel.slice(0, 5).join(", ")) + (sel.length > 5 ? " and " + (sel.length - 5) + " more" : "") + "</p>" +
          '<div class="box-actions"><button class="btn danger" id="rm-yes">Yes, remove ' + people(sel.length) + '</button><button class="btn" data-cancel>Keep them</button></div>' +
          '<div class="alert" id="rm-alert"></div></div>';
      }
      ctx.main.innerHTML = noticeHtml() +
        '<a class="back" href="#groups">‹ All groups</a>' +
        '<div class="page-head"><div><h1>' + esc(group.name) + '</h1><p class="sub">' + people(n) + " · Changed " + esc(fmtDateInline(group.updatedAt)) +
        (group.updatedBy ? " on " + esc(group.updatedBy) : "") + "</p></div>" +
        '<div class="actions"><button class="btn primary" id="g-send"' + (n ? "" : " disabled") + '>Send an email</button><button class="btn" id="g-rename">Rename</button>' +
        '<button class="btn" id="g-delete">Delete group</button></div></div>' + modeHtml +
        '<section class="card" aria-labelledby="add-h" style="margin-top:20px"><h2 id="add-h">Add a person</h2>' +
        '<div class="inline-form" style="margin-top:14px">' +
        '<div class="field"><label for="ap-first">First name</label><input type="text" id="ap-first" autocomplete="off"></div>' +
        '<div class="field"><label for="ap-last">Last name</label><input type="text" id="ap-last" autocomplete="off"></div>' +
        '<div class="field" style="flex-basis:240px"><label for="ap-email">Email address</label><input type="email" id="ap-email" autocomplete="off" placeholder="name@example.org"></div>' +
        '<button class="btn primary" id="ap-add">Add person</button></div><div class="alert" id="ap-alert"></div></section>' +
        '<section class="section" aria-labelledby="mem-h"><h2 id="mem-h">People in this group</h2>' +
        '<div class="toolbar"><label class="visually-hidden" for="m-search">Search by name or email</label>' +
        '<input type="search" id="m-search" placeholder="Search by name or email" value="' + esc(ui.search) + '">' +
        '<span class="spacer"></span><button class="btn" id="m-remove"' + (sel.length ? "" : " disabled") + ">" +
        (sel.length ? "Remove " + people(sel.length) : "Remove selected") + "</button></div>" + removeConfirm +
        '<div class="table-wrap"><table><thead><tr><th class="check"><input type="checkbox" id="m-all" aria-label="Select everyone shown"></th>' +
        "<th>Name</th><th>Email</th>" + keys.map(function (k) { return "<th>" + esc(humanize(k)) + "</th>"; }).join("") +
        '</tr></thead><tbody id="m-rows">' + rowsHtml() + "</tbody></table></div></section>";

      on("[data-cancel]", "click", function () { ui.mode = null; draw(); }, ctx.main);
      $("#g-send").addEventListener("click", function () {
        state.compose = emptyCompose(); state.compose.groupId = group.id; state.preview = null; go("#send");
      });
      $("#g-rename").addEventListener("click", function () { ui.mode = "rename"; draw(); var i = $("#rn-name"); i.focus(); i.select(); });
      $("#g-delete").addEventListener("click", function () { ui.mode = "delete"; draw(); $("#del-yes").focus(); });

      if (ui.mode === "rename") {
        var saveName = function () {
          var name = $("#rn-name").value.trim();
          if (!name) { showError($("#rn-alert"), "Give the group a name."); return; }
          var done = busy($("#rn-save"), "Saving…");
          call("rename_group", group.id, name, group.version).then(function (r) {
            done();
            if (isConflict(r)) return conflictReload();
            if (!r.ok) { showError($("#rn-alert"), errMsg(r)); return; }
            group = r.data; ui.mode = null; draw(); toast("Group renamed.");
          });
        };
        $("#rn-save").addEventListener("click", saveName);
        $("#rn-name").addEventListener("keydown", function (e) { if (e.key === "Enter") saveName(); if (e.key === "Escape") { ui.mode = null; draw(); } });
      }
      if (ui.mode === "delete") {
        $("#del-yes").addEventListener("click", function () {
          var done = busy($("#del-yes"), "Deleting…");
          call("delete_group", group.id).then(function (r) {
            done();
            if (!r.ok) { showError($("#del-alert"), errMsg(r)); return; }
            if (state.compose.groupId === group.id) state.compose = emptyCompose();
            toast(group.name + " was deleted.");
            go("#groups");
          });
        });
      }
      if (ui.mode === "remove" && sel.length) {
        $("#rm-yes").addEventListener("click", function () {
          var done = busy($("#rm-yes"), "Removing…");
          call("remove_members", group.id, sel, group.version).then(function (r) {
            done();
            if (isConflict(r)) return conflictReload();
            if (!r.ok) { showError($("#rm-alert"), errMsg(r)); return; }
            group = r.data.group; ui.selected = {}; ui.mode = null; draw();
            toast("Removed " + people(r.data.removedCount) + ".");
          });
        });
      }

      function addPerson() {
        var email = $("#ap-email").value.trim();
        var alertEl = $("#ap-alert");
        if (!email) { showError(alertEl, "Type their email address."); $("#ap-email").focus(); return; }
        var member = { email: email, firstName: $("#ap-first").value.trim(), lastName: $("#ap-last").value.trim(), fields: {} };
        var done = busy($("#ap-add"), "Adding…");
        call("add_members", group.id, [member], group.version).then(function (r) {
          done();
          if (isConflict(r)) return conflictReload();
          if (!r.ok) { showError(alertEl, errMsg(r)); return; }
          if (r.data.invalid && r.data.invalid.length && !r.data.addedCount) {
            showError(alertEl, "“" + email + "” doesn't look like an email address. Check it and try again.");
            return;
          }
          group = r.data.group;
          var msg = r.data.addedCount ? (member.firstName || email) + " was added." : email + " is already in this group.";
          ui.mode = null; draw(); toast(msg); $("#ap-first").focus();
        });
      }
      $("#ap-add").addEventListener("click", addPerson);
      on("#ap-first, #ap-last, #ap-email", "keydown", function (e) { if (e.key === "Enter") addPerson(); }, ctx.main);

      $("#m-search").addEventListener("input", function (e) {
        ui.search = e.target.value;
        $("#m-rows").innerHTML = rowsHtml();
        $("#m-all").checked = false;
      });
      $("#m-remove").addEventListener("click", function () { ui.mode = "remove"; draw(); var y = $("#rm-yes"); if (y) y.focus(); });
      function updateSelectionUi() {
        var s = selectedEmails();
        var btn = $("#m-remove");
        btn.disabled = !s.length;
        btn.textContent = s.length ? "Remove " + people(s.length) : "Remove selected";
        if (ui.mode === "remove") { ui.mode = null; draw(); }
      }
      $("#m-rows").addEventListener("change", function (e) {
        var cb = e.target;
        if (!cb.matches("input[type=checkbox]")) return;
        ui.selected[cb.getAttribute("data-email")] = cb.checked;
        cb.closest("tr").classList.toggle("selected", cb.checked);
        updateSelectionUi();
      });
      $("#m-all").addEventListener("change", function (e) {
        var checked = e.target.checked;
        visibleMembers().forEach(function (m) { ui.selected[m.email] = checked; });
        $("#m-rows").innerHTML = rowsHtml();
        updateSelectionUi();
      });
    }

    return load();
  }

  // ============================================================== IMPORT
  function screenImport(ctx) {
    if (state.scan) { return screenImportSummary(ctx); }
    ctx.main.innerHTML = noticeHtml() +
      '<div class="page-head"><div><h1>Import a spreadsheet</h1><p class="sub">Turn an Excel or CSV file into a group.</p></div></div>' +
      '<div class="card"><p>Pick an Excel file (.xlsx) or a CSV file. Group Mailer finds the email addresses and names in it, and shows you what it found before anything is saved.</p>' +
      '<div class="button-row"><button class="btn primary big" id="pick">Choose a spreadsheet…</button></div>' +
      '<p class="subtle small" style="margin-top:14px">Old .xls files can\'t be read. Open them in Excel and save as .xlsx first.</p>' +
      '<div class="alert" id="imp-alert"></div></div>';
    $("#pick").addEventListener("click", function () {
      var btn = $("#pick"), alertEl = $("#imp-alert");
      showError(alertEl, "");
      call("pick_spreadsheet").then(function (r) {
        if (!r.ok) { showError(alertEl, errMsg(r)); return; }
        if (!r.data) return; // cancelled
        var done = busy(btn, "Scanning…");
        return call("scan_spreadsheet", r.data).then(function (s) {
          done();
          if (!ctx.alive()) return;
          if (!s.ok) { showError(alertEl, errMsg(s)); return; }
          state.scan = s.data;
          go("#import-summary");
        });
      });
    });
  }

  function screenImportSummary(ctx) {
    var scan = state.scan;
    if (!scan) {
      if (isMock) return demoScan().then(function () { if (ctx.alive()) return screenImportSummary(ctx); });
      go("#import", true); return;
    }
    return call("list_groups").then(function (gr) {
      if (!ctx.alive()) return;
      var groups = gr.ok ? gr.data : [];
      var members = scan.members || [];
      var count = members.length;
      var invalid = scan.invalid || [];
      var col = scan.emailColumn;
      var lines = [];
      var found = "<strong>" + scan.foundCount + "</strong> email " + (scan.foundCount === 1 ? "address" : "addresses") + " found";
      if (scan.scope === "email-column" && col && col.header) {
        lines.push("<p>" + found + " in column <strong>" + esc(col.header) + "</strong> (" + esc(col.sheet) + ")</p>");
      } else {
        lines.push("<p>" + found + (scan.sheetsScanned ? " in " + plural(scan.sheetsScanned, "sheet", "sheets") : "") +
          ' <span class="subtle">(no header row, so every cell was checked)</span></p>');
      }
      if (scan.duplicateCount > 0) lines.push("<p>" + plural(scan.duplicateCount, "duplicate", "duplicates") + " removed</p>");
      var nc = scan.nameColumns || {};
      if (nc.firstName) lines.push("<p>First names found in column <strong>" + esc(nc.firstName) + "</strong></p>");
      else lines.push("<p>No first-name column found, so emails can't greet people by name</p>");
      if (scan.extraColumns && scan.extraColumns.length) lines.push('<p class="subtle">Other columns kept: ' + esc(scan.extraColumns.join(", ")) + "</p>");

      var warn = "";
      if (invalid.length) {
        warn = '<div class="box warning" role="note"><p class="box-title">' + invalid.length + " " + (invalid.length === 1 ? "address needs" : "addresses need") +
          " fixing and will be skipped</p><ul>" + invalid.map(function (x) {
            return "<li>Row " + esc(x.row) + " (" + esc(x.sheet) + "): " + esc(x.value) + "</li>";
          }).join("") + "</ul></div>";
      }
      var keys = scan.extraColumns || [];
      var table = '<div class="table-wrap" style="margin-top:14px"><table><thead><tr><th class="num">Row</th><th>Name</th><th>Email</th>' +
        keys.map(function (k) { return "<th>" + esc(humanize(k)) + "</th>"; }).join("") + "</tr></thead><tbody>" +
        members.map(function (m) {
          return '<tr><td class="num subtle">' + esc(m.row) + "</td><td>" + esc((m.firstName + " " + m.lastName).trim()) + "</td><td>" + esc(m.email) + "</td>" +
            keys.map(function (k) { return "<td>" + esc((m.fields || {})[k] || "") + "</td>"; }).join("") + "</tr>";
        }).join("") + "</tbody></table></div>";

      var body;
      if (!count) {
        body = '<div class="box warning"><p class="box-title">No usable email addresses were found in this file.</p><p>Check that the file has a column of email addresses, then try again.</p></div>' +
          '<div class="button-row"><button class="btn primary" id="again">Choose another file</button></div>';
      } else {
        body = '<div class="field"><label for="gname">Group name</label><input type="text" id="gname" maxlength="255" placeholder="For example: Spring Volunteers" value="' +
          esc(titleFromFile(scan.fileName)) + '"></div><div class="alert" id="sum-alert"></div>' +
          '<div class="button-row"><button class="btn primary big" id="create">Create group with ' + people(count) + "</button>" +
          (groups.length ? '<button class="btn" id="toggle-add" aria-expanded="false" aria-controls="add-panel">Add to existing group</button>' : "") +
          '<button class="btn" id="toggle-review" aria-expanded="false" aria-controls="review-panel">Review list</button>' +
          '<button class="btn quiet" id="cancel">Cancel</button></div>' +
          '<div id="add-panel" class="box info" hidden><div class="inline-form"><div class="field"><label for="add-to">Add them to</label><select id="add-to">' +
          '<option value="">Choose a group</option>' + groups.map(function (g) {
            return '<option value="' + esc(g.id) + '">' + esc(g.name) + " (" + people(g.memberCount) + ")</option>";
          }).join("") + '</select></div><button class="btn primary" id="add-go">Add ' + people(count) + '</button></div><div class="alert" id="add-alert"></div></div>' +
          '<div id="review-panel" hidden>' + table + "</div>";
      }

      ctx.main.innerHTML = noticeHtml() +
        '<div class="card"><h1 class="card-title">Spreadsheet scanned</h1><p class="card-sub">' + esc(scan.fileName) + "</p>" +
        '<div class="lines">' + lines.join("") + "</div>" + warn + body + "</div>";

      function cancel() { state.scan = null; go("#import"); }
      if (!count) { $("#again").addEventListener("click", cancel); return; }
      $("#cancel").addEventListener("click", cancel);
      var cleanMembers = members.map(function (m) {
        return { email: m.email, firstName: m.firstName || "", lastName: m.lastName || "", fields: m.fields || {} };
      });
      $("#create").addEventListener("click", function () {
        var nameEl = $("#gname"), name = nameEl.value.trim();
        if (!name) { nameEl.setAttribute("aria-invalid", "true"); showError($("#sum-alert"), "Give the group a name."); nameEl.focus(); return; }
        nameEl.removeAttribute("aria-invalid");
        var done = busy($("#create"), "Creating…");
        call("create_group", name, cleanMembers).then(function (r) {
          done();
          if (!r.ok) { showError($("#sum-alert"), errMsg(r)); return; }
          state.scan = null;
          toast(r.data.name + " created with " + people(r.data.members.length) + ".");
          go("#group/" + encodeURIComponent(r.data.id));
        });
      });
      var t = $("#toggle-add");
      if (t) t.addEventListener("click", function () {
        var p = $("#add-panel"); p.hidden = !p.hidden; t.setAttribute("aria-expanded", String(!p.hidden));
        if (!p.hidden) $("#add-to").focus();
      });
      $("#toggle-review").addEventListener("click", function () {
        var p = $("#review-panel"), b = $("#toggle-review");
        p.hidden = !p.hidden; b.setAttribute("aria-expanded", String(!p.hidden));
        b.textContent = p.hidden ? "Review list" : "Hide list";
      });
      var addGo = $("#add-go");
      if (addGo) addGo.addEventListener("click", function () {
        var gid = $("#add-to").value, alertEl = $("#add-alert");
        if (!gid) { showError(alertEl, "Pick a group."); $("#add-to").focus(); return; }
        var done = busy(addGo, "Adding…");
        call("get_group", gid).then(function (g) {
          if (!g.ok) { done(); showError(alertEl, errMsg(g)); return; }
          return call("add_members", gid, cleanMembers, g.data.version).then(function (r) {
            done();
            if (isConflict(r)) { showError(alertEl, CONFLICT_MSG + " Please try again."); return; }
            if (!r.ok) { showError(alertEl, errMsg(r)); return; }
            state.scan = null;
            var msg = "Added " + people(r.data.addedCount) + " to " + r.data.group.name + ".";
            if (r.data.alreadyPresentCount) msg += " " + plural(r.data.alreadyPresentCount, "was", "were").replace(/^(\d+) /, "$1 ") + " already in it.";
            toast(msg);
            go("#group/" + encodeURIComponent(gid));
          });
        });
      });
    });
  }

  // =========================================================== TEMPLATES
  function screenTemplates(ctx) {
    return call("list_templates").then(function (res) {
      if (!ctx.alive()) return;
      var body;
      if (!res.ok) body = errorBox(errMsg(res));
      else if (!res.data.length) body = '<div class="empty"><p>No templates yet. A template is an email you can reuse.</p><a class="btn primary" href="#template/new">New template</a></div>';
      else body = '<ul class="list">' + res.data.map(function (t) {
        return '<li><a class="list-item" href="#template/' + encodeURIComponent(t.id) + '"><span class="li-main"><span class="li-title">' + esc(t.name) +
          '</span><span class="li-sub" style="display:block">' + esc(t.subject) + "</span>" +
          ((t.variables || []).length ? '<span class="chips" style="margin-top:6px">' + t.variables.map(function (v) { return '<span class="tag">' + esc(v) + "</span>"; }).join("") + "</span>" : "") +
          '</span><span class="li-side">Changed ' + esc(fmtDateInline(t.updatedAt)) + '</span><span class="chev" aria-hidden="true">›</span></a></li>';
      }).join("") + "</ul>";
      ctx.main.innerHTML = noticeHtml() +
        '<div class="page-head"><div><h1>Templates</h1><p class="sub">Emails you can reuse. Words in double braces, like {{first_name}}, are filled in for each person.</p></div>' +
        '<div class="actions"><a class="btn primary" href="#template/new">New template</a></div></div>' + body;
    });
  }

  // Variable chips that insert {{name}} into the last-focused subject/body field.
  function chipsHtml(extraKeys) {
    var keys = BUILTINS.concat((extraKeys || []).filter(function (k) { return BUILTINS.indexOf(k) < 0; }));
    return '<div class="chips" role="group" aria-label="Insert a detail"><span class="subtle small">Insert:</span>' +
      keys.map(function (k) {
        return '<button type="button" class="chip" data-var="' + esc(k) + '" title="Inserts {{' + esc(k) + '}}"><span class="plus" aria-hidden="true">+</span> ' + esc(humanize(k)) + "</button>";
      }).join("") +
      '<button type="button" class="chip" data-var-other><span class="plus" aria-hidden="true">+</span> Something else…</button>' +
      '<span class="inline-form" data-other-form hidden style="gap:6px"><label class="visually-hidden" for="other-var">Name of the detail</label>' +
      '<input type="text" id="other-var" placeholder="For example: date" style="width:180px;min-height:36px;padding:4px 10px">' +
      '<button type="button" class="btn small" data-other-insert>Insert</button></span></div>';
  }
  function wireChips(root, subjectEl, bodyEl, onChange) {
    var target = bodyEl;
    [subjectEl, bodyEl].forEach(function (el) { el.addEventListener("focus", function () { target = el; }); });
    function insert(name) {
      var el = target, text = "{{" + name + "}}";
      var start = el.selectionStart !== null ? el.selectionStart : el.value.length;
      var end = el.selectionEnd !== null ? el.selectionEnd : el.value.length;
      el.value = el.value.slice(0, start) + text + el.value.slice(end);
      el.focus();
      el.selectionStart = el.selectionEnd = start + text.length;
      if (onChange) onChange();
    }
    on("[data-var]", "mousedown", function (e) { e.preventDefault(); }, root); // keep caret in the field
    on("[data-var]", "click", function (e) { insert(e.currentTarget.getAttribute("data-var")); }, root);
    var form = $("[data-other-form]", root);
    on("[data-var-other]", "click", function () { form.hidden = false; $("#other-var", root).focus(); }, root);
    function insertOther() {
      var v = snake($("#other-var", root).value);
      if (!v) { $("#other-var", root).focus(); return; }
      $("#other-var", root).value = ""; form.hidden = true; insert(v);
    }
    on("[data-other-insert]", "click", insertOther, root);
    $("#other-var", root).addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); insertOther(); }
      if (e.key === "Escape") { form.hidden = true; target.focus(); }
    });
  }

  function screenTemplate(ctx) {
    var isNew = !ctx.arg || ctx.arg === "new";
    var tpl = null, confirmDelete = false;

    function load() {
      if (isNew) { tpl = { name: "", subject: "", body: "" }; draw(); return Promise.resolve(); }
      return call("get_template", ctx.arg).then(function (res) {
        if (!ctx.alive()) return;
        if (!res.ok) { ctx.main.innerHTML = '<a class="back" href="#templates">‹ All templates</a><h1>Template</h1>' + errorBox(errMsg(res)); return; }
        tpl = res.data; draw();
      });
    }
    function usesHtml(subject, body) {
      var vars = variablesIn(subject, body);
      if (!vars.length) return '<p class="subtle small">This email doesn\'t use any details yet. Use the buttons above to add someone\'s first name, for example.</p>';
      var per = vars.filter(function (v) { return BUILTINS.indexOf(v) >= 0; });
      var other = vars.filter(function (v) { return BUILTINS.indexOf(v) < 0; });
      var s = '<p class="small"><span class="subtle">This email uses:</span> ' + vars.map(function (v) { return '<span class="tag">' + esc(v) + "</span>"; }).join(" ") + "</p>";
      if (other.length) s += '<p class="subtle small" style="margin-top:4px">' + esc(humanize(other.length > 1 ? other.slice(0, -1).join(", ") + " and " + other[other.length - 1] : other[0])) +
        " will come from a spreadsheet column if the group has one, or you'll type " + (other.length === 1 ? "it" : "them") + " once when you send.</p>";
      return s;
    }
    function draw() {
      ctx.main.innerHTML = noticeHtml() +
        '<a class="back" href="#templates">‹ All templates</a>' +
        '<div class="page-head"><div><h1>' + (isNew ? "New template" : esc(tpl.name)) + "</h1></div></div>" +
        '<div class="card">' +
        '<div class="field" style="margin-top:0"><label for="t-name">Template name</label><input type="text" id="t-name" maxlength="255" placeholder="For example: Volunteer orientation" value="' + esc(tpl.name) + '"></div>' +
        '<div class="field"><label for="t-subject">Subject</label><input type="text" id="t-subject" value="' + esc(tpl.subject) + '"></div>' +
        '<div class="field"><label for="t-body">Email</label>' + chipsHtml() + '<textarea id="t-body" placeholder="Hi {{first_name}},">' + esc(tpl.body) + "</textarea></div>" +
        '<div id="t-uses" style="margin-top:10px">' + usesHtml(tpl.subject, tpl.body) + "</div>" +
        '<div class="alert" id="t-alert"></div>' +
        (confirmDelete ? '<div class="box danger confirm" role="alertdialog" aria-labelledby="td-h"><p class="box-title" id="td-h">Delete the template “' + esc(tpl.name) + '”?</p>' +
          "<p>It will be gone for every computer that uses this OneDrive folder. Emails already sent aren't affected.</p>" +
          '<div class="box-actions"><button class="btn danger" id="td-yes">Yes, delete it</button><button class="btn" id="td-no">Keep it</button></div></div>' : "") +
        '<div class="button-row"><button class="btn primary" id="t-save">Save template</button><a class="btn" href="#templates">Cancel</a>' +
        (isNew ? "" : '<span style="flex:1"></span><button class="btn quiet" id="t-delete" style="color:var(--danger)">Delete template</button>') +
        "</div></div>";
      var subj = $("#t-subject"), body = $("#t-body");
      function refreshUses() { $("#t-uses").innerHTML = usesHtml(subj.value, body.value); }
      wireChips(ctx.main, subj, body, refreshUses);
      subj.addEventListener("input", refreshUses);
      body.addEventListener("input", refreshUses);
      $("#t-save").addEventListener("click", function () {
        var name = $("#t-name").value.trim();
        if (!name) { showError($("#t-alert"), "Give the template a name."); $("#t-name").focus(); return; }
        var out = { name: name, subject: subj.value, body: body.value };
        if (!isNew) { out.id = tpl.id; out.version = tpl.version; }
        var done = busy($("#t-save"), "Saving…");
        call("save_template", out).then(function (r) {
          done();
          if (isConflict(r)) { state.notice = CONFLICT_MSG; confirmDelete = false; return load(); }
          if (!r.ok) { showError($("#t-alert"), errMsg(r)); return; }
          toast("Template saved.");
          go("#templates");
        });
      });
      var del = $("#t-delete");
      if (del) del.addEventListener("click", function () {
        tpl.name = $("#t-name").value || tpl.name; tpl.subject = subj.value; tpl.body = body.value;
        confirmDelete = true; draw(); $("#td-yes").focus();
      });
      if (confirmDelete) {
        $("#td-no").addEventListener("click", function () { confirmDelete = false; draw(); });
        $("#td-yes").addEventListener("click", function () {
          var done = busy($("#td-yes"), "Deleting…");
          call("delete_template", tpl.id).then(function (r) {
            done();
            if (!r.ok) { showError($("#t-alert"), errMsg(r)); return; }
            toast("Template deleted.");
            go("#templates");
          });
        });
      }
    }
    return load();
  }

  // ================================================================ SEND
  function personKeys(group) {
    var keys = BUILTINS.slice();
    if (group) group.members.forEach(function (m) {
      Object.keys(m.fields || {}).forEach(function (k) { if (keys.indexOf(k) < 0) keys.push(k); });
    });
    return keys;
  }
  function perEmailVars(c) {
    var pk = personKeys(c.group);
    return variablesIn(c.subject, c.body).filter(function (v) { return pk.indexOf(v) < 0; });
  }

  function screenSend(ctx) {
    if (isMock && ctx.arg === "demo" && !state.compose.templateId) {
      return demoPreview().then(function () { state.preview = null; if (ctx.alive()) return screenSend(ctx); });
    }
    var c = state.compose;
    return Promise.all([call("list_groups"), call("list_templates"), c.groupId ? call("get_group", c.groupId) : Promise.resolve(null)]).then(function (r) {
      if (!ctx.alive()) return;
      var groupsRes = r[0], tplRes = r[1];
      if (r[2]) {
        if (r[2].ok) c.group = r[2].data;
        else { c.groupId = null; c.group = null; }
      }
      var groups = groupsRes.ok ? groupsRes.data : [];
      var templates = tplRes.ok ? tplRes.data : [];

      function step(n, title, body, active) {
        return '<section class="step' + (active ? "" : " inactive") + '" aria-labelledby="step' + n + '"><div class="step-head"><span class="step-num" aria-hidden="true">' + n +
          '</span><h2 id="step' + n + '">' + title + '</h2></div><div class="step-body">' + body + "</div></section>";
      }
      var s1;
      if (!groupsRes.ok) s1 = errorBox(errMsg(groupsRes));
      else if (!groups.length) s1 = '<div class="empty" style="margin-top:12px"><p>You need a group first.</p><a class="btn primary" href="#import">Import a spreadsheet</a></div>';
      else s1 = '<div class="choices" role="radiogroup" aria-labelledby="step1">' + groups.map(function (g) {
        return '<label class="choice"><input type="radio" name="grp" value="' + esc(g.id) + '"' + (g.id === c.groupId ? " checked" : "") +
          '><span class="choice-title">' + esc(g.name) + '</span><span class="choice-sub">' + people(g.memberCount) + "</span></label>";
      }).join("") + "</div>";
      var s2 = (tplRes.ok ? "" : errorBox(errMsg(tplRes))) + '<div class="choices" role="radiogroup" aria-labelledby="step2">' + templates.map(function (t) {
        return '<label class="choice"><input type="radio" name="tpl" value="' + esc(t.id) + '"' + (t.id === c.templateId ? " checked" : "") +
          '><span class="choice-title">' + esc(t.name) + '</span><span class="choice-sub">' + esc(t.subject) + "</span></label>";
      }).join("") + '<label class="choice"><input type="radio" name="tpl" value="new"' + (c.templateId === "new" ? " checked" : "") +
        '><span class="choice-title">Write a new email</span><span class="choice-sub">Start with a blank email</span></label></div>';
      var s3 = "";
      if (c.templateId) {
        var extra = personKeys(c.group).filter(function (k) { return BUILTINS.indexOf(k) < 0; });
        s3 = '<div class="field" style="margin-top:12px"><label for="c-subject">Subject</label><input type="text" id="c-subject" value="' + esc(c.subject) + '"></div>' +
          '<div class="field"><label for="c-body">Email</label>' + chipsHtml(extra) + '<textarea id="c-body" placeholder="Hi {{first_name}},">' + esc(c.body) + "</textarea>" +
          (c.templateName ? '<span class="hint">Changes here are only for this email. The template “' + esc(c.templateName) + "” stays the same.</span>" : "") + "</div>" +
          '<div id="c-vars"></div>';
      }

      ctx.main.innerHTML = noticeHtml() +
        '<div class="page-head"><div><h1>Send an email</h1><p class="sub">Nothing is sent until you check it and confirm.</p></div></div>' +
        '<div class="card">' +
        step(1, "Who should get it?", s1, true) +
        step(2, "Which email?", s2, !!c.groupId) +
        (c.templateId ? step(3, "Check the wording", s3, true) : "") +
        '<div class="alert" id="c-alert"></div>' +
        '<div class="button-row"><button class="btn primary big" id="c-preview"' + (c.templateId ? "" : " disabled") + '>Preview</button>' +
        '<button class="btn quiet" id="c-cancel">Cancel</button></div></div>';

      on("input[name=grp]", "change", function (e) {
        c.groupId = e.target.value;
        call("get_group", c.groupId).then(function (g) {
          if (!ctx.alive()) return;
          if (g.ok) { c.group = g.data; render(); } else showError($("#c-alert"), errMsg(g));
        });
      }, ctx.main);
      on("input[name=tpl]", "change", function (e) {
        var v = e.target.value;
        saveFields();
        if (v === "new") {
          if (c.templateName) { c.subject = ""; c.body = ""; }
          c.templateId = "new"; c.templateName = ""; render();
          return;
        }
        call("get_template", v).then(function (t) {
          if (!ctx.alive()) return;
          if (!t.ok) { showError($("#c-alert"), errMsg(t)); return; }
          c.templateId = t.data.id; c.templateName = t.data.name; c.subject = t.data.subject; c.body = t.data.body;
          render();
        });
      }, ctx.main);

      function saveFields() {
        var s = $("#c-subject"), b = $("#c-body");
        if (s) c.subject = s.value;
        if (b) c.body = b.value;
        $$("#c-vars input[data-ev]").forEach(function (i) { c.emailVars[i.getAttribute("data-ev")] = i.value; });
      }
      var shownVars = null;
      function drawVars() {
        var holder = $("#c-vars");
        if (!holder) return;
        saveFields();
        var vars = perEmailVars(c);
        var key = vars.join(",");
        if (key === shownVars) return;
        shownVars = key;
        if (!vars.length) { holder.innerHTML = ""; return; }
        holder.innerHTML = '<div class="box info"><p class="box-title">Fill in for this email</p><p class="small">These are the same for everyone in the group.</p>' +
          '<div class="row">' + vars.map(function (v) {
            return '<div class="field"><label for="ev-' + esc(v) + '">' + esc(humanize(v)) + '</label><input type="text" id="ev-' + esc(v) + '" data-ev="' + esc(v) +
              '" placeholder="Type the ' + esc(v.replace(/_/g, " ")) + ' for this email" value="' + esc(c.emailVars[v] || "") + '"></div>';
          }).join("") + "</div></div>";
      }
      var subjEl = $("#c-subject"), bodyEl = $("#c-body");
      if (subjEl) {
        wireChips(ctx.main, subjEl, bodyEl, drawVars);
        subjEl.addEventListener("input", drawVars);
        bodyEl.addEventListener("input", drawVars);
        drawVars();
      }
      $("#c-cancel").addEventListener("click", function () { state.compose = emptyCompose(); state.preview = null; go("#home"); });
      $("#c-preview").addEventListener("click", function () {
        saveFields();
        var alertEl = $("#c-alert");
        if (!c.groupId) { showError(alertEl, "Pick who should get it."); return; }
        if (!c.subject.trim()) { showError(alertEl, "Give the email a subject."); $("#c-subject").focus(); return; }
        if (!c.body.trim()) { showError(alertEl, "The email is empty. Write something first."); $("#c-body").focus(); return; }
        var empty = perEmailVars(c).filter(function (v) { return !String(c.emailVars[v] || "").trim(); });
        if (empty.length) {
          showError(alertEl, "Fill in " + empty.map(humanize).join(" and ") + " first.");
          var first = $("#ev-" + empty[0]); if (first) first.focus();
          return;
        }
        var done = busy($("#c-preview"), "Getting it ready…");
        runPreview().then(function (r) {
          done();
          if (!r.ok) { showError(alertEl, errMsg(r)); return; }
          go("#preview");
        });
      });
    });
  }

  function cleanEmailVars(c) {
    var used = perEmailVars(c), out = {};
    used.forEach(function (v) { if (c.emailVars[v] !== undefined) out[v] = c.emailVars[v]; });
    return out;
  }
  function runPreview() {
    var c = state.compose;
    return call("preview", c.groupId, c.subject, c.body, cleanEmailVars(c)).then(function (r) {
      if (r.ok) state.preview = r.data;
      return r;
    });
  }

  // ============================================================= PREVIEW
  function screenPreview(ctx) {
    if (!state.preview) {
      if (isMock) return demoPreview(ctx.arg).then(function () { if (ctx.alive()) return screenPreview(ctx); });
      go("#send", true); return;
    }
    var d = state.preview, c = state.compose;
    var groupName = c.group ? c.group.name : "";
    var missing = d.missing || [], unresolved = d.unresolvedEmailVars || [];
    var recipients = d.recipientCount, skip = d.skippedIfMissing || 0;
    var skipping = missing.length > 0;
    var sendCount = skipping ? recipients - skip : recipients;
    var isPractice = practice();
    var sample = d.sample || {};
    var sampleFirst = sample.name && sample.name.indexOf("@") < 0 ? firstWord(sample.name) : "";
    var personalized = (d.variables || []).indexOf("first_name") >= 0;
    var confirming = false;

    function draw(errText) {
      var facts = '<dl class="facts"><dt>To</dt><dd>' + esc(groupName) + " (" + people(recipients) + ")</dd>" +
        (c.templateName ? "<dt>Template</dt><dd>" + esc(c.templateName) + "</dd>" : "") +
        "<dt>Subject</dt><dd>" + highlightVars(esc(sample.subject || "")) + "</dd></dl>";
      var label = sampleFirst ? "Showing " + esc(sampleFirst) + "'s copy" : "Showing the copy for " + esc(sample.email || "the first person");
      var note = (personalized ? "Each person sees their own first name. " : "") +
        (isPractice ? "In practice mode each email is saved as a file in the outbox folder, and nobody receives anything."
          : "Emails go out one at a time from Outlook on this PC.");

      var warn = "";
      if (unresolved.length) {
        warn = '<div class="box warning" role="alert"><p class="box-title">A few details are missing</p><p>Nothing has been sent. Fill in what\'s missing:</p>' +
          '<div class="row">' + unresolved.map(function (v) {
            return '<div class="field"><label for="uv-' + esc(v) + '">' + esc(humanize(v)) + '</label><input type="text" id="uv-' + esc(v) + '" data-uv="' + esc(v) +
              '" placeholder="Type the ' + esc(v.replace(/_/g, " ")) + ' for this email" value="' + esc(c.emailVars[v] || "") + '"></div>';
          }).join("") + '</div><div class="box-actions"><button class="btn primary" id="uv-use">Use these values</button></div></div>';
      } else if (missing.length) {
        warn = '<div class="box warning" role="note"><p class="box-title">Some people are missing information</p><ul>' +
          missing.map(function (m) {
            var em = m.emails || [];
            return "<li><strong>" + esc(humanize(m.variable)) + "</strong> is blank for " + people(m.count) + ': <span class="small">' +
              esc(em.slice(0, 5).join(", ")) + (em.length > 5 ? " and " + (em.length - 5) + " more" : "") + "</span></li>";
          }).join("") + '</ul><p style="margin-top:8px">You can fill in their details in the group, or send without them.</p></div>';
      }

      var actions;
      if (confirming) {
        actions = '<div class="box ' + (isPractice ? "info" : "warning") + ' confirm" role="alertdialog" aria-labelledby="cf-h" aria-describedby="cf-p">' +
          (isPractice
            ? '<p class="box-title" id="cf-h">Save ' + plural(sendCount, "practice email", "practice emails") + "?</p><p id=\"cf-p\">Nothing will actually be sent. Each email is saved as a file so you can check it.</p>"
            : '<p class="box-title" id="cf-h">Send this email to ' + people(sendCount) + ' now?</p><p id="cf-p">Once it\'s sent, it can\'t be taken back.</p>') +
          '<div class="box-actions"><button class="btn primary" id="cf-yes">' + (isPractice ? "Yes, save them" : "Yes, send now") + "</button>" +
          '<button class="btn" id="cf-no">Not yet</button></div><div id="cf-status" class="small" style="margin-top:8px" aria-live="polite"></div></div>';
      } else {
        var main = "";
        if (!unresolved.length) {
          main = sendCount > 0
            ? '<button class="btn primary big" id="p-send">' + (skipping ? "Send, skipping " + people(skip) : "Send to " + people(sendCount)) + "</button>"
            : '<span class="subtle">Nobody in this group has all the details this email needs.</span>';
        }
        actions = '<div class="button-row">' + main + '<button class="btn" id="p-edit">Edit</button><button class="btn quiet" id="p-cancel">Cancel</button></div>';
      }

      ctx.main.innerHTML = noticeHtml() +
        (isPractice ? '<div class="box info" role="note" style="margin:0 0 20px"><p><strong>Practice mode:</strong> emails are saved, not sent.</p></div>' : "") +
        '<div class="card"><h1 class="card-title">Ready to send</h1>' + facts +
        '<p class="email-label">' + label + "</p>" +
        '<div class="email-box">' + renderBody(sample.body) + "</div>" +
        '<p class="subtle small" style="margin-top:14px">' + esc(note) + "</p>" +
        warn + (errText ? '<div class="alert">' + errorBox(errText) + "</div>" : "") + actions + "</div>";

      var ps = $("#p-send");
      if (ps) ps.addEventListener("click", function () { confirming = true; draw(); $("#cf-yes").focus(); });
      var pe = $("#p-edit");
      if (pe) pe.addEventListener("click", function () { go("#send"); });
      var pc = $("#p-cancel");
      if (pc) pc.addEventListener("click", function () { state.compose = emptyCompose(); state.preview = null; go("#home"); });
      var uv = $("#uv-use");
      if (uv) uv.addEventListener("click", function () {
        $$("input[data-uv]").forEach(function (i) { c.emailVars[i.getAttribute("data-uv")] = i.value; });
        var done = busy(uv, "Checking…");
        runPreview().then(function (r) {
          done();
          if (!ctx.alive()) return;
          if (!r.ok) { draw(errMsg(r)); return; }
          screenPreview(ctx);
        });
      });
      var no = $("#cf-no");
      if (no) no.addEventListener("click", function () { confirming = false; draw(); var b = $("#p-send"); if (b) b.focus(); });
      var yes = $("#cf-yes");
      if (yes) yes.addEventListener("click", function () {
        yes.disabled = true; no.disabled = true;
        yes.innerHTML = '<span class="spinner" aria-hidden="true"></span> ' + (isPractice ? "Saving…" : "Sending…");
        $("#cf-status").textContent = "Please keep this window open until it's finished.";
        call("send", c.groupId, c.subject, c.body, cleanEmailVars(c), c.templateName || null, skipping).then(function (r) {
          if (!ctx.alive()) return;
          if (!r.ok) { confirming = false; draw(errMsg(r)); return; }
          state.lastSend = Object.assign({}, r.data, { groupName: groupName, templateName: c.templateName });
          state.preview = null;
          state.compose = emptyCompose();
          state.history = null;
          go("#sent", true);
        });
      });
    }
    draw();
  }

  // ================================================================ SENT
  function screenSent(ctx) {
    if (!state.lastSend) {
      if (isMock) return demoSent().then(function () { if (ctx.alive()) return screenSent(ctx); });
      go("#home", true); return;
    }
    var r = state.lastSend;
    var isPractice = r.mode === "dryrun";
    var total = r.sentCount + r.failedCount;
    var delivered = (r.failedCount > 0 ? r.sentCount + " of " + people(total) : people(r.sentCount)) + (r.groupName ? " in " + r.groupName : "");
    var fromName = state.settings && state.settings.fromName;
    var from = isPractice ? (fromName ? fromName + " (practice, nothing was sent)" : "Practice mode, nothing was sent")
      : (fromName ? fromName + " (Outlook on this PC)" : "Outlook on this PC");
    var failed = r.failed || [];
    var failBox = "";
    if (r.failedCount > 0) {
      failBox = '<div class="box danger"><p class="box-title">' + r.failedCount + " " + (r.failedCount === 1 ? "email" : "emails") + " couldn't be sent</p><ul>" +
        failed.map(function (f) {
          return typeof f === "string" ? "<li>" + esc(f) + "</li>" : "<li>" + esc(f.email) + (f.error ? ': <span class="small">' + esc(f.error) + "</span>" : "") + "</li>";
        }).join("") + "</ul></div>";
    }
    ctx.main.innerHTML = noticeHtml() +
      '<div class="card"><h1 class="sent-title' + (isPractice ? " practice" : "") + '">' + ICONS.check + (isPractice ? "Saved (practice mode)" : "Sent") + "</h1>" +
      '<dl class="facts"><dt>' + (isPractice ? "Saved" : "Delivered") + "</dt><dd>" + esc(delivered) + "</dd>" +
      "<dt>From</dt><dd>" + esc(from) + "</dd>" +
      "<dt>Time</dt><dd>" + esc(fmtDateTime(r.sentAt)) + "</dd></dl>" + failBox +
      '<p class="subtle small" style="margin-top:18px">' +
      (isPractice ? "Each email was saved as a file in the outbox folder. Nobody received anything." : "A copy of each email is in the Sent Items folder in Outlook.") + "</p>" +
      '<div class="alert" id="s-alert"></div>' +
      '<div class="button-row"><a class="btn primary big" href="#home">Back to home</a>' +
      (isPractice && r.outboxFolder ? '<button class="btn" id="s-outbox">Open outbox folder</button>' : "") + "</div></div>";
    var ob = $("#s-outbox");
    if (ob) ob.addEventListener("click", function () {
      call("open_folder", r.outboxFolder).then(function (x) { showError($("#s-alert"), x.ok ? "" : errMsg(x)); });
    });
  }

  // ============================================================= HISTORY
  function loadHistory() {
    return call("list_history", 50).then(function (r) { if (r.ok) state.history = r.data; return r; });
  }
  function screenHistory(ctx) {
    if (ctx.arg) return screenHistoryDetail(ctx);
    return loadHistory().then(function (res) {
      if (!ctx.alive()) return;
      var body;
      if (!res.ok) body = errorBox(errMsg(res));
      else if (!res.data.length) body = '<div class="empty"><p>Nothing has been sent yet.</p><a class="btn primary" href="#send">Send an email</a></div>';
      else body = '<div class="table-wrap" style="max-height:none"><table><thead><tr><th>When</th><th>Subject</th><th>Group</th><th class="num">People</th><th></th></tr></thead><tbody>' +
        res.data.map(function (s) {
          var href = "#history/" + encodeURIComponent(s.id);
          return '<tr class="clickable" data-href="' + href + '"><td style="white-space:nowrap">' + esc(fmtWhen(s.sentAt)) + '</td><td><a href="' + href + '">' + esc(sendSubject(s)) +
            "</a></td><td>" + esc(s.groupName) + '</td><td class="num">' + s.sentCount + (s.failedCount ? ' <span class="pill fail">' + s.failedCount + " failed</span>" : "") +
            "</td><td>" + modePill(s.mode) + "</td></tr>";
        }).join("") + "</tbody></table></div>";
      ctx.main.innerHTML = noticeHtml() +
        '<div class="page-head"><div><h1>History</h1><p class="sub">Every email sent from any computer using this OneDrive folder.</p></div></div>' + body;
      on("tr.clickable", "click", function (e) { if (e.target.tagName !== "A") go(e.currentTarget.getAttribute("data-href")); }, ctx.main);
    });
  }
  function screenHistoryDetail(ctx) {
    var p = state.history ? Promise.resolve({ ok: true, data: state.history }) : loadHistory();
    return p.then(function (res) {
      if (!ctx.alive()) return;
      var back = '<a class="back" href="#history">‹ All history</a>';
      if (!res.ok) { ctx.main.innerHTML = back + "<h1>Email</h1>" + errorBox(errMsg(res)); return; }
      var s = res.data.filter(function (x) { return x.id === ctx.arg; })[0];
      if (!s) { ctx.main.innerHTML = back + "<h1>Email</h1>" + errorBox("That email isn't in the history any more."); return; }
      var vars = s.emailVars || {};
      var varKeys = Object.keys(vars);
      var failed = s.failed || [];
      ctx.main.innerHTML = back +
        '<div class="card"><h1 class="card-title">' + esc(sendSubject(s)) + "</h1>" +
        '<dl class="facts"><dt>To</dt><dd>' + esc(s.groupName) + "</dd>" +
        (s.templateName ? "<dt>Template</dt><dd>" + esc(s.templateName) + "</dd>" : "") +
        "<dt>When</dt><dd>" + esc(fmtDateTime(s.sentAt)) + "</dd>" +
        "<dt>How</dt><dd>" + (s.mode === "dryrun" ? "Practice mode (saved, not sent)" : s.mode === "outlook" ? "Sent with Outlook" : esc(s.mode)) +
        (s.sentBy ? " on " + esc(s.sentBy) : "") + "</dd>" +
        "<dt>" + (s.mode === "dryrun" ? "Saved" : "Delivered") + "</dt><dd>" + (s.failedCount ? s.sentCount + " of " + people(s.recipientCount) : people(s.sentCount)) + "</dd>" +
        (varKeys.length ? "<dt>Filled in</dt><dd>" + varKeys.map(function (k) { return esc(humanize(k)) + ": " + esc(vars[k]); }).join("<br>") + "</dd>" : "") +
        "</dl>" +
        (failed.length ? '<div class="box danger"><p class="box-title">' + failed.length + " " + (failed.length === 1 ? "email" : "emails") + " couldn't be sent</p><ul>" +
          failed.map(function (f) { return "<li>" + esc(f.email || f) + (f.error ? ': <span class="small">' + esc(f.error) + "</span>" : "") + "</li>"; }).join("") + "</ul></div>" : "") +
        "</div>";
    });
  }

  // ============================================================ SETTINGS
  function screenSettings(ctx) {
    return refreshStatus().then(function (r) {
      if (!ctx.alive()) return;
      renderBanners("settings");
      if (!r[0].ok || !r[1].ok) { ctx.main.innerHTML = "<h1>Settings</h1>" + errorBox(errMsg(r[0].ok ? r[1] : r[0])); return; }
      var st = state.status, se = state.settings;
      var folderNote;
      if (st.dataFolderExists === false) folderNote = '<div class="box danger"><p>This folder can\'t be found. It may have been moved, or OneDrive may still be setting up.</p></div>';
      else if (st.isOneDrive) folderNote = '<div class="box success"><p>This folder is in OneDrive, so every computer signed in to the same account sees the same groups.</p></div>';
      else folderNote = '<div class="box warning"><p>This folder isn\'t in OneDrive, so only this computer will see these groups.</p></div>';
      var conflicts = st.conflicts || [];
      var outlookOk = !!st.outlookAvailable;
      function modeChoice(value, title, sub, disabled) {
        return '<label class="choice' + (disabled ? " disabled" : "") + '"><input type="radio" name="mode" value="' + value + '"' + (se.senderMode === value ? " checked" : "") +
          (disabled ? " disabled" : "") + '><span class="choice-title">' + title + '</span><span class="choice-sub">' + sub + "</span></label>";
      }
      ctx.main.innerHTML = noticeHtml() +
        '<div class="page-head"><div><h1>Settings</h1></div></div>' +
        (conflicts.length ? '<div class="card"><h2>OneDrive made duplicate copies of these files</h2>' +
          '<p style="margin-top:8px">This happens when two computers change the same thing at the same time. Group Mailer is using the original. Open the folder, check the copy, and delete the one you don\'t need.</p>' +
          '<ul class="mono" style="margin:12px 0 0;padding-left:18px">' + conflicts.map(function (p) { return "<li>" + esc(p) + "</li>"; }).join("") + "</ul></div>" : "") +
        '<section class="card" aria-labelledby="set-folder"><h2 id="set-folder">Where your groups are kept</h2>' +
        '<p class="mono" style="margin-top:12px">' + esc(st.dataFolder || se.dataFolder) + "</p>" + folderNote +
        '<div class="button-row" style="margin-top:16px"><button class="btn" id="f-change">Choose a different folder…</button>' +
        '<button class="btn quiet" id="f-open"' + (st.dataFolderExists === false ? " disabled" : "") + '>Open folder</button></div><div class="alert" id="f-alert"></div></section>' +
        '<section class="card" aria-labelledby="set-mode"><h2 id="set-mode">How emails are sent</h2>' +
        '<div class="choices" role="radiogroup" aria-labelledby="set-mode" style="grid-template-columns:1fr 1fr">' +
        modeChoice("dryrun", "Practice", "Emails are saved as files on this computer. Nothing is sent. Good for trying things out.") +
        modeChoice("outlook", "Outlook on this PC", outlookOk ? "Sends from the account signed in to Outlook on this computer. Needs the classic Outlook app, not the new Outlook."
          : "Outlook isn't available on this computer. It needs the classic Outlook app, not the new Outlook.", !outlookOk && se.senderMode !== "outlook") +
        "</div></section>" +
        '<section class="card" aria-labelledby="set-you"><h2 id="set-you">Your emails</h2>' +
        '<div class="field"><label for="s-from">Your name</label><input type="text" id="s-from" value="' + esc(se.fromName || "") + '" placeholder="For example: Community Center Volunteers">' +
        '<span class="hint">Shown as who the email is from.</span></div>' +
        '<div class="field"><label for="s-sig">Signature</label><textarea id="s-sig" style="min-height:120px">' + esc(se.signature || "") + "</textarea>" +
        '<span class="hint">Added to the end of every email.</span></div></section>' +
        '<div class="alert" id="s-alert"></div>' +
        '<div class="button-row"><button class="btn primary big" id="s-save">Save settings</button></div>' +
        (st.computerName ? '<p class="subtle small" style="margin-top:20px">This computer: ' + esc(st.computerName) + "</p>" : "");

      $("#f-open").addEventListener("click", function () {
        call("open_folder", st.dataFolder || se.dataFolder).then(function (x) { showError($("#f-alert"), x.ok ? "" : errMsg(x)); });
      });
      $("#f-change").addEventListener("click", function () {
        call("pick_folder").then(function (p) {
          if (!p.ok) { showError($("#f-alert"), errMsg(p)); return; }
          if (!p.data) return;
          var done = busy($("#f-change"), "Changing…");
          call("save_settings", { dataFolder: p.data }).then(function (x) {
            done();
            if (!x.ok) { showError($("#f-alert"), errMsg(x)); return; }
            toast("Data folder changed.");
            render();
          });
        });
      });
      $("#s-save").addEventListener("click", function () {
        var modeEl = $("input[name=mode]:checked");
        var out = { fromName: $("#s-from").value.trim(), signature: $("#s-sig").value };
        if (modeEl) out.senderMode = modeEl.value;
        var done = busy($("#s-save"), "Saving…");
        call("save_settings", out).then(function (x) {
          done();
          if (isConflict(x)) { state.notice = CONFLICT_MSG; render(); return; }
          if (!x.ok) { showError($("#s-alert"), errMsg(x)); return; }
          state.settings = x.data;
          refreshStatus().then(function () { renderBanners("settings"); });
          showError($("#s-alert"), "");
          toast("Settings saved.");
        });
      });
    });
  }

  // ======================================================= mock-only demo
  // Lets #import-summary, #preview and #sent open directly with sample data.
  function demoScan() {
    return call("scan_spreadsheet", "C:\\Users\\Ana\\Documents\\Spring volunteers.xlsx").then(function (r) { if (r.ok) state.scan = r.data; });
  }
  function demoPreview(which) {
    var tplName = which === "missing" ? "Shift reminder" : which === "unfilled" ? "Board meeting notice" : "Volunteer orientation";
    return Promise.all([call("list_groups"), call("list_templates")]).then(function (r) {
      var g = r[0].data.filter(function (x) { return x.name === "Spring Volunteers"; })[0] || r[0].data[0];
      var t = r[1].data.filter(function (x) { return x.name === tplName; })[0] || r[1].data[0];
      return Promise.all([call("get_group", g.id), call("get_template", t.id)]).then(function (x) {
        var c = state.compose = emptyCompose();
        c.groupId = g.id; c.group = x[0].data;
        c.templateId = t.id; c.templateName = x[1].data.name; c.subject = x[1].data.subject; c.body = x[1].data.body;
        c.emailVars = which === "unfilled" ? {} : { date: "Saturday, December 19", location: "Community room" };
        return runPreview();
      });
    });
  }
  function demoSent() {
    return demoPreview().then(function () {
      var c = state.compose;
      return call("send", c.groupId, c.subject, c.body, cleanEmailVars(c), c.templateName, false).then(function (r) {
        if (r.ok) state.lastSend = Object.assign({}, r.data, { groupName: c.group.name, templateName: c.templateName });
        state.preview = null;
      });
    });
  }

  // ================================================================ boot
  var SCREENS = {
    home: screenHome,
    groups: screenGroups,
    group: screenGroup,
    "import": screenImport,
    "import-summary": screenImportSummary,
    templates: screenTemplates,
    template: screenTemplate,
    send: screenSend,
    preview: screenPreview,
    sent: screenSent,
    history: screenHistory,
    settings: screenSettings
  };

  function boot() {
    refreshStatus().then(function (r) {
      if (!r[0].ok) {
        renderBanners("home");
        $("#main").innerHTML = "<h1>Group Mailer</h1>" + errorBox(errMsg(r[0]));
        return;
      }
      window.addEventListener("hashchange", render);
      render();
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
