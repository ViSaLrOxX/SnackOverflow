(function () {
  var LABELS = ["Lecturer", "Student 1", "Student 2", "Student 3", "Student 4"];
  function setLabels(n) { LABELS = ["Lecturer"]; for (var i = 1; i <= n; i++) LABELS.push("Student " + i); }
  var STATE = { doc: null, caps: {}, rec: null, spoken: null };
  var $ = function (id) { return document.getElementById(id); };

  function api(method, path, body, raw, extra) {
    var opts = { method: method, headers: Object.assign({}, extra || {}) };
    if (raw) { opts.body = raw.blob; opts.headers["Content-Type"] = raw.type; if (raw.duration) opts.headers["X-Duration"] = String(raw.duration); }
    else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
    return fetch(path, opts).then(function (r) {
      var ct = r.headers.get("Content-Type") || "";
      if (ct.indexOf("application/json") === 0) {
        return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || "request failed"); return j; });
      }
      if (!r.ok) throw new Error("request failed");
      return r.blob().then(function (b) { return { blob: b, voice: r.headers.get("X-Voice") }; });
    });
  }

  function say(id, text, bad) { var el = $(id); el.textContent = text || ""; el.className = "msg" + (bad ? " error" : ""); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function sid() { return STATE.doc.id; }
  function refresh() { return api("GET", "/api/sessions/" + sid()).then(function (d) { STATE.doc = d; return d; }); }

  function showCaps() {
    var c = STATE.caps, bits = [];
    if (c.offline_only) bits.push("Offline only mode is on, no cloud calls will be made.");
    else {
      var missing = [];
      [["gemini", "Gemini", "gemini_model"], ["groq", "Groq", "groq_model"], ["mistral", "Mistral", "mistral_model"], ["cloudflare", "Cloudflare", "cloudflare_model"], ["cohere", "Cohere"], ["openrouter", "OpenRouter", "openrouter_model"], ["elevenlabs", "ElevenLabs"]].forEach(function (p) {
        if (c[p[0]]) bits.push(p[1] + " key found" + (p[2] ? " (" + c[p[2]] + ")" : "") + ".");
        else missing.push(p[1]);
      });
      if (!c.gemini) bits.unshift("No Gemini key, analysis runs offline. Add GEMINI_API_KEY=your-key to the .env file next to run.sh and restart.");
      if (missing.length && missing.length < 7) bits.push("No key for " + missing.join(", ") + ".");
      if (!c.elevenlabs) bits.push("The browser voice reads the debrief.");
    }
    $("caps").textContent = bits.join(" ");
    $("live-check").hidden = !!c.offline_only;
    $("live-check").disabled = !c.gemini;
    $("live-check").title = c.gemini ? "" : "Add GEMINI_API_KEY to .env first";
  }

  function runLiveCheck() {
    say("live-msg", "Calling Gemini once...");
    api("POST", "/api/live-check", { provider: "gemini" }, undefined, { "X-Whisper-Token": (document.querySelector("meta[name=live-token]") || {}).content || "" }).then(function (r) { say("live-msg", r.detail, !r.ok); })
      .catch(function (e) { say("live-msg", e.message, true); });
  }

  function timelineHint() {
    var t = $("timeline");
    $("timeline-hint").hidden = !(t.scrollWidth > t.clientWidth + 2);
  }
  window.addEventListener("resize", timelineHint);
  if (window.ResizeObserver) new ResizeObserver(timelineHint).observe($("timeline"));

  function go(tab) {
    setTimeout(timelineHint, 50);
    STATE.tab = tab;
    ["record", "reveal", "repair", "arena", "class"].forEach(function (t) {
      $("panel-" + t).hidden = t !== tab;
      $("tab-" + t).setAttribute("aria-selected", t === tab ? "true" : "false");
    });
  }

  function updateVisibility() {
    var has = !!STATE.doc.analysis;
    $("reveal-empty").hidden = has; $("reveal-body").hidden = !has;
    $("repair-empty").hidden = has; $("repair-body").hidden = !has;
    $("sample-tag").hidden = !STATE.doc.sample;
    $("sample-debrief").hidden = !STATE.doc.sample;
    $("reveal-title").textContent = STATE.doc.title;
  }

  function enterSession(d, tab) {
    if (STATE.doc && STATE.doc.id !== d.id) { stopRecording(); endVoice(); }
    var old = $("fill-demo"); if (old) old.remove();
    STATE.doc = d; STATE.sel = null; setLabels(d.students);
    $("consent").hidden = false; $("chain").hidden = false;
    $("instr-show").textContent = d.instructions || "";
    buildCards(); renderConsent(); renderResults();
    if (tab) go(tab);
  }

  function firstOverall() {
    var a = STATE.doc && STATE.doc.analysis, best = null;
    if (!a) return null;
    a.points.forEach(function (p) { if (p.first_change && (!best || p.first_change.step < best.fc.step)) best = { p: p, fc: p.first_change }; });
    return best;
  }

  function changeWords(fc) {
    var from = (fc.dropped || []).join(" "), to = fc.to_phrase || (fc.introduced || []).join(" ");
    return { from: from, to: to };
  }

  function renderBanner() {
    var box = $("banner"); box.textContent = "";
    var f = firstOverall();
    if (!f) { box.appendChild(el("div", "banner", "No change found. Every key point survived the chain.")); return; }
    var b = el("div", "banner"); b.id = "first-banner";
    var at = atLabel(f.fc.step, f.fc);
    b.appendChild(el("strong", "", "First meaning change \u00b7 " + LABELS[f.fc.step] + (at ? " \u00b7 " + at : "")));
    var w = changeWords(f.fc);
    if (f.fc.quote) b.appendChild(el("p", "", "\u201c" + f.fc.quote + "\u201d"));
    else if (w.to) b.appendChild(el("p", "", w.from ? "\u201c" + w.from + "\u201d became \u201c" + w.to + "\u201d" : "Now says \u201c" + w.to + "\u201d"));
    if (w.from && w.to && f.fc.quote) b.appendChild(el("p", "muted", "\u201c" + w.from + "\u201d became \u201c" + w.to + "\u201d"));
    if (STATE.doc.steps[f.fc.step].has_audio) {
      var link = el("button", "link", at ? "Hear the change (play from " + at + ")" : "Hear the change"); link.type = "button"; link.id = "hear-change";
      link.onclick = function () { playStep(f.fc.step, f.fc.at); };
      b.appendChild(link);
    }
    box.appendChild(b);
  }

  function classify(p) {
    if (p.source_issue || STATE.doc.disputes.indexOf(p.id) >= 0) return "unclear";
    if (!p.first_change) return "survived";
    return p.first_change.to === "distorted" ? "changed" : "dropped";
  }

  function renderFindings() {
    var a = STATE.doc.analysis, box = $("findings"); box.textContent = "";
    var f = $("filter").value;
    var list = a.points.filter(function (p) { return f === "all" || classify(p) === f; });
    if (!list.length) { box.appendChild(el("p", "muted", "No findings match this filter.")); $("voice-cards").textContent = ""; return; }
    if (!list.some(function (p) { return p.id === STATE.sel; })) STATE.sel = list[0].id;
    list.forEach(function (p) {
      var b = el("button", "", ""); b.type = "button"; b.id = "finding-" + p.id;
      b.setAttribute("aria-pressed", p.id === STATE.sel ? "true" : "false");
      b.appendChild(el("span", "", p.text)); b.appendChild(el("span", "chip " + (classify(p) === "survived" ? "survived" : classify(p) === "changed" ? "distorted" : classify(p) === "dropped" ? "weakened" : ""), classify(p)));
      b.onclick = function () { STATE.sel = p.id; renderFindings(); };
      box.appendChild(b);
    });
    renderVoiceCards(a.points.filter(function (p) { return p.id === STATE.sel; })[0]);
  }

  function explain(p, i) {
    var s = p.steps[i], fc = p.first_change;
    if (i === 0) return "The lecturer's version, used as the reference.";
    if (s.overridden) return "Set by a group verdict.";
    if (fc && fc.step === i && fc.explanation) return fc.explanation;
    if (s.status === "survived") return "The key words of this point came through.";
    var bits = [];
    if (s.wrong_found && s.wrong_found.length) bits.push("It matches the known mistake \u201c" + s.wrong_found[0] + "\u201d.");
    if (s.negated && s.negated.length) bits.push("A key word was negated.");
    if (s.missing && s.missing.length) bits.push("Not heard: " + s.missing.join(", ") + ".");
    return bits.join(" ") || "The meaning differs from the lecturer's version.";
  }

  function quoteFor(p, i) {
    var fc = p.first_change;
    if (fc && fc.step === i && fc.quote) return fc.quote;
    var t = STATE.doc.steps[i].transcript || "(no transcript)";
    return t.length > 220 ? t.slice(0, 217) + "..." : t;
  }

  function renderVoiceCards(p) {
    var box = $("voice-cards"); box.textContent = "";
    LABELS.forEach(function (label, i) {
      var st = STATE.doc.steps[i], s = p.steps[i], fc = p.first_change;
      var card = el("div", "vcard"); card.id = "vcard-" + i;
      card.appendChild(el("div", "vnum", "0" + (i + 1)));
      var body = el("div", "vbody");
      var head = el("div", "vhead");
      var play = el("button", "secondary", "Play"); play.type = "button"; play.id = "vplay-" + i; play.disabled = !st.has_audio;
      play.setAttribute("aria-label", "Play " + label);
      play.onclick = function () { playStep(i); };
      head.appendChild(play);
      var nm = el("span", "name", label); head.appendChild(nm);
      head.appendChild(el("span", "muted", (i === 0 ? "Source recording" : "Recording") + (st.duration ? " \u00b7 " + clock(st.duration) : "")));
      head.appendChild(el("span", "sp"));
      head.appendChild(el("span", "chip " + (i === 0 ? "original" : s.status), i === 0 ? "Original" : statusText(s.status)));
      var tog = el("button", "secondary", "Details"); tog.type = "button"; tog.setAttribute("aria-expanded", "false"); tog.id = "vtoggle-" + i;
      head.appendChild(tog);
      body.appendChild(head);
      var det = el("div", "vdetail"); det.id = "vdetail-" + i;
      det.appendChild(el("p", "", "\u201c" + quoteFor(p, i) + "\u201d"));
      var ev = (p.evidence || []).filter(function (e) { return e.step === i; })[0];
      if (ev) det.appendChild(el("p", "muted evidence", ev.verified === null ? "No words in this step matched this key point, so there is nothing to quote." : ev.verified ? "Quote found word for word in this step's transcript." : "This quote was not found in the transcript. Treat the finding as unverified."));
      det.appendChild(el("p", "muted", explain(p, i)));
      var drow = el("div", "row");
      if (fc && fc.step === i && st.has_audio) {
        var from = atLabel(i, fc);
        var pf = el("button", "secondary", from ? "Play from " + from : "Play the change"); pf.type = "button"; pf.id = "vfrom-" + i;
        pf.onclick = function () { playStep(i, fc.at); };
        drow.appendChild(pf);
      }
      var open = el("button", "secondary", "Challenge or set a verdict"); open.type = "button"; open.id = "vopen-" + i;
      open.onclick = function () { showDetail(p, i); var f = $("finding"); if (f && f.scrollIntoView) f.scrollIntoView({ block: "center" }); };
      if (i > 0) drow.appendChild(open);
      det.appendChild(drow);
      var expanded = !!(fc && fc.step === i);
      det.hidden = !expanded; tog.setAttribute("aria-expanded", expanded ? "true" : "false");
      tog.onclick = function () { det.hidden = !det.hidden; tog.setAttribute("aria-expanded", det.hidden ? "false" : "true"); };
      body.appendChild(det); card.appendChild(body); box.appendChild(card);
    });
  }

  function renderKp() {
    ["kp-list", "kp-list2"].forEach(function (id) {
      var ul = $(id); ul.textContent = "";
      STATE.doc.points.forEach(function (p) { ul.appendChild(el("li", "", p.text)); });
    });
  }

  function debriefLines() {
    var a = STATE.doc.analysis, lines = [a.summary];
    a.points.forEach(function (p) { if (p.first_change) lines.push(p.first_change.narration); });
    return lines;
  }

  function debriefAll() {
    if (!STATE.doc.analysis) { say("voice-msg", "Run the comparison first.", true); return; }
    debriefLines().reduce(function (pr, l) { return pr.then(function () { return voice(l); }); }, Promise.resolve())
      .catch(function (e) { say("voice-msg", e.message, true); });
  }

  function renderRepairTab() {
    var f = firstOverall(), box = $("repair-finding"); box.textContent = "";
    if (f) {
      box.appendChild(el("strong", "", "Finding under discussion \u00b7 " + LABELS[f.fc.step]));
      box.appendChild(el("p", "", f.p.text));
      if (f.fc.quote) box.appendChild(el("p", "say", "\u201c" + f.fc.quote + "\u201d"));
    } else box.appendChild(el("p", "", "Every key point survived. Write the explanation anyway to check it."));
    $("repair-debrief").textContent = debriefLines().join(" ");
  }

  function askSection() {
    function ask() {
      var q = $("ask-text").value.trim();
      if (!q) return;
      var f = firstOverall();
      api("POST", "/api/sessions/" + sid() + "/ask", { question: q, point_id: STATE.sel || (f && f.p.id) || "" }).then(function (r) {
        var out = $("ask-out"); out.hidden = false; out.textContent = r.reply; return voice(r.reply);
      }).catch(function (e) { var out = $("ask-out"); out.hidden = false; out.textContent = e.message; });
    }
    $("ask-go").onclick = ask;
    $("ask-mic").onclick = function () {
      var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { var out = $("ask-out"); out.hidden = false; out.textContent = "This browser has no speech recognition. Type the question instead."; return; }
      var r = new SR(); r.onresult = function (e) { $("ask-text").value = e.results[0][0].transcript; ask(); };
      r.onerror = function () { var out = $("ask-out"); out.hidden = false; out.textContent = "Could not hear that. Type the question instead."; };
      r.start();
    };
  }

  function sampleSection() {
    $("sample").onclick = function () {
      api("POST", "/api/sample").then(function (d) { enterSession(d, "reveal"); loadEgress(); }).catch(function (e) { say("setup-msg", e.message, true); });
    };
    $("hero-start").onclick = function () { go("record"); $("title").focus(); };
    ["record", "reveal", "repair", "arena", "class"].forEach(function (t) {
      $("tab-" + t).onclick = function () { go(t); if (t === "class") renderClass(); };
    });
    $("to-reveal").onclick = function () { go("reveal"); };
    $("go-reveal").onclick = function () {
      if (STATE.doc.analysis) { go("reveal"); return; }
      $("analyze").click();
    };
  }

  function renderClass() {
    api("GET", "/api/dashboard").then(function (d) {
      var body = $("class-table").tBodies[0]; body.textContent = "";
      $("class-empty").hidden = d.points.length > 0;
      $("class-table").hidden = d.points.length === 0;
      $("class-summary").textContent = d.sessions + (d.sessions === 1 ? " chain" : " chains") + " compared." +
        (d.hardest_step !== null ? " Most first changes happen at " + LABELS_FOR(d.hardest_step) + "." : "");
      d.points.forEach(function (r) {
        var tr = document.createElement("tr");
        [r.text, String(r.sessions), r.drifted + " (" + Math.round(r.rate * 100) + "%)", r.usual_step === null ? "-" : LABELS_FOR(r.usual_step), r.usual_kind || "-"].forEach(function (t) {
          var td = document.createElement("td"); td.textContent = t; tr.appendChild(td);
        });
        body.appendChild(tr);
      });
    }).catch(function () {});
  }

  function LABELS_FOR(step) { return step === 0 ? "the lecturer" : "student " + step; }

  function readFileBase64(file) {
    return new Promise(function (resolve, reject) {
      var r = new FileReader();
      r.onload = function () { var s = String(r.result); resolve(s.slice(s.indexOf(",") + 1)); };
      r.onerror = function () { reject(new Error("could not read that file")); };
      r.readAsDataURL(file);
    });
  }

  function showScan(d) {
    var box = $("scan-result"); box.hidden = false;
    var heads = { flagged: "Flagged for review", partial: "Partly checked", unchecked: "Images not checked" };
    $("scan-head").textContent = heads[d.status] || "Nothing flagged";
    $("scan-text").textContent = d.message;
    var list = $("scan-list"); list.textContent = "";
    d.flags.concat(d.notices || []).forEach(function (f) { list.appendChild(el("li", "", f.detail)); });
    $("scan-stages").textContent = d.stages.map(function (s) {
      if (s.stage === "web search") return "Web search: " + (s.done ? "done. " : "skipped. ") + (s.note || "");
      if (s.stage === "local scan") return "Local scan: done." + (s.nsfw_note ? " " + s.nsfw_note : "");
      return "Final scan: " + s.result + ".";
    }).join(" ");
    $("scan-caveat").textContent = d.caveat;
  }

  function loadText(d) {
    $("lecture-notes").value = d.text;
    var cut = d.truncated ? " Only the first 30000 characters were loaded." : "";
    say("lecture-msg", "The text is in the box above, check it and build a chain." + cut);
  }

  function uploadSection() {
    $("upload-go").onclick = function () {
      var f = $("upload-file").files[0];
      if (!f) { say("lecture-msg", "Choose a file first.", true); return; }
      say("lecture-msg", "Scanning " + f.name + "...");
      readFileBase64(f).then(function (data) {
        return api("POST", "/api/scan", { filename: f.name, data: data, web_consent: $("upload-web").checked });
      }).then(function (d) {
        showScan(d);
        var kept = $("lecture-notes").value ? " The text already in the box has not changed." : "";
        $("upload-anyway").hidden = true;
        if (d.flagged) { say("lecture-msg", "This upload was not loaded. " + d.message + kept, true); return; }
        if (d.status === "partial" || d.status === "unchecked") {
          $("upload-anyway").hidden = !d.text;
          $("upload-anyway").onclick = function () { $("upload-anyway").hidden = true; loadText(d); };
          say("lecture-msg", "This upload has not passed, so nothing was loaded. " + d.message + kept, true);
          return;
        }
        if (d.text) loadText(d);
        else say("lecture-msg", "Nothing flagged. This file has no text to build a chain from." + kept);
      }).catch(function (e) { say("lecture-msg", e.message, true); });
    };
  }

  function setupSection() {
    uploadSection();
    $("lecture-go").onclick = function () {
      say("lecture-msg", "Building the chain...");
      api("POST", "/api/lecture", { title: $("title").value, notes: $("lecture-notes").value, students: Number($("students").value) }).then(function (d) {
        enterSession(d, "reveal");
        updateVisibility();
        say("lecture-msg", "");
      }).catch(function (e) { say("lecture-msg", e.message, true); });
    };
    $("demo").onclick = function () {
      api("GET", "/api/demo").then(function (d) {
        $("title").value = d.title; $("keypoints").value = d.key_points; STATE.demo = d;
        say("setup-msg", "Example loaded.");
      });
    };
    $("start").onclick = function () {
      api("POST", "/api/sessions", { title: $("title").value, key_points: $("keypoints").value, students: Number($("students").value), instructions: $("instructions").value }).then(function (d) {
        enterSession(d);
        say("setup-msg", "Chain started. Record or type each step below.");
        loadDemoTranscripts();
      }).catch(function (e) { say("setup-msg", e.message, true); });
    };
  }

  function loadDemoTranscripts() {
    if (!STATE.demo || $("keypoints").value !== STATE.demo.key_points) return;
    var add = el("button", "secondary", "Fill the example transcripts");
    add.type = "button"; add.id = "fill-demo";
    add.onclick = function () {
      var jobs = STATE.demo.transcripts.map(function (t, i) { return api("PUT", "/api/sessions/" + sid() + "/steps/" + i + "/transcript", { text: t }); });
      Promise.all(jobs).then(refresh).then(function () { buildCards(); add.remove(); }).catch(function (e) { say("setup-msg", e.message, true); });
    };
    $("chain").insertBefore(add, $("cards"));
  }

  function renderConsent() {
    var c = STATE.doc.consent;
    var cloudOn = c.given && (c.gemini || c.openrouter || c.elevenlabs || c.groq || c.mistral || c.cloudflare || c.cohere);
    $("mode").textContent = cloudOn ? "Cloud allowed" : "Local mode";
    $("mode").className = "badge " + (cloudOn ? "cloud" : "ok");
    $("foot-state").textContent = cloudOn ? "Cloud use allowed for " + c.names.join(", ") : "Offline recording ready";
    $("consent-state").textContent = c.given ? "Recorded for " + c.names.join(", ") : "No cloud use allowed";
    $("c-gemini").checked = c.gemini; $("c-openrouter").checked = !!c.openrouter; $("c-groq").checked = !!c.groq; $("c-cloudflare").checked = !!c.cloudflare; $("c-mistral").checked = !!c.mistral; $("c-cohere").checked = !!c.cohere; $("c-crawl").checked = !!c.crawl; $("c-eleven").checked = c.elevenlabs; $("names").value = c.names.join(", ");
    setVoiceUi(VOICE.conv ? "live" : "idle");
  }

  function consentSection() {
    $("save-consent").onclick = function () {
      var names = $("names").value.split(",").map(function (s) { return s.trim(); }).filter(Boolean);
      api("POST", "/api/sessions/" + sid() + "/consent", { names: names, gemini: $("c-gemini").checked, openrouter: $("c-openrouter").checked, groq: $("c-groq").checked, cloudflare: $("c-cloudflare").checked, mistral: $("c-mistral").checked, cohere: $("c-cohere").checked, elevenlabs: $("c-eleven").checked, crawl: $("c-crawl").checked })
        .then(refresh).then(function () { renderConsent(); buildCards(); say("consent-msg", "Consent recorded."); loadEgress(); })
        .catch(function (e) { say("consent-msg", e.message, true); });
    };
  }

  function buildCards() {
    var box = $("cards"), drafts = {};
    // Rebuilding must not lose typing: keep a box that differs from what it was filled with, unless the saved text moved on.
    if (box.dataset.session === sid()) LABELS.forEach(function (label, i) {
      var old = $("tr-" + i);
      if (old && old.value !== old.dataset.saved && STATE.doc.steps[i].transcript === old.dataset.saved) drafts[i] = old.value;
    });
    box.dataset.session = sid(); box.textContent = "";
    var tProvider = STATE.caps.gemini && STATE.doc.consent.gemini ? "gemini" : (STATE.caps.elevenlabs && STATE.doc.consent.elevenlabs ? "elevenlabs" : "");
    var canTranscribe = !!tProvider;
    LABELS.forEach(function (label, i) {
      var step = STATE.doc.steps[i];
      var card = el("div", "card"); card.id = "card-" + i;
      card.appendChild(el("h3", "", label + (i === 0 ? " (about 30 seconds)" : " (hears only " + LABELS[i - 1] + ")")));
      var row = el("div", "row");
      var rec = el("button", "", step.has_audio ? "Record again" : "Record"); rec.type = "button"; rec.id = "rec-" + i;
      rec.onclick = function () { toggleRecord(i, rec, status); };
      var status = el("span", "muted", step.has_audio ? "Recording saved on this laptop" : "No recording yet"); status.id = "rs-" + i;
      row.appendChild(rec); row.appendChild(status); card.appendChild(row);
      if (step.has_audio) { var a = el("audio"); a.controls = true; a.id = "audio-" + i; a.src = "/api/sessions/" + sid() + "/steps/" + i + "/audio?t=" + Date.now(); card.appendChild(a); }
      var lab = el("label", "", "Transcript"); lab.htmlFor = "tr-" + i; card.appendChild(lab);
      var ta = el("textarea"); ta.rows = 3; ta.id = "tr-" + i; ta.dataset.saved = step.transcript;
      ta.value = i in drafts ? drafts[i] : step.transcript; card.appendChild(ta);
      var chain = sid();
      function stored() { if (sid() === chain) { ta.dataset.saved = STATE.doc.steps[i].transcript; renderResults(); } }
      var row2 = el("div", "row");
      var save = el("button", "secondary", "Save transcript"); save.type = "button"; save.id = "save-" + i;
      save.onclick = function () {
        api("PUT", "/api/sessions/" + sid() + "/steps/" + i + "/transcript", { text: ta.value }).then(refresh).then(function () { stored(); msg.textContent = "Saved"; })
          .catch(function (e) { msg.textContent = e.message; });
      };
      var msg = el("span", "muted", i in drafts ? "Not saved yet" : ""); msg.id = "tm-" + i;
      row2.appendChild(save);
      if (step.has_audio && canTranscribe) {
        var tx = el("button", "secondary", "Transcribe with " + (tProvider === "gemini" ? "Gemini" : "ElevenLabs")); tx.type = "button"; tx.id = "tx-" + i;
        tx.onclick = function () {
          msg.textContent = "Sending this recording to " + (tProvider === "gemini" ? "Gemini" : "ElevenLabs") + "...";
          api("POST", "/api/sessions/" + sid() + "/steps/" + i + "/transcribe", { provider: tProvider }).then(function (r) { ta.value = r.text; msg.textContent = "Transcribed"; return refresh(); })
            .then(stored).then(loadEgress).catch(function (e) { msg.textContent = e.message; });
        };
        row2.appendChild(tx);
      }
      row2.appendChild(msg); card.appendChild(row2); box.appendChild(card);
    });
  }

  function recorderFor(i, onDone, onFail) {
    if (!navigator.mediaDevices || !window.MediaRecorder) { onFail("This browser cannot record audio."); return; }
    var session = sid(), mine = { step: i, mr: null };
    STATE.rec = mine;
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      function release() { stream.getTracks().forEach(function (t) { t.stop(); }); }
      if (STATE.rec !== mine) { release(); return; }
      var chunks = [], mr = new MediaRecorder(stream), started = Date.now(), timer;
      mr.ondataavailable = function (e) { if (e.data.size) chunks.push(e.data); };
      mr.onstop = function () {
        clearTimeout(timer);
        release();
        if (STATE.rec === mine) STATE.rec = null;
        var blob = new Blob(chunks, { type: mr.mimeType || "audio/webm" });
        api("PUT", "/api/sessions/" + session + "/steps/" + i + "/audio", undefined, { blob: blob, type: blob.type, duration: (Date.now() - started) / 1000 })
          .then(refresh).then(function () { renderResults(); onDone(); }).catch(function (e) { onFail(e.message); });
      };
      mr.start();
      timer = setTimeout(function () { if (mr.state !== "inactive") mr.stop(); }, 90000);
      mine.mr = mr;
    }).catch(function () { if (STATE.rec === mine) { STATE.rec = null; onFail("Microphone access was refused."); } });
  }

  function stopRecording() {
    var r = STATE.rec; STATE.rec = null;
    if (r && r.mr && r.mr.state !== "inactive") r.mr.stop();
  }

  function toggleRecord(i, btn, status) {
    if (STATE.rec && STATE.rec.step === i) { if (STATE.rec.mr) { stopRecording(); btn.disabled = true; } return; }
    if (STATE.rec) return;
    btn.textContent = "Stop";
    status.textContent = "Recording"; status.className = "recording";
    recorderFor(i, function () { buildCards(); }, function (m) { btn.textContent = "Record"; btn.disabled = false; status.className = "muted"; status.textContent = m; });
  }

  function pickVoice(voices) {
    var wanted = navigator.language.toLowerCase().replace(/_/g, "-");
    var same = voices.filter(function (v) { return v.lang.toLowerCase().replace(/_/g, "-").split("-")[0] === wanted.split("-")[0]; });
    var warm = same.filter(function (v) { return /natural|neural|enhanced|premium|online/i.test(v.name); });
    var exact = same.filter(function (v) { return v.lang.toLowerCase().replace(/_/g, "-") === wanted; });
    return warm[0] || exact[0] || same[0];
  }

  function speakLocal(text) {
    return new Promise(function (resolve) {
      if (!window.speechSynthesis) return resolve();
      var u = new SpeechSynthesisUtterance(text); u.onend = resolve; u.onerror = resolve;
      var voice = pickVoice(window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : []);
      if (voice) u.voice = voice;
      u.rate = 0.95;
      window.speechSynthesis.speak(u);
    });
  }

  var PLAYER = null, PLAYER_DONE = null;

  function stopAudio() { if (PLAYER) { PLAYER.pause(); URL.revokeObjectURL(PLAYER.src); PLAYER = null; } if (PLAYER_DONE) { var d = PLAYER_DONE; PLAYER_DONE = null; d(); } }

  function playBlob(blob, startSec) {
    return new Promise(function (resolve) {
      stopAudio();
      var a = new Audio(URL.createObjectURL(blob)); PLAYER = a; PLAYER_DONE = resolve; a.onended = function () { PLAYER_DONE = null; resolve(); }; a.onerror = function () { PLAYER_DONE = null; resolve(); };
      if (startSec > 0) a.addEventListener("loadedmetadata", function () { try { a.currentTime = startSec; } catch (e) {} });
      a.play().catch(resolve);
    });
  }

  function voice(text) {
    return api("POST", "/api/sessions/" + sid() + "/narrate", { text: text }).then(function (r) {
      if (r.blob) { say("voice-msg", "Spoken by ElevenLabs"); return playBlob(r.blob); }
      say("voice-msg", "Browser voice used (" + r.reason + ")");
      return speakLocal(r.text);
    }).then(loadEgress);
  }

  function playStep(i, frac) {
    var s = STATE.doc.steps[i];
    if (!s.has_audio) return Promise.resolve();
    var start = frac != null && s.duration ? Math.max(0, frac * s.duration - 0.8) : 0;
    return fetch("/api/sessions/" + sid() + "/steps/" + i + "/audio").then(function (r) { return r.blob(); }).then(function (b) { return playBlob(b, start); });
  }

  function clock(sec) { sec = Math.max(0, Math.round(sec)); return Math.floor(sec / 60) + ":" + ("0" + (sec % 60)).slice(-2); }

  function atLabel(i, fc) {
    var s = STATE.doc.steps[i];
    if (!fc || fc.at == null || !s.duration) return "";
    return "~" + clock(Math.max(0, fc.at * s.duration - 0.8));
  }

  function focusMode() {
    var ov = $("overlay"), idx = 0, listened = false, tick;
    function next() { while (idx < LABELS.length && STATE.doc.steps[idx].has_audio) idx++; }
    function paint() {
      next();
      if (idx >= LABELS.length) { exit(); say("setup-msg", "Every step is recorded."); buildCards(); return; }
      $("ov-step").textContent = LABELS[idx];
      $("ov-time").textContent = "";
      if (idx > 0 && !listened) $("ov-btn").textContent = "Play " + LABELS[idx - 1] + "'s recording";
      else $("ov-btn").textContent = "Start recording";
    }
    function exit() { ov.hidden = true; clearInterval(tick); stopRecording(); }
    $("focus").onclick = function () { ov.hidden = false; idx = 0; listened = false; paint(); };
    $("ov-exit").onclick = function () { exit(); buildCards(); };
    $("ov-btn").onclick = function () {
      var b = $("ov-btn");
      if (STATE.rec) { if (STATE.rec.mr) { stopRecording(); b.disabled = true; clearInterval(tick); } return; }
      if (idx > 0 && !listened) {
        b.disabled = true; $("ov-time").textContent = "Listening";
        playStep(idx - 1).then(function () { listened = true; b.disabled = false; paint(); },
          function () { b.disabled = false; $("ov-time").textContent = "Could not play that recording. Try again."; });
        return;
      }
      b.textContent = "Stop";
      var t0 = Date.now();
      tick = setInterval(function () { $("ov-time").textContent = Math.round((Date.now() - t0) / 1000) + " s"; }, 500);
      recorderFor(idx, function () { b.disabled = false; listened = false; paint(); },
        function (m) { clearInterval(tick); b.disabled = false; paint(); $("ov-time").textContent = m; });
    };
  }

  function statusText(s) { return { survived: "kept", weakened: "weaker", lost: "lost", distorted: "wrong" }[s] || s; }

  function renderResults() {
    var a = STATE.doc.analysis, tl = $("timeline"), sm = $("summary");
    tl.textContent = ""; sm.textContent = ""; $("detail").textContent = "";
    updateVisibility();
    if (!a) return;
    if (a.stale) { var old = el("p", "say", "A transcript or recording changed after this comparison. Compare again to update it."); old.id = "stale"; sm.appendChild(old); }
    sm.appendChild(el("p", "", a.summary));
    sm.appendChild(el("p", "muted", "Engine: " + a.engine + (a.note ? ". " + a.note : "")));
    var cols = "minmax(150px, 1.6fr) repeat(" + LABELS.length + ", minmax(64px, 1fr))";
    var head = el("div", "trow thead"); head.style.gridTemplateColumns = cols; head.appendChild(el("div", "", "Key point"));
    LABELS.forEach(function (l) { head.appendChild(el("div", "", l)); }); tl.appendChild(head);
    a.points.forEach(function (p) {
      var row = el("div", "trow"); row.style.gridTemplateColumns = cols; row.appendChild(el("div", "tlabel", p.text + (p.source_issue ? " (the lecturer did not get this across)" : "")));
      p.steps.forEach(function (s, i) {
        var c = el("button", "cell " + s.status, statusText(s.status)); c.type = "button";
        c.id = "cell-" + p.id + "-" + i; c.setAttribute("aria-label", p.text + ", " + LABELS[i] + ", " + statusText(s.status));
        if (p.first_change && p.first_change.step === i) { c.classList.add("first"); c.textContent = statusText(s.status) + " (first)"; }
        if (STATE.doc.disputes.indexOf(p.id) >= 0) c.classList.add("disputed");
        if (s.overridden) { c.classList.add("verdict"); c.textContent += " *"; }
        c.onclick = function () { showDetail(p, i); };
        row.appendChild(c);
      });
      tl.appendChild(row);
    });
    sm.appendChild(el("p", "legend", "Kept, weaker, lost, wrong. The outlined cell is where that key point first changed. Dashed cells are disputed by the group. A star marks a group verdict that replaced the automatic reading."));
    renderPending();
    var firsts = a.points.filter(function (p) { return p.first_change; });
    if (!STATE.sel || !a.points.some(function (p) { return p.id === STATE.sel; })) STATE.sel = (firsts[0] || a.points[0]).id;
    if (firsts.length) showDetail(firsts[0], firsts[0].first_change.step);
    renderBanner(); renderFindings(); renderKp(); renderRepairTab();
    setTimeout(timelineHint, 0);
  }

  function showDetail(p, i) {
    var d = $("detail"); d.textContent = "";
    var box = el("div", "finding"); box.id = "finding";
    var s = p.steps[i];
    box.appendChild(el("p", "", p.text));
    box.appendChild(el("p", "muted", LABELS[i] + ": " + statusText(s.status) + ", " + Math.round(s.coverage * 100) + "% of key words heard"));
    if (s.missing && s.missing.length) box.appendChild(el("p", "muted", "Not heard: " + s.missing.join(", ")));
    if (STATE.doc.steps[i].transcript) box.appendChild(el("p", "", "\u201c" + STATE.doc.steps[i].transcript + "\u201d"));
    var fc = p.first_change;
    if (fc) {
      box.appendChild(el("p", "say", fc.narration));
      if (fc.explanation) box.appendChild(el("p", "muted", fc.explanation));
      if (fc.test_question) {
        box.appendChild(el("p", "", "Test question: " + fc.test_question));
        var ans = el("button", "secondary", "Show expected answer"); ans.type = "button"; ans.id = "show-answer";
        var ansText = el("p", "muted", fc.expected_answer || ""); ansText.hidden = true; ansText.id = "answer-text";
        ans.onclick = function () { ansText.hidden = !ansText.hidden; };
        box.appendChild(ans); box.appendChild(ansText);
      }
    }
    if (p.source_issue) box.appendChild(el("p", "muted", "The lecturer's recording did not get this idea across, so no student is marked for it."));
    var row = el("div", "row");
    var replay = el("button", "secondary", "Replay this step"); replay.type = "button"; replay.id = "replay";
    replay.onclick = function () { playStep(i).then(function () { return fc ? voice(fc.narration) : null; }); };
    row.appendChild(replay);
    box.appendChild(row);
    var lab = el("label", "", "Challenge this reading"); lab.htmlFor = "challenge-text"; box.appendChild(lab);
    var ta = el("textarea"); ta.id = "challenge-text"; ta.rows = 2; box.appendChild(ta);
    var row2 = el("div", "row");
    var go = el("button", "", "Send challenge"); go.type = "button"; go.id = "challenge-go";
    var out = el("div", "reply"); out.id = "challenge-out"; out.hidden = true;
    go.onclick = function () {
      api("POST", "/api/sessions/" + sid() + "/challenge", { point_id: p.id, message: ta.value }).then(function (r) {
        out.hidden = false; out.textContent = r.reply; return refresh().then(function () { var keep = out.textContent; renderResults(); showDetail(pointOf(p.id), i); var o2 = $("challenge-out"); o2.hidden = false; o2.textContent = keep; return voice(r.reply); });
      }).catch(function (e) { out.hidden = false; out.textContent = e.message; });
    };
    row2.appendChild(go);
    var vsel = el("select"); vsel.id = "verdict-status"; vsel.setAttribute("aria-label", "Group verdict");
    [["survived", "kept"], ["weakened", "weaker"], ["lost", "lost"], ["distorted", "wrong"]].forEach(function (o) { var op = el("option", "", o[1]); op.value = o[0]; vsel.appendChild(op); });
    vsel.value = s.status;
    var vgo = el("button", "secondary", "Group verdict for " + LABELS[i]); vgo.type = "button"; vgo.id = "verdict-go"; vgo.disabled = i === 0;
    vgo.onclick = function () {
      api("POST", "/api/sessions/" + sid() + "/verdict", { point_id: p.id, step: i, status: vsel.value, reason: ta.value }).then(refresh).then(function () { renderResults(); }).catch(actionFailed);
    };
    var vundo = el("button", "secondary", "Undo verdict"); vundo.type = "button"; vundo.id = "verdict-undo"; vundo.hidden = !s.overridden;
    vundo.onclick = function () { api("POST", "/api/sessions/" + sid() + "/verdict/undo", { point_id: p.id, step: i }).then(refresh).then(function () { renderResults(); }).catch(actionFailed); };
    row2.appendChild(vsel); row2.appendChild(vgo); row2.appendChild(vundo);
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SR) {
      var talk = el("button", "secondary", "Speak the challenge"); talk.type = "button"; talk.id = "challenge-talk";
      talk.title = "Chrome sends this speech to Google to turn it into text";
      talk.onclick = function () { var r = new SR(); r.onresult = function (e) { ta.value = e.results[0][0].transcript; }; r.start(); };
      row2.appendChild(talk);
      row2.appendChild(el("span", "muted", "Browser speech recognition may use the browser maker's cloud."));
    }
    var res = el("button", "secondary", "Mark as settled"); res.type = "button"; res.id = "resolve-go";
    res.onclick = function () { api("POST", "/api/sessions/" + sid() + "/resolve", { point_id: p.id }).then(refresh).then(function () { renderResults(); }).catch(actionFailed); };
    row2.appendChild(res);
    box.appendChild(row2); box.appendChild(out);
    d.appendChild(box);
  }

  function actionFailed(e) { say("analyze-msg", e.message, true); }

  function renderPending() {
    var box = $("pending"); box.textContent = "";
    var list = [];
    STATE.doc.challenges.forEach(function (c, idx) { if (c.state === "pending") list.push([c, idx]); });
    if (!list.length) return;
    box.appendChild(el("p", "", "Waiting for the group to confirm:"));
    list.forEach(function (pair) {
      var c = pair[0], idx = pair[1];
      var row = el("div", "finding");
      var pt = STATE.doc.analysis.points.filter(function (p) { return p.id === c.point_id; })[0];
      row.appendChild(el("p", "", (pt ? pt.text : c.point_id) + (c.status ? ": the group thinks " + LABELS[c.step] + " is " + statusText(c.status) : "")));
      row.appendChild(el("p", "muted", c.message));
      var r = el("div", "row");
      var ok = el("button", "", "Apply this verdict"); ok.type = "button"; ok.className = "pending-confirm";
      ok.onclick = function () { api("POST", "/api/sessions/" + sid() + "/challenges/" + idx + "/confirm").then(refresh).then(function () { renderResults(); }).catch(actionFailed); };
      var no = el("button", "secondary", "Dismiss"); no.type = "button"; no.className = "pending-dismiss";
      no.onclick = function () { api("POST", "/api/sessions/" + sid() + "/challenges/" + idx + "/dismiss").then(refresh).then(function () { renderResults(); }).catch(actionFailed); };
      r.appendChild(ok); r.appendChild(no); row.appendChild(r); box.appendChild(row);
    });
  }

  var VOICE = { conv: null, attempt: 0, playing: false, muted: false };

  function pointOf(id) {
    var p = STATE.doc.analysis && STATE.doc.analysis.points.filter(function (x) { return x.id === id; })[0];
    if (!p) throw new Error("There is no key point " + id + ".");
    return p;
  }

  function stepOf(n) {
    n = Number(n);
    if (!(n >= 0 && n < LABELS.length)) throw new Error("There is no step " + n + ".");
    return n;
  }

  function voiceTools() {
    var guard = function (fn) { return function (params) { return Promise.resolve().then(function () { return fn(params || {}); }); }; };
    return {
      get_chain_report: guard(function () { return api("GET", "/api/sessions/" + sid() + "/brief").then(function (r) { return r.brief; }); }),
      play_recording: guard(function (a) {
        var n = stepOf(a.step);
        if (!STATE.doc.steps[n].has_audio) return "There is no recording for " + LABELS[n] + ".";
        VOICE.playing = true;
        if (VOICE.conv) VOICE.conv.setMicMuted(true);
        voiceLog("action", "Playing " + LABELS[n]);
        var done = function () { VOICE.playing = false; if (VOICE.conv) VOICE.conv.setMicMuted(VOICE.muted); };
        return playStep(n).then(function () { done(); return "Played " + LABELS[n] + "."; }, function (e) { done(); throw e; });
      }),
      show_change: guard(function (a) {
        var p = pointOf(a.point_id);
        if (!p.first_change) return p.source_issue ? "The lecturer's recording did not get this idea across." : "No change is marked for this point.";
        showDetail(p, p.first_change.step);
        var f = $("finding"); if (f && f.scrollIntoView) f.scrollIntoView({ block: "center" });
        return "Showing " + p.id + ": first changed at " + LABELS[p.first_change.step] + ", " + statusText(p.first_change.to) + ".";
      }),
      propose_challenge: guard(function (a) {
        pointOf(a.point_id); stepOf(a.step);
        return api("POST", "/api/sessions/" + sid() + "/challenge", { point_id: a.point_id, message: a.reason, source: "voice", step: Number(a.step), status: a.status })
          .then(refresh).then(function () { renderResults(); voiceLog("action", "A challenge is waiting for you on the timeline"); return "Recorded as pending. It changes nothing until the group presses Apply this verdict on screen."; });
      }),
      submit_repair: guard(function (a) {
        return api("POST", "/api/sessions/" + sid() + "/repair", { text: a.explanation }).then(function (r) {
          $("repair-text").value = a.explanation; showRepair(r);
          voiceLog("action", "Repair saved and checked");
          return r.statuses.map(function (s, i) { return STATE.doc.points[i].id + ": " + s.status + (s.missing.length ? ", not heard: " + s.missing.join(", ") : ""); }).join("\n");
        });
      })
    };
  }

  function voiceLog(who, text) {
    var ol = $("voice-log"); var li = el("li", who, (who === "ai" ? "Facilitator: " : who === "you" ? "Group: " : "") + text);
    ol.appendChild(li); ol.scrollTop = ol.scrollHeight;
  }

  function setVoiceUi(state) {
    $("agent").hidden = state !== "idle" || !(STATE.caps.elevenlabs_agent && STATE.doc.consent.elevenlabs);
    $("agent-end").hidden = state === "idle";
    $("agent-mute").hidden = state !== "live";
    $("voice-state").textContent = state === "connecting" ? "Connecting" : state === "live" ? "Connected" : "";
  }

  function endVoice() {
    VOICE.attempt++;
    var c = VOICE.conv; VOICE.conv = null;
    if (c) c.endSession().catch(function () {});
    setVoiceUi("idle");
  }

  function startVoice() {
    var mine = ++VOICE.attempt;
    setVoiceUi("connecting"); $("voice-log").textContent = "";
    api("POST", "/api/sessions/" + sid() + "/agent").then(function (r) {
      return import("/vendor/elevenlabs.js").then(function (mod) {
        if (mine !== VOICE.attempt) return;
        return mod.Conversation.startSession({
          signedUrl: r.signed_url, connectionType: "websocket", dynamicVariables: { session_brief: r.brief }, clientTools: voiceTools(),
          workletPaths: { rawAudioProcessor: "/vendor/worklets/rawAudioProcessor.js", audioConcatProcessor: "/vendor/worklets/audioConcatProcessor.js" },
          libsampleratePath: "/vendor/worklets/libsamplerate.worklet.js",
          onMessage: function (m) { if (mine === VOICE.attempt) voiceLog(m.source === "ai" ? "ai" : "you", m.message); },
          onError: function (m) { if (mine === VOICE.attempt) voiceLog("action", "Problem: " + m); },
          onDisconnect: function () { if (mine === VOICE.attempt) { VOICE.conv = null; setVoiceUi("idle"); voiceLog("action", "Conversation ended"); } }
        }).then(function (conv) {
          if (mine !== VOICE.attempt) { conv.endSession().catch(function () {}); return; }
          VOICE.conv = conv; setVoiceUi("live"); loadEgress();
        });
      });
    }).catch(function (e) {
      if (mine !== VOICE.attempt) return;
      setVoiceUi("idle");
      say("voice-msg", (e && e.name === "NotAllowedError") ? "The microphone is blocked. Allow it from the address bar." : (e && e.message) || "Could not start the conversation.", true);
    });
  }

  function showRepair(r) {
    var out = $("repair-out"); out.textContent = "";
    out.appendChild(el("p", "", r.recovered + " of " + r.total + " key points are back in the explanation."));
    r.statuses.forEach(function (s, i) {
      out.appendChild(el("p", "muted", STATE.doc.points[i].text + ": " + statusText(s.status) + (s.missing.length ? " (not heard: " + s.missing.join(", ") + ")" : "")));
    });
  }

  function resultsSection() {
    $("filter").onchange = function () { renderFindings(); };
    $("debrief").onclick = debriefAll;
    $("repair-play").onclick = debriefAll;
    $("sample-debrief").onclick = function () {
      stopAudio(); fetch("/sample/debrief.wav").then(function (r) { if (!r.ok) throw new Error(); return r.blob(); }).then(playBlob)
        .catch(function () { say("voice-msg", "Could not play the sample debrief.", true); });
    };
    $("analyze").onclick = function () {
      say("analyze-msg", "Comparing...");
      api("POST", "/api/sessions/" + sid() + "/analyze", { engine: $("engine").value }).then(refresh).then(function () {
        say("analyze-msg", ""); renderResults(); loadEgress(); go("reveal");
      }).catch(function (e) { say("analyze-msg", e.message, true); });
    };
    $("agent").onclick = startVoice;
    $("agent-end").onclick = endVoice;
    $("agent-mute").onclick = function () { VOICE.muted = !VOICE.muted; if (VOICE.conv && !VOICE.playing) VOICE.conv.setMicMuted(VOICE.muted); $("agent-mute").textContent = VOICE.muted ? "Unmute" : "Mute"; };
  }

  function repairSection() {
    $("repair-go").onclick = function () {
      api("POST", "/api/sessions/" + sid() + "/repair", { text: $("repair-text").value }).then(showRepair).catch(function (e) { $("repair-out").textContent = e.message; });
    };
  }

  function loadEgress() {
    api("GET", "/api/sessions/" + sid() + "/egress").then(function (r) {
      var box = $("egress"); box.textContent = "";
      if (!r.egress.length) { box.appendChild(el("p", "muted", "Nothing has left this laptop.")); return; }
      box.appendChild(el("p", "", "Sent to cloud services:"));
      r.egress.forEach(function (e) {
        box.appendChild(el("p", "muted", new Date(e.ts * 1000).toLocaleTimeString() + " " + e.service + ": " + e.purpose + " (" + e.bytes + " bytes)"));
      });
    });
  }

  function dataSection() {
    $("report").onclick = function () {
      api("GET", "/api/sessions/" + sid() + "/report").then(function (r) {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([JSON.stringify(r, null, 2)], { type: "application/json" }));
        a.download = "whisper-chain-report.json"; a.click();
      });
    };
    $("wipe").onclick = function () {
      if (!window.confirm("Delete this chain, its recordings and its log?")) return;
      var url = "/api/sessions/" + sid(), held = STATE.doc.private ? hostKeys() : [];
      function gone() { window.location.reload(); }
      function failed(e) { say("wipe-msg", e.message, true); }
      function askForKey() {
        var typed = window.prompt("This chain belongs to a room. Paste the room's host key to delete it and its room. For a room made by an older version, type the host's name.");
        if (!typed) return;
        var key = typed.trim();
        say("wipe-msg", "");
        // a key goes in a header so that it never appears in an address
        var isKey = /^[A-Za-z0-9_-]{24}$/.test(key);
        api("DELETE", isKey ? url : url + "?host=" + encodeURIComponent(key), undefined, undefined, isKey ? { "X-Host-Key": key } : {}).then(gone).catch(failed);
      }
      say("wipe-msg", "");
      if (!STATE.doc.private) { api("DELETE", url).then(gone).catch(failed); return; }
      if (!held.length) { askForKey(); return; }
      api("DELETE", url, undefined, undefined, { "X-Host-Key": held.join(",") }).then(gone).catch(function (e) { failed(e); if (/host key/.test(e.message)) askForKey(); });
    };
  }

  function hostKeys() {
    try { return [].concat(JSON.parse(localStorage.getItem("wc-host-keys")) || []); } catch (e) { return []; }
  }

  sampleSection(); askSection(); setupSection(); consentSection(); resultsSection(); repairSection(); dataSection(); focusMode();
  $("live-check").onclick = runLiveCheck;
  api("GET", "/api/config").then(function (c) { STATE.caps = c; showCaps(); });
  STATE.voiceTools = function () { return voiceTools(); };
  STATE.audio = function () { return PLAYER; };
  STATE.enter = enterSession;
  window.__wc = STATE;
})();
