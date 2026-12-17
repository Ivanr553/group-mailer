/* Group Mailer: in-memory fake of the Python Api, for developing the UI in a
 * plain browser (python -m groupmailer --browser-preview).
 *
 * Installed only when the page is opened from a file (file:) and pywebview is
 * absent, or when the URL has ?mock=1. Inside the app, pywebview serves the
 * page over http and injects window.pywebview after load; app.js then waits
 * for the 'pywebviewready' event instead.
 *
 * Every method mirrors docs/v1-design.md: returns a Promise of
 * {ok: true, data} or {error: {type, message}}.
 */
(function () {
  "use strict";

  var forced = /[?&]mock=1\b/.test(location.search);
  if (window.pywebview && !forced) return;
  if (location.protocol !== "file:" && !forced) return;

  // ---------------------------------------------------------------- helpers
  var COMPUTER = "KITCHEN-PC";
  var DATA_FOLDER = "C:\\Users\\Ana\\OneDrive\\GroupMailer";

  function now() { return new Date().toISOString().replace(/\.\d{3}Z$/, "Z"); }
  function daysAgo(d, hour) {
    var t = new Date();
    t.setDate(t.getDate() - d);
    t.setHours(hour || 10, 15, 0, 0);
    return t.toISOString().replace(/\.\d{3}Z$/, "Z");
  }
  function clone(x) { return JSON.parse(JSON.stringify(x)); }
  function rand6() {
    var s = "", c = "abcdefghijklmnopqrstuvwxyz0123456789";
    for (var i = 0; i < 6; i++) s += c[Math.floor(Math.random() * c.length)];
    return s;
  }
  function slug(name) {
    return (name || "item").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "item";
  }
  // Sample data gets fixed ids (e.g. #group/spring-volunteers-k3x9qa) so
  // screens can be opened directly by URL; anything created later is random.
  var SEED_IDS = ["k3x9qa", "b7m2pd", "d4n8rw", "t5v1hc", "s6k0ye", "m9q3lz"], seeding = true;
  function newId(name) { return slug(name) + "-" + (seeding && SEED_IDS.length ? SEED_IDS.shift() : rand6()); }
  var EMAIL_RE = /^[^\s@()<>,;:"\[\]]+@[^\s@()<>,;:"\[\]]+\.[a-z]{2,}$/i;
  function validEmail(e) { return EMAIL_RE.test(e || ""); }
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
  function ok(data) { return { ok: true, data: clone(data) }; }
  function err(type, message) { return { error: { type: type, message: message } }; }
  function later(result, ms) {
    return new Promise(function (resolve) { setTimeout(function () { resolve(result); }, ms || 120); });
  }

  // ------------------------------------------------------------ sample data
  var SPRING = [["Ana","Diaz","9 AM","Setup"],["Ben","Carter","1 PM","Greeters"],["Chloe","Nguyen","9 AM","Kitchen"],["David","Okafor","1 PM","Cleanup"],["Elena","Rossi","9 AM","Setup"],["Farah","Khan","1 PM","Greeters"],["George","Miller","9 AM","Kitchen"],["Hannah","Lee","1 PM","Cleanup"],["Isaac","Cohen","9 AM","Setup"],["Julia","Santos","1 PM","Greeters"],["Kevin","Brooks","9 AM","Kitchen"],["Laura","Kim","1 PM","Cleanup"],["Marcus","Johnson","9 AM","Setup"],["Nadia","Haddad","1 PM","Greeters"],["Oliver","Grant","9 AM","Kitchen"],["Priya","Patel","1 PM","Cleanup"],["Quinn","Murphy","9 AM","Setup"],["Rosa","Martinez","1 PM","Greeters"],["Samuel","Park","9 AM","Kitchen"],["Tara","Walsh","1 PM","Cleanup"],["Umar","Siddiqui","9 AM","Setup"],["Vanessa","Cruz","1 PM","Greeters"],["William","Chen","9 AM","Kitchen"],["Ximena","Flores","1 PM","Cleanup"],["Yusuf","Demir","9 AM","Setup"],["Zoe","Adams","1 PM","Greeters"],["Aaron","Fischer","9 AM","Kitchen"],["Bianca","Moreno","1 PM","Cleanup"],["Caleb","Wright","9 AM","Setup"],["Daniela","Ortiz","1 PM","Greeters"],["Ethan","Hughes","9 AM","Kitchen"],["Fiona","Byrne","1 PM","Cleanup"],["Gabriel","Silva","9 AM","Setup"],["Holly","Turner","1 PM","Greeters"],["Ivan","Petrov","9 AM","Kitchen"],["Jasmine","Ali","1 PM","Cleanup"],["Kofi","Mensah","9 AM","Setup"],["Lena","Vogel","1 PM","Greeters"],["Mateo","Ramirez","9 AM","Kitchen"],["Nora","Sullivan","1 PM","Cleanup"],["Owen","Reid","9 AM","Setup"],["Paula","Costa","1 PM","Greeters"],["Rafael","Gomez","9 AM","Kitchen"],["Sara","Lindqvist","1 PM","Cleanup"],["Thomas","Baker","9 AM","Setup"],["Uma","Iyer","1 PM","Greeters"],["Victor","Huang","9 AM","Kitchen"]];
  var SCAN_ROWS = [2,3,4,5,6,7,8,9,10,11,12,13,15,16,17,18,19,21,22,23,24,25,26,27,28,29,30,32,33,34,35,36,37,39,40,41,42,43,44,45,46,48,49,50,51,52,53];

  function springEmail(p, i) {
    return i === 0 ? "ana@example.org" : (p[0] + "." + p[1]).toLowerCase() + "@example.org";
  }
  function springMembers(blankShifts) {
    return SPRING.map(function (p, i) {
      var fields = { shift: p[2], team: p[3] };
      if (blankShifts && ["Owen", "Paula", "Victor"].indexOf(p[0]) >= 0) delete fields.shift;
      return { email: springEmail(p, i), firstName: p[0], lastName: p[1], fields: fields };
    });
  }

  var FIRST = ["Alice","Brian","Carmen","Derek","Eva","Frank","Grace","Hector","Irene","Jorge","Karen","Luis","Monica","Nathan","Olga","Pedro","Rachel","Steve","Teresa","Victor","Wendy","Yara"];
  var LAST = ["Anderson","Bennett","Castillo","Dawson","Ellis","Foster","Garcia","Hayes","Ibarra","Jensen","Keller","Lambert","Mendez","Novak","Owens","Price","Reyes","Stone","Tran","Vargas","Watts","Young"];
  function makePeople(n, offset, withAmount) {
    var out = [], used = {};
    for (var i = 0; out.length < n; i++) {
      var f = FIRST[(i + offset) % FIRST.length];
      var l = LAST[(i * 7 + offset * 3) % LAST.length];
      var email = (f + "." + l).toLowerCase() + (i >= FIRST.length ? i : "") + "@example.org";
      if (used[email]) continue;
      used[email] = 1;
      var m = { email: email, firstName: f, lastName: l, fields: {} };
      if (withAmount) m.fields.level = ["Friend", "Supporter", "Patron"][i % 3];
      out.push(m);
    }
    return out;
  }

  var db = {
    settings: {
      dataFolder: DATA_FOLDER,
      senderMode: "dryrun",
      signature: "Thank you,\nThe Volunteer Team",
      fromName: "Community Center Volunteers"
    },
    groups: {},
    templates: {},
    sends: []
  };

  function addGroup(name, members, d, by) {
    var id = newId(name);
    db.groups[id] = {
      id: id, name: name, createdAt: daysAgo(d + 30), updatedAt: daysAgo(d),
      updatedBy: by || COMPUTER, version: 3, members: members
    };
    return db.groups[id];
  }
  var spring = addGroup("Spring Volunteers", springMembers(true), 2);
  var board = addGroup("Board Members", makePeople(9, 3, false), 9, "OFFICE-LAPTOP");
  addGroup("Donors 2026", makePeople(132, 5, true), 21);

  function addTemplate(name, subject, body, d) {
    var id = newId(name);
    db.templates[id] = {
      id: id, name: name, subject: subject, body: body,
      createdAt: daysAgo(d + 10), updatedAt: daysAgo(d), updatedBy: COMPUTER, version: 2
    };
    return db.templates[id];
  }
  var orientation = addTemplate(
    "Volunteer orientation",
    "Volunteer orientation on {{date}}",
    "Hi {{first_name}},\n\nThank you for signing up to volunteer this spring! Please join us for a short orientation before your first shift.\n\nWhen: {{date}}, 10:00 AM to 12:00 PM\nWhere: {{location}}\n\nWe'll walk through the schedule, introduce the team leads, and answer any questions. Coffee and snacks will be provided.\n\nSee you there!",
    4
  );
  addTemplate(
    "Shift reminder",
    "Your shift on {{date}}",
    "Hi {{first_name}},\n\nJust a reminder that your shift starts at {{shift}} on {{date}}. You're on the {{team}} team.\n\nThanks for helping out!",
    12
  );
  addTemplate(
    "Board meeting notice",
    "Board meeting: {{date}}",
    "Dear {{first_name}},\n\nThe next board meeting is on {{date}} at {{location}}. The agenda is attached to the calendar invite.\n\nBest regards",
    30
  );

  function addSend(group, tpl, subject, d, count, failed) {
    var sentAt = daysAgo(d, 14);
    var id = sentAt.slice(0, 10).replace(/-/g, "") + "-" + sentAt.slice(11, 19).replace(/:/g, "") + "-" + rand6();
    db.sends.unshift({
      id: id, groupId: group.id, groupName: group.name, templateName: tpl ? tpl.name : null,
      subject: subject, emailVars: {}, mode: d > 10 ? "outlook" : "dryrun", sentAt: sentAt,
      sentBy: COMPUTER, recipientCount: count, sentCount: count - (failed || []).length,
      failedCount: (failed || []).length, failed: failed || []
    });
  }
  addSend(board, null, "Agenda for the November meeting", 26, 9);
  addSend(spring, null, "Thank you for a great fall season", 15, 40,
    [{ email: "old.address@example.org", error: "The mailbox doesn't exist." }]);
  addSend(spring, orientation, "Volunteer orientation on Saturday, December 5", 6, 47);

  seeding = false;

  // --------------------------------------------------------------- service
  function summary(g) {
    return { id: g.id, name: g.name, memberCount: g.members.length, updatedAt: g.updatedAt, updatedBy: g.updatedBy };
  }
  function tplOut(t) { var o = clone(t); o.variables = variablesIn(t.subject, t.body); return o; }
  function touch(obj) { obj.version += 1; obj.updatedAt = now(); obj.updatedBy = COMPUTER; }

  var mockConflictNext = false; // set window.__mock.conflictNext() to test
  function checkVersion(obj, version) {
    if (mockConflictNext) {
      mockConflictNext = false;
      touch(obj);
      return err("ConflictError", "This was changed on another computer.");
    }
    if (Number(version) !== obj.version) return err("ConflictError", "This was changed on another computer.");
    return null;
  }
  function getGroupOr(id) { return db.groups[id] || null; }
  function cleanMember(m) {
    var fields = {};
    Object.keys(m.fields || {}).forEach(function (k) {
      var v = m.fields[k];
      if (v !== null && v !== undefined && String(v).trim() !== "") fields[k] = String(v);
    });
    return {
      email: String(m.email || "").trim().toLowerCase(),
      firstName: String(m.firstName || "").trim(),
      lastName: String(m.lastName || "").trim(),
      fields: fields
    };
  }

  function render(text, member, emailVars) {
    return (text || "").replace(VAR_RE, function (all, name) {
      var v = resolve(name.toLowerCase(), member, emailVars);
      return v === null ? all : v;
    });
  }
  function resolve(name, m, emailVars) {
    var builtins = { first_name: m.firstName, last_name: m.lastName, email: m.email };
    if (name in builtins) return builtins[name] ? builtins[name] : null;
    if (m.fields && m.fields[name]) return m.fields[name];
    if (emailVars && emailVars[name] && String(emailVars[name]).trim()) return String(emailVars[name]);
    return null;
  }
  function analyse(g, subject, body, emailVars) {
    var vars = variablesIn(subject, body);
    var personKeys = { first_name: 1, last_name: 1, email: 1 };
    g.members.forEach(function (m) { Object.keys(m.fields || {}).forEach(function (k) { personKeys[k] = 1; }); });
    var missing = [], unresolved = [], skipped = {};
    vars.forEach(function (v) {
      if (personKeys[v]) {
        var emails = g.members.filter(function (m) { return resolve(v, m, emailVars) === null; })
          .map(function (m) { return m.email; });
        if (emails.length) {
          missing.push({ variable: v, count: emails.length, emails: emails });
          emails.forEach(function (e) { skipped[e] = 1; });
        }
      } else if (!(emailVars && emailVars[v] && String(emailVars[v]).trim())) {
        unresolved.push(v);
      }
    });
    return { vars: vars, missing: missing, unresolved: unresolved, skipped: skipped };
  }

  var api = {
    get_status: function () {
      return ok({
        dataFolder: db.settings.dataFolder, dataFolderExists: true,
        isOneDrive: /onedrive/i.test(db.settings.dataFolder), senderMode: db.settings.senderMode,
        outlookAvailable: true, conflicts: [], computerName: COMPUTER
      });
    },
    get_settings: function () { return ok(db.settings); },
    save_settings: function (s) {
      s = s || {};
      if (s.senderMode && ["dryrun", "outlook", "graph"].indexOf(s.senderMode) < 0)
        return err("ValidationError", "That sending mode isn't available.");
      ["dataFolder", "senderMode", "signature", "fromName"].forEach(function (k) {
        if (k in s) db.settings[k] = s[k];
      });
      return ok(db.settings);
    },
    list_groups: function () {
      return ok(Object.keys(db.groups).map(function (k) { return summary(db.groups[k]); })
        .sort(function (a, b) { return a.name.localeCompare(b.name); }));
    },
    get_group: function (id) {
      var g = getGroupOr(id);
      return g ? ok(g) : err("NotFoundError", "That group doesn't exist any more. It may have been deleted on another computer.");
    },
    create_group: function (name, members) {
      name = String(name || "").trim();
      if (!name) return err("ValidationError", "Give the group a name.");
      var clash = Object.keys(db.groups).some(function (k) { return db.groups[k].name.toLowerCase() === name.toLowerCase(); });
      if (clash) return err("ValidationError", "There's already a group called " + name + ". Pick another name.");
      var seen = {}, list = [];
      (members || []).forEach(function (m) {
        var c = cleanMember(m);
        if (validEmail(c.email) && !seen[c.email]) { seen[c.email] = 1; list.push(c); }
      });
      var g = addGroup(name, list, 0);
      g.createdAt = g.updatedAt = now(); g.version = 1;
      return ok(g);
    },
    rename_group: function (id, name, version) {
      var g = getGroupOr(id);
      if (!g) return api.get_group(id);
      var c = checkVersion(g, version); if (c) return c;
      name = String(name || "").trim();
      if (!name) return err("ValidationError", "Give the group a name.");
      g.name = name; touch(g);
      return ok(g);
    },
    add_members: function (id, members, version) {
      var g = getGroupOr(id);
      if (!g) return api.get_group(id);
      var c = checkVersion(g, version); if (c) return c;
      var have = {}, added = 0, already = 0, invalid = [];
      g.members.forEach(function (m) { have[m.email] = 1; });
      (members || []).forEach(function (m) {
        var cm = cleanMember(m);
        if (!validEmail(cm.email)) { invalid.push({ value: m.email || "" }); return; }
        if (have[cm.email]) { already++; return; }
        have[cm.email] = 1; g.members.push(cm); added++;
      });
      if (!added && invalid.length && !already)
        return err("ValidationError", "That doesn't look like an email address. Check it and try again.");
      touch(g);
      return ok({ group: g, addedCount: added, alreadyPresentCount: already, invalid: invalid });
    },
    remove_members: function (id, emails, version) {
      var g = getGroupOr(id);
      if (!g) return api.get_group(id);
      var c = checkVersion(g, version); if (c) return c;
      var drop = {}; (emails || []).forEach(function (e) { drop[String(e).toLowerCase()] = 1; });
      var before = g.members.length;
      g.members = g.members.filter(function (m) { return !drop[m.email]; });
      touch(g);
      return ok({ group: g, removedCount: before - g.members.length });
    },
    delete_group: function (id) {
      if (!db.groups[id]) return api.get_group(id);
      delete db.groups[id];
      return ok({ deleted: id });
    },
    list_templates: function () {
      return ok(Object.keys(db.templates).map(function (k) {
        var t = db.templates[k];
        return { id: t.id, name: t.name, subject: t.subject, variables: variablesIn(t.subject, t.body), updatedAt: t.updatedAt };
      }).sort(function (a, b) { return a.name.localeCompare(b.name); }));
    },
    get_template: function (id) {
      var t = db.templates[id];
      return t ? ok(tplOut(t)) : err("NotFoundError", "That template doesn't exist any more. It may have been deleted on another computer.");
    },
    save_template: function (t) {
      t = t || {};
      var name = String(t.name || "").trim();
      if (!name) return err("ValidationError", "Give the template a name.");
      if (t.id) {
        var cur = db.templates[t.id];
        if (!cur) return api.get_template(t.id);
        var c = checkVersion(cur, t.version); if (c) return c;
        cur.name = name; cur.subject = t.subject || ""; cur.body = t.body || ""; touch(cur);
        return ok(tplOut(cur));
      }
      var created = addTemplate(name, t.subject || "", t.body || "", 0);
      created.createdAt = created.updatedAt = now(); created.version = 1;
      return ok(tplOut(created));
    },
    delete_template: function (id) {
      if (!db.templates[id]) return api.get_template(id);
      delete db.templates[id];
      return ok({ deleted: id });
    },
    scan_spreadsheet: function (path) {
      var fileName = String(path || "").split(/[\\/]/).pop();
      if (/\.xls$/i.test(fileName))
        return err("ValidationError", "Old .xls files can't be read. Open it in Excel and save it as .xlsx, then try again.");
      var members = springMembers(false).map(function (m, i) {
        m.sheet = "Sheet1"; m.row = SCAN_ROWS[i]; return m;
      });
      return ok({
        fileName: fileName || "Spring volunteers.xlsx", sheetsScanned: 2,
        emailColumn: { sheet: "Sheet1", header: "Contact Email" },
        nameColumns: { firstName: "First Name", lastName: "Last Name" },
        extraColumns: ["shift", "team"], scope: "email-column",
        foundCount: 52, duplicateCount: 3, members: members,
        invalid: [
          { value: "maria.lopez@@example.org", sheet: "Sheet1", row: 14 },
          { value: "jamal.wright(at)example", sheet: "Sheet1", row: 31 }
        ]
      });
    },
    preview: function (groupId, subject, body, emailVars) {
      var g = getGroupOr(groupId);
      if (!g) return api.get_group(groupId);
      if (!g.members.length) return err("ValidationError", "This group has nobody in it yet. Add some people first.");
      var a = analyse(g, subject, body, emailVars || {});
      var first = g.members.filter(function (m) { return !a.skipped[m.email]; })[0] || g.members[0];
      return ok({
        recipientCount: g.members.length,
        sample: {
          name: (first.firstName + " " + first.lastName).trim() || first.email,
          email: first.email,
          subject: render(subject, first, emailVars),
          body: render(body, first, emailVars) + (db.settings.signature ? "\n\n" + db.settings.signature : "")
        },
        missing: a.missing, unresolvedEmailVars: a.unresolved, variables: a.vars,
        skippedIfMissing: Object.keys(a.skipped).length
      });
    },
    send: function (groupId, subject, body, emailVars, templateName, skipMissing) {
      var g = getGroupOr(groupId);
      if (!g) return api.get_group(groupId);
      var a = analyse(g, subject, body, emailVars || {});
      if (a.unresolved.length)
        return err("ValidationError", "Nothing was sent. Fill in " + a.unresolved.join(", ") + " first.");
      if (a.missing.length && !skipMissing)
        return err("ValidationError", "Nothing was sent. Some people are missing information.");
      var to = g.members.filter(function (m) { return !a.skipped[m.email]; });
      var sentAt = now();
      var id = sentAt.slice(0, 10).replace(/-/g, "") + "-" + sentAt.slice(11, 19).replace(/:/g, "") + "-" + rand6();
      var mode = db.settings.senderMode;
      var rec = {
        id: id, groupId: g.id, groupName: g.name, templateName: templateName || null,
        subject: subject, emailVars: emailVars || {}, mode: mode, sentAt: sentAt, sentBy: COMPUTER,
        recipientCount: to.length, sentCount: to.length, failedCount: 0, failed: []
      };
      db.sends.unshift(rec);
      var out = { sendId: id, mode: mode, sentCount: to.length, failedCount: 0, failed: [], sentAt: sentAt };
      if (mode === "dryrun") out.outboxFolder = db.settings.dataFolder + "\\outbox\\" + id;
      return ok(out);
    },
    list_history: function (limit) {
      return ok(db.sends.slice(0, limit || 50));
    },
    pick_spreadsheet: function () { return ok("C:\\Users\\Ana\\Documents\\Spring volunteers.xlsx"); },
    pick_folder: function () { return ok("C:\\Users\\Ana\\OneDrive\\GroupMailer"); },
    open_folder: function () { return ok(null); }
  };

  var wrapped = {};
  Object.keys(api).forEach(function (name) {
    wrapped[name] = function () {
      var args = arguments;
      var slow = name === "send" || name === "scan_spreadsheet" ? 700 : 120;
      try { return later(api[name].apply(null, args), slow); }
      catch (e) { console.error(e); return later(err("UnexpectedError", "Something went wrong."), 50); }
    };
  });

  window.pywebview = { api: wrapped, __mock: true };
  window.__mock = {
    db: db,
    conflictNext: function () { mockConflictNext = true; },
    setMode: function (m) { db.settings.senderMode = m; }
  };
})();
