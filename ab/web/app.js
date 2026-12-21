/* A oder B – Oberfläche. Keine externen Ressourcen. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const wenigBewegung = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SCHRITT_MS = wenigBewegung ? 0 : 280;
  const NACHLADEN_AB = 6;   // im gemischten Lauf: nachladen, wenn weniger als so viele Paare übrig sind
  const STAPEL = 20;        // Paare pro Nachladen im gemischten Lauf

  const el = {
    stand: $("stand"), hinweis: $("startHinweis"), infoClip: $("infoClip"), infoSatz: $("infoSatz"), infoGemischt: $("infoGemischt"),
    start: $("szeneStart"), spiel: $("szeneSpiel"), ende: $("szeneEnde"),
    fortschritt: $("fortschritt"),
    buehneClip: $("buehneClip"), buehneSatz: $("buehneSatz"),
    karteA: $("karteA"), karteB: $("karteB"), videoA: $("videoA"), videoB: $("videoB"),
    videoS: $("videoS"), textA: $("textA"), textB: $("textB"), satzA: $("satzA"), satzB: $("satzB"),
    meldung: $("meldung"), ansage: $("ansage"),
    zahlen: $("zahlen"), lieblinge: $("lieblinge"), endeText: $("endeText"),
    bedienung: $("kopfBedienung"), tonSchalter: $("tonSchalter"), tonText: $("tonText"),
    pauseKnopf: $("pauseKnopf"), pauseText: $("pauseText"), schleier: $("pauseSchleier"), tonFrei: $("tonFreigabe"),
    ohneA: el_ohne("karteA"), ohneB: el_ohne("karteB"), ohneS: $("ohneTonS"),
  };
  function el_ohne(karte) { return $(karte).querySelector(".ohne-ton"); }

  let gemerkt = "an";
  try { gemerkt = localStorage.getItem("ab-ton") || "an"; } catch (_) { /* egal */ }

  const z = {
    start: "clip",          // gewählte Startart: clip, satz oder gemischt
    modus: "clip",          // Art des gerade gezeigten Paars: clip oder satz
    laenge: 30, paare: [], i: 0, historie: [], t0: 0, gesperrt: true,
    laeuft: false, status: { clip: 0, satz: 0, clips: 0 }, vorlader: [],
    ton: {},                // Clip-ID -> hat Tonspur
    tonAn: gemerkt !== "aus", blockiert: false,
    aktiv: null,            // im Clip-Modus: das Video, das gerade an der Reihe ist
    pause: false, pauseStart: 0,
    keys: new Set(), ladend: false, leer: false, zaehler: 0, zeiger: "mouse",
  };

  /* ---------- Hilfen ---------- */
  async function api(pfad, daten) {
    const opt = daten ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten) } : {};
    const r = await fetch(pfad, opt);
    if (!r.ok) throw new Error("Serverfehler " + r.status);
    return r.json();
  }
  function melde(text, ms = 3500) {
    el.meldung.textContent = text;
    el.meldung.hidden = false;
    clearTimeout(melde.t);
    melde.t = setTimeout(() => { el.meldung.hidden = true; }, ms);
  }
  const clipUrl = (id) => "/clips/" + encodeURIComponent(id) + ".mp4";
  const alleVideos = () => [el.videoA, el.videoB, el.videoS];
  function zeigeSzene(name) {
    document.body.dataset.szene = name;
    el.start.hidden = name !== "start";
    el.spiel.hidden = name !== "spiel";
    el.ende.hidden = name !== "ende";
    el.bedienung.hidden = name !== "spiel";
    if (name !== "spiel") {
      alleVideos().forEach(stopp);
      setzePause(false, true);
      el.tonFrei.hidden = true;
      z.aktiv = null;
    }
  }
  function stopp(v) { try { v.pause(); v.removeAttribute("src"); v.load(); } catch (_) { /* egal */ } }
  function zweistellig(n) { return String(n).padStart(2, "0"); }

  /* ---------- Ton ---------- */
  function zeichneTon() {
    el.tonSchalter.setAttribute("aria-pressed", String(!z.tonAn));
    el.tonText.textContent = z.tonAn ? "Ton an" : "Ton aus";
  }
  function tonUmschalten() {
    z.tonAn = !z.tonAn;
    try { localStorage.setItem("ab-ton", z.tonAn ? "an" : "aus"); } catch (_) { /* egal */ }
    z.blockiert = false;
    el.tonFrei.hidden = true;
    zeichneTon();
    alleVideos().forEach((v) => { v.muted = !z.tonAn; });
    // Nach einer Nutzeraktion darf der Browser Ton erlauben: laufendes Video nochmal anstoßen.
    if (z.tonAn && z.laeuft && !z.pause) aktivesAbspielen();
    el.ansage.textContent = z.tonAn ? "Ton an" : "Ton aus";
  }
  function aktivesAbspielen() {
    const v = z.modus === "satz" ? el.videoS : z.aktiv;
    if (v && v.paused && !v.ended) abspielen(v);
  }
  // Spielt ab; lehnt der Browser Ton ab, läuft das Video stumm weiter und der Knopf "Ton einschalten" erscheint.
  function abspielen(v) {
    v.muted = !z.tonAn || z.blockiert;
    const p = v.play();
    if (!p || !p.catch) return;
    p.catch((fehler) => {
      if (fehler && fehler.name === "NotAllowedError" && !v.muted) {
        z.blockiert = true;
        v.muted = true;
        el.tonFrei.hidden = false;
        v.play().catch(() => {});
      }
    });
  }
  function tonFreigeben() {
    z.blockiert = false;
    el.tonFrei.hidden = true;
    if (!z.tonAn) { tonUmschalten(); return; }
    const v = z.modus === "satz" ? el.videoS : z.aktiv;
    if (v) { v.muted = false; if (v.paused && !z.pause) abspielen(v); }
  }
  function zeichneOhneTon(item) {
    const hat = (id) => z.ton[id] !== false;
    if (item.modus === "clip") {
      el.ohneA.hidden = hat(item.a);
      el.ohneB.hidden = hat(item.b);
    } else {
      el.ohneS.hidden = hat(item.clip);
    }
  }

  /* ---------- Pause ---------- */
  function setzePause(an, still) {
    if (an === z.pause) return;
    z.pause = an;
    el.schleier.classList.toggle("an", an);
    el.schleier.setAttribute("aria-hidden", String(!an));
    el.pauseKnopf.setAttribute("aria-pressed", String(an));
    el.pauseText.textContent = an ? "Weiter" : "Pause";
    if (an) {
      z.pauseStart = performance.now();
      alleVideos().forEach((v) => { try { v.pause(); } catch (_) { /* egal */ } });
    } else {
      z.t0 += performance.now() - z.pauseStart;   // Pausenzeit zählt nicht
      if (!still && z.laeuft) {
        if (z.modus === "satz") abspielen(el.videoS);
        else abspielen(z.aktiv || el.videoA);
      }
    }
    if (!still) el.ansage.textContent = an ? "Pause. Leertaste zum Weitermachen." : "Weiter";
  }
  function pauseUmschalten() {
    if (!z.laeuft || document.body.dataset.szene !== "spiel") return;
    setzePause(!z.pause);
  }

  /* ---------- Start ---------- */
  async function startLaden() {
    zeigeSzene("start");
    z.laeuft = false;
    try {
      const s = await api("/api/status");
      z.status = s;
      el.infoClip.textContent = s.clips + " Clips · " + s.clip + " Entscheidungen";
      el.infoSatz.textContent = s.satz + " Entscheidungen";
      el.infoGemischt.textContent = "Clips und Sätze im Wechsel · ohne festes Ende";
      el.stand.innerHTML = "<b>" + s.clip + "</b> Entscheidungen" + (s.modell ? " · Modell da" : "");
      el.hinweis.textContent = "";
    } catch (e) {
      el.hinweis.textContent = "Der Server antwortet nicht. Läuft „python ab\\server.py“?";
    }
  }

  // Einheitliche Paar-Form: {modus:"clip", a, b} oder {modus:"satz", clip, links, rechts}
  function ausClip(p) {
    return { modus: "clip", a: p[0], b: p[1], key: "c|" + [p[0], p[1]].sort().join("|") };
  }
  // Satz-Paare: Seiten zufällig vertauschen, damit die Position nichts verrät.
  function ausSatz(s) {
    const l = { text: s.a, quelle: s.quelle_a || "a" };
    const r = { text: s.b, quelle: s.quelle_b || "b" };
    const tausch = Math.random() < 0.5;
    return { modus: "satz", clip: s.clip, links: tausch ? r : l, rechts: tausch ? l : r,
             key: "s|" + s.clip + "|" + [l.quelle, r.quelle].sort().join("|") };
  }

  async function rundeStarten(art) {
    z.start = art;
    el.hinweis.textContent = "";
    let items = [];
    z.ton = {};
    z.keys = new Set();
    z.leer = false;
    z.ladend = false;
    z.zaehler = 0;
    try {
      const antwort = await api("/api/runde?modus=" + art + "&n=" + (art === "gemischt" ? STAPEL : z.laenge));
      Object.assign(z.ton, antwort.ton || {});
      if (art === "gemischt") items = antwort.runden.map((r) => (r.modus === "satz" ? ausSatz(r.satz) : ausClip(r.paar)));
      else if (art === "satz") items = antwort.paare.map(ausSatz);
      else items = antwort.paare.map(ausClip);
    } catch (e) {
      el.hinweis.textContent = "Der Server antwortet nicht.";
      return;
    }
    if (!items.length) {
      el.hinweis.textContent = art === "satz"
        ? "Noch keine Sätze da. Lege ab\\saetze.json an (Vorlage: ab\\saetze.beispiel.json), dann geht es hier weiter."
        : art === "gemischt"
          ? "Nichts Neues mehr da: alle Satz-Paare sind entschieden und alle Clip-Paare gezeigt."
          : "Zu wenig Clips. Erst: python ab\\clips_schneiden.py <Video-Ordner>";
      return;
    }
    items.forEach((it) => z.keys.add(it.key));
    z.paare = items;
    z.i = 0;
    z.historie = [];
    z.laeuft = true;
    el.fortschritt.hidden = art === "gemischt";
    baueFortschritt();
    zeigeSzene("spiel");
    zeige();
  }

  // Gemischter Lauf: neue Paare anhängen, bis nichts Neues mehr kommt.
  async function nachladen() {
    if (z.start !== "gemischt" || z.ladend || z.leer) return;
    z.ladend = true;
    try {
      const a = await api("/api/runde?modus=gemischt&n=" + STAPEL);
      Object.assign(z.ton, a.ton || {});
      let neu = 0;
      a.runden.forEach((r) => {
        const it = r.modus === "satz" ? ausSatz(r.satz) : ausClip(r.paar);
        if (z.keys.has(it.key)) return;
        z.keys.add(it.key);
        z.paare.push(it);
        neu++;
      });
      if (!neu) z.leer = true;
    } catch (e) {
      melde("Nachladen hat nicht geklappt.", 4000);
      z.leer = true;
    } finally {
      z.ladend = false;
    }
  }

  /* ---------- Fortschritt ---------- */
  function baueFortschritt() {
    el.fortschritt.textContent = "";
    if (z.start === "gemischt") return;
    z.paare.forEach(() => el.fortschritt.appendChild(document.createElement("i")));
    el.fortschritt.setAttribute("aria-valuemax", String(z.paare.length));
  }
  function zeichneFortschritt() {
    if (z.start === "gemischt") {
      el.stand.innerHTML = "<b>" + z.zaehler + "</b> entschieden";
      return;
    }
    [...el.fortschritt.children].forEach((k, n) => {
      k.className = n < z.i ? "fertig" : n === z.i ? "jetzt" : "";
    });
    el.fortschritt.setAttribute("aria-valuenow", String(z.i));
    el.stand.innerHTML = "<b>" + zweistellig(Math.min(z.i + 1, z.paare.length)) + "</b> / " + zweistellig(z.paare.length);
  }

  /* ---------- Paar zeigen ---------- */
  function vorladen(naechste) {
    z.vorlader = [];
    if (!naechste) return;
    const ids = naechste.modus === "clip" ? [naechste.a, naechste.b] : [naechste.clip];
    ids.forEach((id) => {
      const v = document.createElement("video");
      v.preload = "auto"; v.muted = true; v.src = clipUrl(id);
      z.vorlader.push(v);
    });
  }

  // Wartet, bis alle Videos Daten haben, und ruft dann "los".
  function startGemeinsam(videos, los) {
    z.gesperrt = true;
    let fertig = false;
    const dann = () => {
      if (fertig) return;
      fertig = true;
      if (z.pause) {
        z.t0 = z.pauseStart;      // Pause läuft schon: Messung beginnt erst beim Weitermachen
        z.gesperrt = false;
        return;
      }
      z.t0 = performance.now();
      z.gesperrt = false;
      los();
    };
    let offen = videos.length;
    videos.forEach((v) => {
      if (v.readyState >= 2) { offen--; return; }
      v.addEventListener("loadeddata", () => { if (--offen <= 0) dann(); }, { once: true });
    });
    if (offen <= 0) dann();
    setTimeout(dann, 2500); // Notausgang, falls ein Clip nicht lädt
  }

  // Clip gegen Clip: A und B spielen abwechselnd, jeweils einmal ganz durch.
  function ruhen() {
    el.karteA.classList.toggle("ruht", z.aktiv !== el.videoA);
    el.karteB.classList.toggle("ruht", z.aktiv !== el.videoB);
  }
  function spiele(v) {
    if (z.modus !== "clip" || !z.laeuft || z.gesperrt || z.pause) return;
    if (z.aktiv === v && !v.paused && !v.ended) return;
    const w = v === el.videoA ? el.videoB : el.videoA;
    z.aktiv = v;
    try { w.pause(); w.currentTime = 0; } catch (_) { /* egal */ }
    try { v.currentTime = 0; } catch (_) { /* egal */ }
    abspielen(v);
    ruhen();
  }
  function reihum(v) {
    return () => {
      if (z.modus !== "clip" || !z.laeuft || z.pause || z.aktiv !== v) return;
      spiele(v === el.videoA ? el.videoB : el.videoA);
    };
  }
  el.videoA.addEventListener("ended", reihum(el.videoA));
  el.videoB.addEventListener("ended", reihum(el.videoB));

  function zeige() {
    const p = z.paare[z.i];
    z.modus = p.modus;
    zeichneFortschritt();
    [el.karteA, el.karteB, el.textA, el.textB].forEach((k) => k.classList.remove("gewaehlt", "verworfen", "egal", "ruht"));
    el.buehneClip.hidden = p.modus !== "clip";
    el.buehneSatz.hidden = p.modus !== "satz";
    el.ohneA.hidden = el.ohneB.hidden = el.ohneS.hidden = true;
    zeichneOhneTon(p);
    alleVideos().forEach((v) => { v.muted = !z.tonAn || z.blockiert; });
    z.aktiv = null;
    if (p.modus === "clip") {
      [el.videoB, el.videoS].forEach(stopp);
      el.videoA.loop = el.videoB.loop = false;
      el.videoA.src = clipUrl(p.a);
      el.videoB.src = clipUrl(p.b);
      el.karteA.setAttribute("aria-label", "Linker Clip gewinnt");
      el.karteB.setAttribute("aria-label", "Rechter Clip gewinnt");
      el.karteB.classList.add("ruht");
      startGemeinsam([el.videoA, el.videoB], () => {
        z.aktiv = el.videoA;
        try { el.videoA.currentTime = 0; el.videoB.currentTime = 0; } catch (_) { /* egal */ }
        abspielen(el.videoA);
        ruhen();
      });
      el.buehneClip.classList.remove("neu"); void el.buehneClip.offsetWidth; el.buehneClip.classList.add("neu");
    } else {
      [el.videoA, el.videoB].forEach(stopp);
      el.videoS.loop = true;
      el.videoS.src = clipUrl(p.clip);
      el.satzA.textContent = p.links.text;
      el.satzB.textContent = p.rechts.text;
      startGemeinsam([el.videoS], () => {
        try { el.videoS.currentTime = 0; } catch (_) { /* egal */ }
        abspielen(el.videoS);
      });
      el.buehneSatz.classList.remove("neu"); void el.buehneSatz.offsetWidth; el.buehneSatz.classList.add("neu");
    }
    vorladen(z.paare[z.i + 1]);
    if (z.start === "gemischt" && z.paare.length - z.i < NACHLADEN_AB) nachladen();
  }

  /* ---------- Entscheiden ---------- */
  function paarKennung(p) {
    if (p.modus === "clip") return { a: p.a, b: p.b };
    return { a: p.clip + "#" + (p.links.quelle || "a"), b: p.clip + "#" + (p.rechts.quelle || "b") };
  }

  function waehle(wahl) {
    if (!z.laeuft || z.gesperrt || z.pause) return;
    z.gesperrt = true;
    const p = z.paare[z.i];
    const k = paarKennung(p);
    const daten = { modus: p.modus, a: k.a, b: k.b, wahl, antwortzeit_ms: Math.round(performance.now() - z.t0) };
    if (p.modus === "satz") {
      daten.clip = p.clip; daten.text_a = p.links.text; daten.text_b = p.rechts.text;
    }
    if (z.start === "gemischt") daten.lauf = "gemischt";
    api("/api/entscheidung", daten).catch(() => melde("Speichern hat nicht geklappt. Läuft der Server noch?", 6000));
    z.historie.push({ paar: z.i, daten });
    z.zaehler += 1;
    if (z.start === "gemischt") zeichneFortschritt();
    alleVideos().forEach((v) => { try { v.pause(); } catch (_) { /* egal */ } });

    const karten = p.modus === "clip" ? [el.karteA, el.karteB] : [el.textA, el.textB];
    karten.forEach((c) => c.classList.remove("ruht"));
    if (wahl === "a") { karten[0].classList.add("gewaehlt"); karten[1].classList.add("verworfen"); }
    else if (wahl === "b") { karten[1].classList.add("gewaehlt"); karten[0].classList.add("verworfen"); }
    else { karten.forEach((c) => c.classList.add("egal")); }
    el.ansage.textContent = wahl === "a" ? "Links gewählt" : wahl === "b" ? "Rechts gewählt" : "Beide egal";

    setTimeout(async () => {
      z.i += 1;
      if (z.i >= z.paare.length && z.start === "gemischt") {
        await nachladen();
        if (!z.laeuft) return;
      }
      if (z.i >= z.paare.length) rundeEnde(); else zeige();
    }, SCHRITT_MS);
  }

  function zurueck() {
    if (!z.laeuft || z.pause) return;
    if (!z.historie.length) { melde("Nichts zum Zurücknehmen."); return; }
    const letzte = z.historie.pop();
    z.zaehler = Math.max(0, z.zaehler - 1);
    api("/api/zurueck", {
      modus: letzte.daten.modus, a: letzte.daten.a, b: letzte.daten.b, wahl: letzte.daten.wahl,
    }).catch(() => melde("Zurücknehmen konnte nicht gespeichert werden.", 6000));
    z.i = letzte.paar;
    if (document.body.dataset.szene !== "spiel") zeigeSzene("spiel");
    zeige();
    el.ansage.textContent = "Letzte Entscheidung zurückgenommen";
  }

  /* ---------- Ende ---------- */
  function rundeEnde() {
    z.laeuft = false;
    const h = z.historie.map((x) => x.daten);
    const a = h.filter((d) => d.wahl === "a").length;
    const b = h.filter((d) => d.wahl === "b").length;
    const egal = h.filter((d) => d.wahl === "egal").length;
    const mittel = h.length ? Math.round(h.reduce((s, d) => s + d.antwortzeit_ms, 0) / h.length) / 1000 : 0;
    const zahl = (wert, name, knall) =>
      '<div class="' + (knall ? "knall" : "") + '"><dd>' + wert + "</dd><dt>" + name + "</dt></div>";
    el.zahlen.innerHTML =
      zahl(h.length - egal, "klare Entscheidungen", true) + zahl(egal, "beide egal") +
      zahl(mittel.toFixed(1).replace(".", ",") + " s", "im Mittel pro Paar");

    // Clips, die in dieser Runde am häufigsten gewonnen haben
    el.lieblinge.textContent = "";
    const siege = {};
    h.filter((d) => d.modus === "clip").forEach((d) => {
      if (d.wahl === "a") siege[d.a] = (siege[d.a] || 0) + 1;
      if (d.wahl === "b") siege[d.b] = (siege[d.b] || 0) + 1;
    });
    Object.entries(siege).sort((x, y) => y[1] - x[1]).slice(0, 3).forEach(([id, n]) => {
      const f = document.createElement("figure");
      const v = document.createElement("video");
      v.muted = true; v.loop = true; v.autoplay = true; v.playsInline = true; v.src = clipUrl(id);
      v.setAttribute("aria-label", "Clip " + id);
      const c = document.createElement("figcaption");
      c.textContent = n + "× gewählt";
      f.append(v, c);
      el.lieblinge.appendChild(f);
      v.play().catch(() => {});
    });
    api("/api/status").then((s) => {
      z.status = s;
      const noch = Math.max(0, 40 - s.clip);
      el.endeText.textContent = z.start === "clip" || z.start === "gemischt"
        ? (z.start === "gemischt" ? "Nichts Neues mehr da. " : "") +
          (noch > 0
            ? "Insgesamt " + s.clip + " Clip-Entscheidungen. Für ein erstes Modell fehlen noch etwa " + noch + "."
            : "Insgesamt " + s.clip + " Clip-Entscheidungen. Genug zum Trainieren: python ab\\geschmack.py trainieren")
        : "Alles ist in ab\\entscheidungen.jsonl gespeichert.";
    }).catch(() => { el.endeText.textContent = ""; });
    zeigeSzene("ende");
    el.stand.innerHTML = "<b>fertig</b>";
    $("nochmal").focus();
  }

  /* ---------- Bedienung ---------- */
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const szene = document.body.dataset.szene;
    if (e.key === "Escape" && szene !== "start") { startLaden(); return; }
    if (szene !== "spiel") return;
    if (e.code === "Space" || e.key === " ") {
      // Leertaste gehört der Pause, auch wenn gerade ein Knopf den Fokus hat.
      e.preventDefault();
      if (e.repeat) return;
      if (document.activeElement && document.activeElement.blur && document.activeElement !== document.body) document.activeElement.blur();
      pauseUmschalten();
      return;
    }
    if (e.key === "m" || e.key === "M") {
      e.preventDefault();
      if (!e.repeat) tonUmschalten();
      return;
    }
    let tat = null;
    if (e.key === "ArrowLeft") tat = "a";
    else if (e.key === "ArrowRight") tat = "b";
    else if (e.key === "ArrowDown") tat = "egal";
    else if (e.key === "Backspace") tat = "zurueck";
    if (!tat) return;
    e.preventDefault();
    if (e.repeat) return;
    blitze(tat);
    if (tat === "zurueck") zurueck(); else waehle(tat);
  });
  // Manche Browser lösen den Klick auf einem Knopf erst beim Loslassen der Leertaste aus.
  document.addEventListener("keyup", (e) => {
    if ((e.code === "Space" || e.key === " ") && document.body.dataset.szene === "spiel") e.preventDefault();
  });

  function blitze(tat) {
    const t = document.querySelector('.taste[data-aktion="' + tat + '"]');
    if (!t) return;
    t.classList.add("druck");
    setTimeout(() => t.classList.remove("druck"), 160);
  }

  document.querySelectorAll(".taste").forEach((t) => t.addEventListener("click", () => {
    const tat = t.dataset.aktion;
    if (tat === "zurueck") zurueck(); else waehle(tat);
    t.blur();
  }));
  document.addEventListener("pointerdown", (e) => { z.zeiger = e.pointerType || "mouse"; }, true);
  [[el.karteA, el.videoA, "a"], [el.karteB, el.videoB, "b"]].forEach(([karte, video, wahl]) => {
    // Maus drüber oder Tastaturfokus: dieser Clip spielt sofort.
    karte.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") spiele(video); });
    karte.addEventListener("focus", () => { if (karte.matches(":focus-visible")) spiele(video); });
    karte.addEventListener("click", () => {
      // Auf dem Handy: erster Tipp startet den Clip, der Tipp auf den laufenden wählt ihn.
      if (z.zeiger === "touch" && z.aktiv !== video && !z.pause && !z.gesperrt) { spiele(video); return; }
      waehle(wahl); karte.blur();
    });
  });
  el.textA.addEventListener("click", () => { waehle("a"); el.textA.blur(); });
  el.textB.addEventListener("click", () => { waehle("b"); el.textB.blur(); });
  el.tonSchalter.addEventListener("click", () => { tonUmschalten(); el.tonSchalter.blur(); });
  el.pauseKnopf.addEventListener("click", () => { pauseUmschalten(); el.pauseKnopf.blur(); });
  el.tonFrei.addEventListener("click", () => { tonFreigeben(); el.tonFrei.blur(); });
  document.querySelectorAll(".modus").forEach((m) => m.addEventListener("click", () => rundeStarten(m.dataset.modus)));
  document.querySelectorAll(".laenge button").forEach((b) => b.addEventListener("click", () => {
    z.laenge = parseInt(b.dataset.n, 10);
    document.querySelectorAll(".laenge button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  }));
  $("zumStart").addEventListener("click", startLaden);
  $("zumStart2").addEventListener("click", startLaden);
  $("nochmal").addEventListener("click", () => rundeStarten(z.start));

  window.__ab = { z }; // zum Prüfen von Hand

  zeichneTon();
  startLaden();
})();
