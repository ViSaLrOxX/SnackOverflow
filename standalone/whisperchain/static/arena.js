(function () {
  var WC = window.__wc;
  var root = document.getElementById("panel-arena");
  var S = { room: null, timer: null, started: 0, player: "" };
  try { S.player = localStorage.getItem("wc-player") || ""; } catch (e) { S.player = ""; }

  function api(method, path, body) {
    var opt = { method: method, headers: { "Content-Type": "application/json" } };
    if (body !== undefined) opt.body = JSON.stringify(body);
    return fetch(path, opt).then(function (r) {
      return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || "request failed"); return d; });
    });
  }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); return n; }
  function field(label, input) { var l = el("label", "fld"); l.appendChild(el("span", "", label)); l.appendChild(input); return l; }
  function text(id, ph, v) { var i = el("input"); i.type = "text"; i.id = id; i.placeholder = ph || ""; i.value = v || ""; return i; }
  function area(id, rows) { var t = el("textarea"); t.id = id; t.rows = rows; return t; }
  function btn(id, label, fn, cls) { var b = el("button", cls || "", label); b.type = "button"; b.id = id; b.addEventListener("click", fn); return b; }
  function select(id, opts) { var s = el("select"); s.id = id; opts.forEach(function (o) { var x = el("option", "", o); x.value = o; s.appendChild(x); }); return s; }
  function check(id, label) { var l = el("label", "check"); var c = el("input"); c.type = "checkbox"; c.id = id; l.appendChild(c); l.appendChild(document.createTextNode(" " + label)); return l; }
  function sec(id, title, hint) { var s = el("section"); s.id = id; s.appendChild(el("h2", "", title)); if (hint) s.appendChild(el("p", "hint", hint)); return s; }
  function out(id) { var o = el("div", "out"); o.id = id; o.setAttribute("aria-live", "polite"); return o; }
  function fail(o, e) { clear(o).appendChild(el("p", "msg error", e.message || String(e))); }
  function warn(o, e) { var old = o.querySelector(".msg.error"); if (old) old.remove(); o.appendChild(el("p", "msg error", e.message || String(e))); }
  function list(items) { var u = el("ul"); items.forEach(function (i) { u.appendChild(el("li", "", i)); }); return u; }
  function me() {
    var n = document.getElementById("a-name").value.trim();
    if (!n) throw new Error("Enter your name in the Player box first.");
    S.player = n;
    try { localStorage.setItem("wc-player", n); } catch (e) { return n; }
    return n;
  }
  function cloudBody(body) {
    if (document.getElementById("a-cloud").checked) {
      body.cloud_consent = true;
      body.cloud_providers = ["gemini", "groq", "cloudflare"].filter(function (k) { return document.getElementById("a-cp-" + k).checked; });
      body.consent_names = v("a-cloud-names").split(",").map(function (x) { return x.trim(); }).filter(Boolean);
    }
    return body;
  }
  function guard(o, fn) { try { return fn(); } catch (e) { fail(o, e); } }
  function v(id) { return document.getElementById(id).value; }

  function renderProfile(p) {
    var o = clear(document.getElementById("a-profile"));
    o.appendChild(el("p", "", p.name + ": " + p.xp + " XP, streak " + p.streak + " (best " + p.best_streak + ")"));
    o.appendChild(el("p", "muted", p.badges.length ? "Badges: " + p.badges.map(function (b) { return b.label; }).join(", ") : "No badges yet."));
    if (p.recent.length) o.appendChild(list(p.recent.slice(0, 5).map(function (e) { return "+" + e.xp + " " + e.activity.replace(/_/g, " "); })));
  }
  function loadProfile() {
    var o = document.getElementById("a-profile");
    guard(o, function () {
      var n = me();
      var box = document.getElementById("a-optin"), body = { name: n };
      if (box.checked !== (box.dataset.saved === "1")) body.opt_in = box.checked;
      api("POST", "/api/arena/profile", body).then(function (p) { box.checked = !!p.opt_in; box.dataset.saved = p.opt_in ? "1" : ""; renderProfile(p); }).catch(function (e) { fail(o, e); });
    });
  }
  function loadBoard() {
    var o = clear(document.getElementById("a-board"));
    api("GET", "/api/arena/leaderboard").then(function (d) {
      o.appendChild(el("h3", "", "Individual"));
      o.appendChild(d.individual.length ? list(d.individual.map(function (r) { return "#" + r.rank + " " + r.name + ", " + r.xp + " XP, streak " + r.streak; })) : el("p", "muted", "Nobody has opted in yet."));
      o.appendChild(el("h3", "", "Groups, XP per member"));
      o.appendChild(d.groups.length ? list(d.groups.map(function (g) { return g.room + ": " + g.xp_per_member + " (" + g.members + " members)"; })) : el("p", "muted", "No group activity yet."));
      o.appendChild(el("p", "hint", d.note));
    }).catch(function (e) { fail(o, e); });
  }

  var HOST_KEYS = {};
  // kept in this browser so that "delete this chain" can send it
  function keepHostKey(code, key) {
    HOST_KEYS[code] = key;
    try {
      var kept = [].concat(JSON.parse(localStorage.getItem("wc-host-keys")) || []);
      localStorage.setItem("wc-host-keys", JSON.stringify([key].concat(kept).slice(0, 50)));
    } catch (e) { return; }
  }

  function roomView(r) {
    S.room = r.code;
    var o = clear(document.getElementById("a-room-out"));
    o.appendChild(el("p", "", "Room code " + r.code + " (" + r.visibility + "), host " + r.host + (r.done ? ", finished" : "")));
    o.appendChild(list(r.seats.map(function (s) { return s.label + ": " + (s.ai || s.name || "empty") + (s.filled ? " (recorded)" : ""); })));
    if (HOST_KEYS[r.code]) o.appendChild(el("p", "hint", "Host key: " + HOST_KEYS[r.code] + ". Keep it. It is needed to delete this room and its chain."));
    document.getElementById("a-code").value = r.code;
  }
  function createRoom() {
    var o = document.getElementById("a-room-out");
    guard(o, function () {
      api("POST", "/api/rooms", { host: me(), title: v("a-r-title"), key_points: v("a-r-kp"), students: +v("a-r-n"), visibility: v("a-r-vis") }).then(function (r) {
        keepHostKey(r.code, r.host_key);
        roomView(r);
        return api("GET", "/api/rooms/" + r.code + "/turn?name=" + encodeURIComponent(S.player)).then(showTurn);
      }).catch(function (e) { fail(o, e); });
    });
  }
  function joinRoom() {
    var o = document.getElementById("a-room-out");
    guard(o, function () {
      var code = v("a-code").trim().toUpperCase();
      api("POST", "/api/rooms/" + code + "/join", { name: me() }).then(function (j) {
        roomView(j.room);
        return api("GET", "/api/rooms/" + code + "/turn?name=" + encodeURIComponent(S.player)).then(showTurn);
      }).catch(function (e) { fail(o, e); });
    });
  }
  function showTurn(t) {
    var o = clear(document.getElementById("a-turn"));
    o.appendChild(el("p", "", "You are " + t.label + "."));
    if (t.filled) { o.appendChild(el("p", "muted", "You have recorded your turn.")); return; }
    if (!t.can_record) { o.appendChild(el("p", "muted", "Wait for the previous voice to finish.")); return; }
    if (t.previous !== null && t.previous !== undefined) {
      o.appendChild(el("p", "muted", "You hear only the previous voice."));
      if (t.has_audio) { var a = el("audio"); a.controls = true; a.src = "/api/rooms/" + S.room + "/seats/" + t.previous_step + "/audio?name=" + encodeURIComponent(S.player); o.appendChild(a); }
      o.appendChild(el("blockquote", "", t.previous));
    }
    o.appendChild(field("Your explanation, in your own words", area("a-turn-text", 3)));
    o.appendChild(btn("a-turn-send", "Submit my turn", function () {
      api("POST", "/api/rooms/" + S.room + "/seats/" + t.seat, { name: S.player, transcript: v("a-turn-text") }).then(function (r) {
        roomView(r);
        clear(o).appendChild(el("p", "muted", r.done ? "Recorded. The chain is complete." : "Recorded. Waiting for the next voice."));
        if (r.done) revealRoom();
      }).catch(function (e) { warn(o, e); });
    }));
  }
  function fillAi() {
    var o = document.getElementById("a-room-out");
    guard(o, function () {
      api("POST", "/api/rooms/" + S.room + "/doppelganger", { name: me(), fill_all: true }).then(function (r) {
        roomView(r.room);
        if (r.room.done) revealRoom();
      }).catch(function (e) { fail(o, e); });
    });
  }
  function revealRoom() {
    var o = document.getElementById("a-reveal");
    api("GET", "/api/rooms/" + S.room + "/reveal").then(function (rv) {
      clear(o);
      o.appendChild(el("p", "", "The chain is finished. Open the result in Reveal."));
      if (rv.ai_participants.length) {
        o.appendChild(el("h3", "", "AI participants revealed"));
        o.appendChild(list(rv.ai_participants.map(function (a) { return a.label + " was an AI participant (" + a.pattern.replace(/_/g, " ") + "). " + a.planted; })));
      }
      o.appendChild(btn("a-open", "Open in Reveal", function () {
        api("GET", "/api/sessions/" + rv.session).then(function (d) { WC.enter(d, "reveal"); }).catch(function (e) { warn(o, e); });
      }));
    }).catch(function (e) { fail(o, e); });
  }

  function startInterview() {
    var o = document.getElementById("a-int-out");
    guard(o, function () {
      api("POST", "/api/interviews", cloudBody({ name: me(), kind: v("a-i-kind"), difficulty: v("a-i-diff"), pressure: document.getElementById("a-i-press").checked, count: 3 }))
        .then(showInterview).catch(function (e) { fail(o, e); });
    });
  }
  function showInterview(i) {
    clearInterval(S.timer);
    S.started = 0;
    var o = clear(document.getElementById("a-int-out"));
    o.appendChild(el("p", "hint", i.note));
    if (i.done) {
      o.appendChild(el("h3", "", "Summary"));
      var s = i.summary.average_scores;
      o.appendChild(el("p", "", "Clarity " + s.clarity + ", relevance " + s.relevance + ", reasoning " + s.reasoning + ", accuracy " + s.accuracy + " (out of 5)."));
      if (i.summary.exercises.length) { o.appendChild(el("h3", "", "Practice next")); o.appendChild(list(i.summary.exercises)); }
      return;
    }
    o.appendChild(el("p", "", "Question " + (i.answered + 1) + " of " + i.total + ": " + i.question));
    if (i.follow_up_to_previous) o.appendChild(el("p", "muted", "Follow-up on your last answer: " + i.follow_up_to_previous));
    if (i.pressure) {
      var t = el("p", "timer", ""); t.id = "a-timer"; o.appendChild(t);
      var left = i.time_limit_seconds; S.started = Date.now();
      t.textContent = "Time left: " + left + "s";
      S.timer = setInterval(function () { var l = Math.max(0, left - Math.round((Date.now() - S.started) / 1000)); t.textContent = "Time left: " + l + "s"; }, 1000);
      if (i.interruption) o.appendChild(el("p", "muted", "Interruption: " + i.interruption));
      o.appendChild(btn("a-i-exit", "Leave pressure mode", function () { api("POST", "/api/interviews/" + i.id + "/exit-pressure").then(showInterview).catch(function (e) { warn(o, e); }); }, "secondary"));
    }
    o.appendChild(field("Your answer", area("a-i-text", 4)));
    o.appendChild(btn("a-i-send", "Submit answer", function () {
      var secs = S.started ? (Date.now() - S.started) / 1000 : 0;
      api("POST", "/api/interviews/" + i.id + "/answer", { text: v("a-i-text"), seconds: secs }).then(function (r) {
        showInterview(r.interview);
        var f = r.feedback, fb = el("div", "card");
        fb.id = "a-i-feedback";
        var sc = f.scores;
        fb.appendChild(el("p", "", "Clarity " + sc.clarity + ", relevance " + sc.relevance + ", reasoning " + sc.reasoning + ", accuracy " + sc.accuracy + " (out of 5)."));
        if (f.notes.length) fb.appendChild(list(f.notes));
        if (f.over_time) fb.appendChild(el("p", "muted", f.over_time));
        fb.appendChild(el("p", "muted", "Scored by: " + f.engine + (f.cloud_note ? ". " + f.cloud_note : "") + (f.follow_up ? " Follow-up: " + f.follow_up : "")));
        document.getElementById("a-int-out").appendChild(fb);
      }).catch(function (e) { warn(o, e); });
    }));
  }

  function duelStart() {
    var o = document.getElementById("a-duel-out");
    api("POST", "/api/duels", cloudBody({ title: v("a-d-title"), key_points: v("a-d-kp") })).then(function (d) {
      document.getElementById("a-d-id").value = d.id;
      clear(o).appendChild(el("p", "", "Duel code " + d.id + ". Two players each explain the same concept on their own turn."));
    }).catch(function (e) { fail(o, e); });
  }
  function duelSubmit() {
    var o = document.getElementById("a-duel-out");
    guard(o, function () {
      var id = v("a-d-id").trim();
      api("POST", "/api/duels/" + id + "/submit", { player: me(), text: v("a-d-text") }).then(function () {
        return api("GET", "/api/duels/" + id + "?player=" + encodeURIComponent(S.player));
      }).then(function (d) {
        clear(o);
        if (!d.done) { o.appendChild(el("p", "muted", "Submitted. Waiting for the second player, then check feedback.")); return; }
        o.appendChild(el("p", "", d.feedback.summary));
        if (d.feedback.coach && d.feedback.coach.text) { var cc = el("p", "", d.feedback.coach.text); cc.id = "a-d-coach"; o.appendChild(cc); }
        if (d.feedback.strengths.length) { o.appendChild(el("h3", "", "Strong")); o.appendChild(list(d.feedback.strengths)); }
        if (d.feedback.to_work_on.length) { o.appendChild(el("h3", "", "To work on")); o.appendChild(list(d.feedback.to_work_on)); }
      }).catch(function (e) { fail(o, e); });
    });
  }
  function duelCheck() {
    var o = document.getElementById("a-duel-out");
    guard(o, function () {
      api("GET", "/api/duels/" + v("a-d-id").trim() + "?player=" + encodeURIComponent(me())).then(function (d) {
        clear(o);
        if (!d.done || !d.feedback) { o.appendChild(el("p", "muted", "Not finished yet.")); return; }
        o.appendChild(el("p", "", d.feedback.summary));
        o.appendChild(list(d.feedback.to_work_on));
      }).catch(function (e) { fail(o, e); });
    });
  }

  function bossStart() {
    var o = document.getElementById("a-boss-out");
    guard(o, function () {
      var names = v("a-b-players").split(",").map(function (s) { return s.trim(); }).filter(Boolean);
      if (!names.length) names = [me()];
      var body = cloudBody({ players: names });
      if (WC.doc && WC.doc.analysis && document.getElementById("a-b-gap").checked) body.session = WC.doc.id;
      api("POST", "/api/boss", body).then(showBoss).catch(function (e) { fail(o, e); });
    });
  }
  function showBoss(b) {
    var o = clear(document.getElementById("a-boss-out"));
    o.appendChild(el("p", "", b.boss + ", health " + b.hp + " of " + b.max_hp + (b.won ? ". Defeated." : "")));
    var bar = el("div", "hpbar"); var fill = el("div", "hpfill"); fill.style.width = (100 * b.hp / b.max_hp) + "%"; bar.appendChild(fill); o.appendChild(bar);
    if (b.won) return;
    o.appendChild(el("p", "", b.question));
    if (b.coop) o.appendChild(field("Who is answering", text("a-b-who", "name", b.players[0])));
    o.appendChild(field("Your explanation", area("a-b-text", 3)));
    o.appendChild(btn("a-b-send", "Attack with this explanation", function () {
      var who = b.coop ? v("a-b-who") : b.players[0];
      api("POST", "/api/boss/" + b.id + "/answer", { player: who, text: v("a-b-text") }).then(function (r) {
        showBoss(r);
        var t = r.turns[r.turns.length - 1];
        var m = el("p", "muted", "Damage " + t.damage + "." + (t.wrong.length ? " A wrong idea was spotted." : "") + (t.follow_up ? " " + t.follow_up : (t.hint ? " " + t.hint : "")));
        m.id = "a-b-last"; document.getElementById("a-boss-out").appendChild(m);
      }).catch(function (e) { warn(o, e); });
    }));
  }

  function loadDaily() {
    var o = clear(document.getElementById("a-daily-out"));
    api("GET", "/api/arena/daily").then(function (d) {
      o.appendChild(el("p", "", d.task));
      o.appendChild(el("blockquote", "", d.statement));
      o.appendChild(field("Your correction", area("a-dd-text", 3)));
      o.appendChild(btn("a-dd-send", "Check my correction", function () {
        var name;
        try { name = me(); } catch (e) { warn(o, e); return; }
        api("POST", "/api/arena/detective/" + d.id + "/answer", { name: name, text: v("a-dd-text") }).then(function (r) {
          var old = o.querySelector(".msg.error"); if (old) old.remove();
          var m = el("div", "card"); m.id = "a-dd-result";
          m.appendChild(el("p", "", r.correct ? "Correct. " + r.answer + (r.xp ? " +" + r.xp + " XP." : "") : r.answer));
          m.appendChild(list(r.rows.map(function (x) { return x.point + ": " + x.status; })));
          o.appendChild(m);
        }).catch(function (e) { warn(o, e); });
      }));
    }).catch(function (e) { fail(o, e); });
  }

  function needSession(o) { if (!WC.doc) { fail(o, new Error("Open or create a chain first.")); return false; } return true; }
  function loadDna() {
    var o = clear(document.getElementById("a-dna-out"));
    if (!needSession(o)) return;
    api("GET", "/api/sessions/" + WC.doc.id + "/dna").then(function (d) {
      var t = el("table", "dna"); var h = el("tr"); h.appendChild(el("th", "", "Key point"));
      d.labels.forEach(function (l) { h.appendChild(el("th", "", l)); });
      if (d.repair) h.appendChild(el("th", "", "After repair"));
      t.appendChild(h);
      d.rows.forEach(function (r) {
        var tr = el("tr"); tr.appendChild(el("td", "", r.text));
        r.cells.forEach(function (c, i) { var td = el("td", "cell-" + c, c); if (r.first_change && r.first_change.step === i) td.className += " first"; tr.appendChild(td); });
        if (d.repair) tr.appendChild(el("td", "cell-" + r.repair, r.repair || ""));
        t.appendChild(tr);
      });
      o.appendChild(t);
      if (d.ai_participants.length) o.appendChild(list(d.ai_participants.map(function (a) { return "Step " + a.step + " was an AI participant: " + a.planted; })));
      o.appendChild(el("p", "hint", d.note));
    }).catch(function (e) { fail(o, e); });
  }
  function doReverse() {
    var o = clear(document.getElementById("a-rev-out"));
    if (!needSession(o)) return;
    api("POST", "/api/sessions/" + WC.doc.id + "/reverse", { text: v("a-rev-text"), name: S.player || undefined }).then(function (r) {
      o.appendChild(el("p", "", "Your reconstruction kept " + r.recovered + " of " + r.total + " key points. The final recording kept " + r.final_recording_kept + "." + (r.xp ? " +" + r.xp + " XP." : "")));
      o.appendChild(list(r.rows.map(function (x) { return x.text + ": " + x.reconstruction + (x.missing.length ? " (missing " + x.missing.join(", ") + ")" : ""); })));
    }).catch(function (e) { fail(o, e); });
  }
  function doMulti() {
    var o = clear(document.getElementById("a-ml-out"));
    if (!needSession(o)) return;
    var langs = v("a-ml-langs").split(",").map(function (s) { return s.trim().toLowerCase(); });
    api("POST", "/api/sessions/" + WC.doc.id + "/multilingual", { langs: langs }).then(function (r) {
      o.appendChild(r.flags.length ? list(r.flags.map(function (f) { return f.label + " (" + f.lang + "): " + f.status + (f.reasons.length ? ", " + f.reasons.join("; ") : "") + ". Offline reading: " + f.translation; })) : el("p", "muted", "All steps are English."));
      var fc = r.analysis.points.map(function (p) { return p.first_change ? p.text + ": first change at " + (p.first_change.step === 0 ? "Lecturer" : "Student " + p.first_change.step) + (p.first_change.uncertain ? " (flagged, may be a translation or transcription error)" : "") : p.text + ": no change"; });
      o.appendChild(list(fc));
      o.appendChild(el("p", "hint", r.note));
    }).catch(function (e) { fail(o, e); });
  }

  function build() {
    var intro = sec("a-intro", "Arena", "Practice, compete and repair. Nothing here ranks people by mistakes, and leaderboards only show players who opt in.");
    root.appendChild(intro);

    var p = sec("a-player", "Player");
    p.appendChild(field("Your name", text("a-name", "Name", S.player)));
    p.appendChild(check("a-optin", "Show me on leaderboards"));
    p.appendChild(check("a-cloud", "Let Interview, Duel and Boss answers go to a cloud model (Gemini, Groq or Cloudflare, whichever you tick) if a key is set"));
    ["gemini", "groq", "cloudflare"].forEach(function (k) { var box = check("a-cp-" + k, "Allow " + k.charAt(0).toUpperCase() + k.slice(1)); if (k === "gemini") box.querySelector("input").checked = true; p.appendChild(box); });
    p.appendChild(field("Everyone who agrees, comma separated", text("a-cloud-names", "Ana, Ben", "")));
    p.appendChild(btn("a-load-profile", "Show my XP and badges", loadProfile));
    p.appendChild(btn("a-load-board", "Leaderboards", loadBoard, "secondary"));
    var po = out("a-profile"); p.appendChild(po); p.appendChild(out("a-board"));
    root.appendChild(p);

    var r = sec("a-room", "Group room", "Host a chain with a session code. Each person hears only the voice before theirs. Empty seats can be filled with clearly labelled AI participants.");
    r.appendChild(field("Concept", text("a-r-title", "Heat pumps", "Heat pumps")));
    r.appendChild(field("Checked key points, one per line", area("a-r-kp", 3)));
    var n = select("a-r-n", ["3", "4", "5", "2"]); r.appendChild(field("Students", n));
    r.appendChild(field("Visibility", select("a-r-vis", ["private", "public"])));
    r.appendChild(btn("a-r-create", "Create room as host", createRoom));
    r.appendChild(field("Join with a code", text("a-code", "ABC234")));
    r.appendChild(btn("a-r-join", "Join room", joinRoom, "secondary"));
    r.appendChild(btn("a-r-ai", "Fill empty seats with AI participants (host)", fillAi, "secondary"));
    r.appendChild(out("a-room-out")); r.appendChild(out("a-turn")); r.appendChild(out("a-reveal"));
    root.appendChild(r);

    var i = sec("a-interview", "Whisper Interview", "Spoken or typed practice. Feedback is formative, not a prediction of hiring outcomes.");
    i.appendChild(field("Kind", select("a-i-kind", ["technical", "behavioural", "graduate", "viva"])));
    i.appendChild(field("Difficulty", select("a-i-diff", ["medium", "easy", "hard"])));
    i.appendChild(check("a-i-press", "Pressure mode (timed, with interruptions, you can leave any time)"));
    i.appendChild(btn("a-i-start", "Start interview", startInterview));
    i.appendChild(out("a-int-out"));
    root.appendChild(i);

    var d = sec("a-duel", "Whisper Duel", "Two people explain the same concept separately and get constructive feedback on the same checked points.");
    d.appendChild(field("Concept", text("a-d-title", "", "Heat pumps")));
    d.appendChild(field("Checked key points, one per line", area("a-d-kp", 3)));
    d.appendChild(btn("a-d-start", "Create duel", duelStart));
    d.appendChild(field("Duel code", text("a-d-id", "")));
    d.appendChild(field("Your explanation", area("a-d-text", 3)));
    d.appendChild(btn("a-d-send", "Submit my explanation", duelSubmit, "secondary"));
    d.appendChild(btn("a-d-check", "Check feedback", duelCheck, "secondary"));
    d.appendChild(out("a-duel-out"));
    root.appendChild(d);

    var b = sec("a-boss", "Boss battle", "Explain the concept correctly to bring the boss's health down. Add several names, comma separated, for a cooperative battle.");
    b.appendChild(field("Players", text("a-b-players", "me, or Ana, Ben", "")));
    b.appendChild(check("a-b-gap", "Fight the gaps from the open chain instead of the Entropy Dragon"));
    b.appendChild(btn("a-b-start", "Start battle", bossStart));
    b.appendChild(out("a-boss-out"));
    root.appendChild(b);

    var q = sec("a-daily", "Misconception Detective and daily challenge", "A statement with a deliberate error. Find it, explain it and correct it.");
    q.appendChild(btn("a-daily-load", "Today's challenge", loadDaily));
    q.appendChild(out("a-daily-out"));
    root.appendChild(q);

    var k = sec("a-chain", "Tools for the open chain", "These use the chain currently open in Record or Reveal.");
    k.appendChild(btn("a-dna-load", "Knowledge DNA", loadDna));
    k.appendChild(out("a-dna-out"));
    k.appendChild(field("Reverse Whisper: rebuild the original from the final recording", area("a-rev-text", 3)));
    k.appendChild(btn("a-rev-send", "Compare my reconstruction", doReverse, "secondary"));
    k.appendChild(out("a-rev-out"));
    k.appendChild(field("Multilingual: one language per voice (en, es, fr, de)", text("a-ml-langs", "en,es,fr,en,en", "")));
    k.appendChild(btn("a-ml-send", "Check meaning across languages", doMulti, "secondary"));
    k.appendChild(out("a-ml-out"));
    root.appendChild(k);
  }

  build();
})();
