/* scrapeflow web app: plain JavaScript, no build step. Data from the pages is always added as text, never as HTML. */
"use strict";

(function () {
  // ---------------------------------------------------------------- translations
  const T = {
    en: {
      "loading": "Loading…",
      "nav.home": "Dashboard", "nav.new": "New job", "nav.settings": "Settings",
      "home.title": "Your scraping jobs",
      "home.empty": "No job yet. A job says which pages to visit and what to collect from them.",
      "home.create": "Create a job",
      "home.recent": "Latest runs",
      "home.norun": "No run yet.",
      "sched.title": "Scheduler",
      "sched.on": "Running: each job starts at its scheduled time while this page's server is open.",
      "sched.off": "Stopped: jobs only run when you start them.",
      "sched.start": "Start the scheduler", "sched.stop": "Stop the scheduler",
      "sched.next": "Next runs",
      "sched.none": "No enabled job has a schedule yet.",
      "job.type.list": "Listing", "job.type.crawl": "Site pages", "job.type.feed": "News feeds",
      "job.lastrun": "Last run", "job.nextrun": "Next run", "job.schedule": "Schedule", "job.never": "never",
      "job.manual": "only when started", "job.disabled": "disabled",
      "job.run": "Run now", "job.edit": "Edit", "job.results": "Results", "job.running": "running",
      "job.started": "Job {name} started.", "job.finished": "Job {name} finished: {status}.",
      "status.ok": "ok", "status.partial": "partial", "status.failed": "failed", "status.running": "running",
      "detail.items": "Records", "detail.new": "New", "detail.changed": "Changed", "detail.pages": "Pages", "detail.duration": "Duration",
      "detail.tab.results": "Results", "detail.tab.changes": "Changes", "detail.tab.files": "Files", "detail.tab.history": "History",
      "detail.search": "Search the records", "detail.scope.last": "Last run", "detail.scope.all": "Every record ever seen",
      "detail.norecords": "No record. Run the job to collect some.",
      "detail.nochanges": "No change recorded yet.",
      "detail.nofiles": "No file yet. Files appear after a run.",
      "detail.export": "Make a file from the last run:",
      "detail.open": "Open", "detail.download": "Download",
      "detail.live": "Live log",
      "detail.problems": "Problems during the last run",
      "detail.skipped": "Notes",
      "detail.prev": "Previous", "detail.next": "Next", "detail.of": "{a}–{b} of {n}",
      "change.new": "new", "change.changed": "{field} changed",
      "hist.when": "Started", "hist.status": "Status", "hist.items": "Records", "hist.new": "New", "hist.chg": "Changed", "hist.pages": "Pages", "hist.err": "Errors", "hist.job": "Job",
      "form.new": "New job", "form.edit": "Edit {name}",
      "form.template": "Start from an example",
      "form.tpl.list": "Products on a listing page", "form.tpl.crawl": "Pages about a subject", "form.tpl.feed": "News from RSS feeds",
      "form.s1": "1. Where to look", "form.s2": "2. What to collect", "form.s3": "3. When, and in which format",
      "form.name": "Name", "form.name.hint": "Letters, digits and _, starting with a letter. It also names the SQL table.",
      "form.description": "Description", "form.description.hint": "Shown at the top of the report.",
      "form.type": "Kind of job",
      "form.type.list": "Records on listing pages: products, offers, ads, articles. Follows the “next page” links.",
      "form.type.crawl": "Follows the links of a site and keeps the pages that mention your keywords, or its product pages.",
      "form.type.feed": "Reads RSS or Atom feeds and keeps the entries about your subjects.",
      "form.urls": "Start addresses", "form.urls.hint": "One address per line, starting with http:// or https://.",
      "form.item": "One record", "form.item.hint": "CSS selector of the block that holds one record, for example article.product_pod",
      "form.next": "“Next page” link", "form.next.hint": "CSS selector of the link to the next page (optional), for example li.next a",
      "form.fields": "Fields", "form.fields.hint": "What to read inside each record. Leave the selector empty to read the record itself.",
      "form.fields.crawl": "Extra fields read from each kept page (optional).",
      "form.f.name": "Name", "form.f.selector": "CSS selector", "form.f.attr": "Attribute", "form.f.type": "Type", "form.f.regex": "Regex", "form.f.all": "All", "form.f.required": "Required",
      "form.f.add": "Add a field", "form.f.remove": "Remove",
      "form.key": "Field that identifies a record", "form.key.hint": "Used to notice new records and changes between runs, usually the URL.", "form.key.none": "(every field)",
      "form.keywords": "Keywords", "form.keywords.hint": "Keep only what mentions these words. Separate them with commas.",
      "form.match": "Keep a record when it mentions", "form.match.any": "at least one keyword", "form.match.all": "every keyword",
      "form.depth": "How many links deep", "form.follow": "Links to follow (CSS selector)", "form.follow.hint": "Empty: every link.",
      "form.allow": "Only follow addresses matching", "form.deny": "Never follow addresses matching", "form.regex.hint": "Regular expressions, one per line.",
      "form.samedomain": "Stay on the sites of the start addresses", "form.products": "Read product data (schema.org) on each page", "form.productsonly": "Keep only product pages",
      "form.schedule": "Run automatically",
      "sch.none": "No, only when I start it", "sch.hourly": "Every hour", "sch.daily": "Every day at", "sch.weekdays": "Monday to Friday at", "sch.weekly": "Every week on", "sch.custom": "Custom (cron expression)",
      "sch.at": "at", "sch.cron.hint": "minute hour day month weekday, for example */30 7-22 * * *",
      "sch.next": "Next runs: {list}",
      "days": "Sunday,Monday,Tuesday,Wednesday,Thursday,Friday,Saturday",
      "form.outputs": "Files to write after each run",
      "out.html": "HTML report", "out.markdown": "Markdown report", "out.csv": "CSV (Excel)", "out.json": "JSON", "out.sql": "SQL script", "out.sqlite": "SQLite database",
      "form.dialect": "SQL for", "form.maxpages": "Page limit per run", "form.maxpages.hint": "Empty: the limit in the settings.",
      "form.enabled": "Enabled (the scheduler and “run all” use it)",
      "form.test": "Test on the first page", "form.testing": "Testing…", "form.save": "Save", "form.cancel": "Cancel", "form.delete": "Delete this job",
      "form.saved": "Job {name} saved.", "form.deleted": "Job {name} deleted.",
      "form.confirmdelete": "Delete the job {name}? Its past results stay in the database.",
      "prev.title": "Test result", "prev.summary": "{count} record(s) found on {pages} page(s) in {seconds} s. Nothing was saved.",
      "prev.none": "Nothing found. Check the selectors: the page may build its content with JavaScript, which scrapeflow does not run.",
      "set.title": "Settings", "set.ua": "User agent", "set.ua.hint": "Say who you are, with a way to contact you, so site owners can reach you instead of blocking you.",
      "set.delay": "Seconds between two pages of a site", "set.delay.hint": "At least 0.5. A longer delay asked by the site's robots.txt wins.",
      "set.timeout": "Timeout (seconds)", "set.retries": "Retries", "set.maxpages": "Page limit per job and per run",
      "set.timezone": "Time zone of the schedules", "set.timezone.hint": "For example Indian/Antananarivo or Europe/Paris. Empty: this computer's.",
      "set.database": "Database file", "set.output": "Folder for reports and files", "set.paths.hint": "Relative to the project file.",
      "set.saved": "Settings saved.",
      "robots.title": "May I collect this page?", "robots.hint": "Checks the site's robots.txt for your user agent.", "robots.check": "Check",
      "robots.yes": "Allowed, with at least {delay} s between two pages.", "robots.no": "Not allowed by the site's robots.txt. scrapeflow will skip this page.",
      "problem": "The project file has a problem: {msg}",
      "err.network": "The scrapeflow server does not answer. Is it still running?",
      "unsaved": "You have changes that are not saved. Leave this page?",
      "notfound": "This page does not exist."
    },
    fr: {
      "loading": "Chargement…",
      "nav.home": "Tableau de bord", "nav.new": "Nouvelle collecte", "nav.settings": "Réglages",
      "home.title": "Tes collectes",
      "home.empty": "Aucune collecte pour l'instant. Une collecte dit quelles pages visiter et quoi y récupérer.",
      "home.create": "Créer une collecte",
      "home.recent": "Dernières exécutions",
      "home.norun": "Aucune exécution pour l'instant.",
      "sched.title": "Planificateur",
      "sched.on": "En marche : chaque collecte démarre à son heure tant que ce serveur est ouvert.",
      "sched.off": "Arrêté : les collectes ne tournent que quand tu les lances.",
      "sched.start": "Démarrer le planificateur", "sched.stop": "Arrêter le planificateur",
      "sched.next": "Prochaines exécutions",
      "sched.none": "Aucune collecte active n'a encore d'horaire.",
      "job.type.list": "Liste", "job.type.crawl": "Pages d'un site", "job.type.feed": "Flux d'actualités",
      "job.lastrun": "Dernière fois", "job.nextrun": "Prochaine fois", "job.schedule": "Horaire", "job.never": "jamais",
      "job.manual": "seulement à la main", "job.disabled": "désactivée",
      "job.run": "Lancer", "job.edit": "Modifier", "job.results": "Résultats", "job.running": "en cours",
      "job.started": "Collecte {name} lancée.", "job.finished": "Collecte {name} terminée : {status}.",
      "status.ok": "réussie", "status.partial": "partielle", "status.failed": "échouée", "status.running": "en cours",
      "detail.items": "Éléments", "detail.new": "Nouveaux", "detail.changed": "Modifiés", "detail.pages": "Pages", "detail.duration": "Durée",
      "detail.tab.results": "Résultats", "detail.tab.changes": "Changements", "detail.tab.files": "Fichiers", "detail.tab.history": "Historique",
      "detail.search": "Chercher dans les éléments", "detail.scope.last": "Dernière exécution", "detail.scope.all": "Tous les éléments déjà vus",
      "detail.norecords": "Aucun élément. Lance la collecte pour en récupérer.",
      "detail.nochanges": "Aucun changement noté pour l'instant.",
      "detail.nofiles": "Aucun fichier pour l'instant. Ils apparaissent après une exécution.",
      "detail.export": "Créer un fichier à partir de la dernière exécution :",
      "detail.open": "Ouvrir", "detail.download": "Télécharger",
      "detail.live": "Journal en direct",
      "detail.problems": "Problèmes pendant la dernière exécution",
      "detail.skipped": "Remarques",
      "detail.prev": "Précédent", "detail.next": "Suivant", "detail.of": "{a}–{b} sur {n}",
      "change.new": "nouveau", "change.changed": "{field} a changé",
      "hist.when": "Début", "hist.status": "État", "hist.items": "Éléments", "hist.new": "Nouveaux", "hist.chg": "Modifiés", "hist.pages": "Pages", "hist.err": "Erreurs", "hist.job": "Collecte",
      "form.new": "Nouvelle collecte", "form.edit": "Modifier {name}",
      "form.template": "Partir d'un exemple",
      "form.tpl.list": "Produits d'une page de liste", "form.tpl.crawl": "Pages sur un sujet", "form.tpl.feed": "Actualités par flux RSS",
      "form.s1": "1. Où chercher", "form.s2": "2. Quoi récupérer", "form.s3": "3. Quand, et sous quelle forme",
      "form.name": "Nom", "form.name.hint": "Lettres, chiffres et _, en commençant par une lettre. C'est aussi le nom de la table SQL.",
      "form.description": "Description", "form.description.hint": "Affichée en haut du rapport.",
      "form.type": "Genre de collecte",
      "form.type.list": "Des éléments sur des pages de liste : produits, offres, annonces, articles. Suit les liens « page suivante ».",
      "form.type.crawl": "Suit les liens d'un site et garde les pages qui citent tes mots-clés, ou ses pages produits.",
      "form.type.feed": "Lit des flux RSS ou Atom et garde les articles sur tes sujets.",
      "form.urls": "Adresses de départ", "form.urls.hint": "Une adresse par ligne, qui commence par http:// ou https://.",
      "form.item": "Un élément", "form.item.hint": "Sélecteur CSS du bloc qui contient un élément, par exemple article.product_pod",
      "form.next": "Lien « page suivante »", "form.next.hint": "Sélecteur CSS du lien vers la page suivante (facultatif), par exemple li.next a",
      "form.fields": "Champs", "form.fields.hint": "Ce qu'il faut lire dans chaque élément. Sans sélecteur, c'est l'élément lui-même qui est lu.",
      "form.fields.crawl": "Champs en plus, lus sur chaque page gardée (facultatif).",
      "form.f.name": "Nom", "form.f.selector": "Sélecteur CSS", "form.f.attr": "Attribut", "form.f.type": "Type", "form.f.regex": "Regex", "form.f.all": "Tous", "form.f.required": "Obligatoire",
      "form.f.add": "Ajouter un champ", "form.f.remove": "Retirer",
      "form.key": "Champ qui identifie un élément", "form.key.hint": "Sert à repérer les nouveautés et les changements d'une exécution à l'autre, en général l'URL.", "form.key.none": "(tous les champs)",
      "form.keywords": "Mots-clés", "form.keywords.hint": "Ne garder que ce qui cite ces mots. Sépare-les par des virgules.",
      "form.match": "Garder un élément quand il cite", "form.match.any": "au moins un mot-clé", "form.match.all": "tous les mots-clés",
      "form.depth": "Profondeur de liens", "form.follow": "Liens à suivre (sélecteur CSS)", "form.follow.hint": "Vide : tous les liens.",
      "form.allow": "Ne suivre que les adresses qui correspondent à", "form.deny": "Ne jamais suivre les adresses qui correspondent à", "form.regex.hint": "Expressions régulières, une par ligne.",
      "form.samedomain": "Rester sur les sites des adresses de départ", "form.products": "Lire les données produit (schema.org) de chaque page", "form.productsonly": "Ne garder que les pages produits",
      "form.schedule": "Lancer automatiquement",
      "sch.none": "Non, seulement quand je la lance", "sch.hourly": "Toutes les heures", "sch.daily": "Tous les jours à", "sch.weekdays": "Du lundi au vendredi à", "sch.weekly": "Chaque semaine le", "sch.custom": "Personnalisé (expression cron)",
      "sch.at": "à", "sch.cron.hint": "minute heure jour mois jour-de-semaine, par exemple */30 7-22 * * *",
      "sch.next": "Prochaines exécutions : {list}",
      "days": "dimanche,lundi,mardi,mercredi,jeudi,vendredi,samedi",
      "form.outputs": "Fichiers à écrire après chaque exécution",
      "out.html": "Rapport HTML", "out.markdown": "Rapport Markdown", "out.csv": "CSV (Excel)", "out.json": "JSON", "out.sql": "Script SQL", "out.sqlite": "Base SQLite",
      "form.dialect": "SQL pour", "form.maxpages": "Nombre maximal de pages par exécution", "form.maxpages.hint": "Vide : la limite des réglages.",
      "form.enabled": "Active (utilisée par le planificateur et « tout lancer »)",
      "form.test": "Tester sur la première page", "form.testing": "Test en cours…", "form.save": "Enregistrer", "form.cancel": "Annuler", "form.delete": "Supprimer cette collecte",
      "form.saved": "Collecte {name} enregistrée.", "form.deleted": "Collecte {name} supprimée.",
      "form.confirmdelete": "Supprimer la collecte {name} ? Ses anciens résultats restent dans la base.",
      "prev.title": "Résultat du test", "prev.summary": "{count} élément(s) trouvé(s) sur {pages} page(s) en {seconds} s. Rien n'a été enregistré.",
      "prev.none": "Rien trouvé. Vérifie les sélecteurs : la page construit peut-être son contenu en JavaScript, que scrapeflow n'exécute pas.",
      "set.title": "Réglages", "set.ua": "Agent utilisateur", "set.ua.hint": "Dis qui tu es, avec un moyen de te joindre : les propriétaires des sites pourront te contacter au lieu de te bloquer.",
      "set.delay": "Secondes entre deux pages d'un même site", "set.delay.hint": "Au moins 0,5. Un délai plus long demandé par le robots.txt du site l'emporte.",
      "set.timeout": "Délai d'attente (secondes)", "set.retries": "Nouvelles tentatives", "set.maxpages": "Nombre maximal de pages par collecte et par exécution",
      "set.timezone": "Fuseau horaire des horaires", "set.timezone.hint": "Par exemple Indian/Antananarivo ou Europe/Paris. Vide : celui de cet ordinateur.",
      "set.database": "Fichier de la base", "set.output": "Dossier des rapports et fichiers", "set.paths.hint": "Par rapport au fichier du projet.",
      "set.saved": "Réglages enregistrés.",
      "robots.title": "Ai-je le droit de récupérer cette page ?", "robots.hint": "Vérifie le robots.txt du site pour ton agent utilisateur.", "robots.check": "Vérifier",
      "robots.yes": "Autorisé, avec au moins {delay} s entre deux pages.", "robots.no": "Interdit par le robots.txt du site. scrapeflow sautera cette page.",
      "problem": "Le fichier du projet a un problème : {msg}",
      "err.network": "Le serveur scrapeflow ne répond pas. Tourne-t-il encore ?",
      "unsaved": "Tu as des changements non enregistrés. Quitter cette page ?",
      "notfound": "Cette page n'existe pas."
    }
  };
  let lang = localStorage.getItem("scrapeflow.lang") || ((navigator.language || "en").toLowerCase().startsWith("fr") ? "fr" : "en");

  function t(key, vars) {
    let s = (T[lang] && T[lang][key]) || T.en[key] || key;
    if (vars) Object.keys(vars).forEach(k => { s = s.split("{" + k + "}").join(String(vars[k])); });
    return s;
  }

  // ---------------------------------------------------------------- small helpers
  const app = document.getElementById("app");

  function h(tag, attrs, ...children) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") el.className = v;
        else if (k === "text") el.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
        else if (k === "value") el.value = v;
        else if (k === "checked") el.checked = !!v;
        else if (k === "dataset") Object.assign(el.dataset, v);
        else el.setAttribute(k, v === true ? "" : v);
      }
    }
    for (const c of children.flat(Infinity)) {
      if (c === null || c === undefined || c === false) continue;
      el.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return el;
  }

  async function api(method, path, body) {
    const opts = { method, headers: { "Accept": "application/json" }, credentials: "same-origin" };
    if (method !== "GET") opts.headers["X-Requested-By"] = "scrapeflow";
    if (body !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
    let res;
    try { res = await fetch(path, opts); } catch (e) { throw new Error(t("err.network")); }
    let data = null;
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    if (!res.ok) throw new Error((data && data.error) || res.status + " " + res.statusText);
    return data;
  }

  function toast(message, bad) {
    const el = h("div", { class: "toast" + (bad ? " bad" : ""), role: bad ? "alert" : "status", text: message });
    document.getElementById("toasts").append(el);
    setTimeout(() => el.remove(), bad ? 8000 : 4000);
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleString(lang === "fr" ? "fr-FR" : undefined, { dateStyle: "medium", timeStyle: "short" });
  }

  // schedule times: show the clock time of the project's time zone, as written by the server
  function fmtWall(iso) {
    const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(iso || "");
    if (!m) return fmtDate(iso);
    const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]));
    return d.toLocaleString(lang === "fr" ? "fr-FR" : undefined, { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
  }

  function fmtDuration(s) {
    if (s === null || s === undefined) return "—";
    if (s < 60) return (Math.round(s * 10) / 10).toLocaleString(lang) + " s";
    const m = Math.floor(s / 60);
    return m + " min " + Math.round(s % 60) + " s";
  }

  function fmtSize(n) {
    if (n < 1024) return n + " B";
    if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
    return (n / 1048576).toFixed(1) + " MB";
  }

  function statusBadge(status) {
    return h("span", { class: "badge " + status, text: t("status." + status) });
  }

  function isHttp(v) { return typeof v === "string" && /^https?:\/\/\S+$/i.test(v); }

  function cell(value) {
    if (value === null || value === undefined || value === "") return h("span", { class: "muted", text: "—" });
    if (Array.isArray(value)) return h("div", { class: "cell", title: value.join(" | "), text: value.join(" | ") });
    if (typeof value === "boolean") return value ? "✓" : "✗";
    if (typeof value === "object") return h("div", { class: "cell mono", text: JSON.stringify(value) });
    if (isHttp(value)) return h("a", { href: value, target: "_blank", rel: "noopener noreferrer nofollow", class: "cell", title: value, text: value.replace(/^https?:\/\//, "") });
    const s = String(value);
    return h("div", { class: "cell", title: s.length > 80 ? s : null, text: s });
  }

  function itemsTable(columns, items) {
    if (!items.length) return null;
    const cols = columns.slice(0, 14);
    return h("div", { class: "table-wrap" },
      h("table", null,
        h("thead", null, h("tr", null, cols.map(c => h("th", { text: c })))),
        h("tbody", null, items.map(item => h("tr", null, cols.map(c => {
          const v = item[c];
          return h("td", { class: typeof v === "number" ? "num" : null }, cell(v));
        }))))));
  }

  function setNav(name) {
    document.querySelectorAll("[data-nav]").forEach(a => a.classList.toggle("active", a.dataset.nav === name));
  }

  function translateStatic() {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
    document.getElementById("lang").textContent = lang === "fr" ? "EN" : "FR";
  }

  // ---------------------------------------------------------------- state and routing
  let meta = null;
  let dirty = false;
  let pollTimer = null;
  let knownRunning = new Set();
  let currentView = null;

  function route() {
    const hash = location.hash.replace(/^#/, "") || "/";
    const parts = hash.split("/").filter(Boolean).map(decodeURIComponent);
    clearTimeout(pollTimer);
    dirty = false;
    window.scrollTo(0, 0);
    if (!parts.length) return show("home", viewHome);
    if (parts[0] === "new") return show("new", () => viewForm(null));
    if (parts[0] === "edit" && parts[1]) return show("", () => viewForm(parts[1]));
    if (parts[0] === "job" && parts[1]) return show("", () => viewJob(parts[1], parts[2] || "results"));
    if (parts[0] === "settings") return show("settings", viewSettings);
    show("", async () => [h("p", { text: t("notfound") })]);
  }

  async function show(nav, view) {
    clearTimeout(pollTimer);
    setNav(nav);
    currentView = view;
    try {
      const nodes = await view();
      if (currentView !== view) return; // the user moved on meanwhile
      app.replaceChildren(...[].concat(nodes));
    } catch (e) {
      app.replaceChildren(h("div", { class: "notice bad", text: e.message }));
    }
  }

  function rerender() { if (currentView) show(document.querySelector("[data-nav].active")?.dataset.nav || "", currentView); }

  // poll while something runs, so the pages follow the progress
  async function poll(onChange) {
    try {
      const st = await api("GET", "/api/status");
      const now = new Set(Object.keys(st.running));
      for (const name of knownRunning) {
        if (!now.has(name) && st.finished[name]) toast(t("job.finished", { name, status: t("status." + st.finished[name].status) }), st.finished[name].status === "failed");
      }
      const changed = now.size !== knownRunning.size || [...now].some(n => !knownRunning.has(n));
      knownRunning = now;
      if (onChange) onChange(st, changed);
      if (now.size) pollTimer = setTimeout(() => poll(onChange), 1500);
    } catch (e) { /* the next view will show the error */ }
  }

  async function runJob(name, after) {
    try {
      await api("POST", "/api/jobs/" + encodeURIComponent(name) + "/run", {});
      toast(t("job.started", { name }));
      knownRunning.add(name);
      if (after) after();
    } catch (e) { toast(e.message, true); }
  }

  // ---------------------------------------------------------------- dashboard
  async function viewHome() {
    const ov = await api("GET", "/api/overview");
    knownRunning = new Set(ov.jobs.filter(j => j.running).map(j => j.name));
    if (knownRunning.size) pollTimer = setTimeout(() => poll((st, changed) => { if (changed) rerender(); }), 1500);

    const head = h("div", { class: "page-head" },
      h("h1", { text: t("home.title") }),
      h("div", { class: "actions" }, h("a", { class: "button", href: "#/new", text: "+ " + t("nav.new") })));

    const sched = ov.scheduler;
    const scheduled = ov.jobs.filter(j => j.enabled && j.schedule);
    const schedPanel = h("section", { class: "panel" },
      h("div", { class: "page-head", style: "margin-bottom:.4rem" },
        h("h2", null, t("sched.title") + " ", h("span", { class: "badge " + (sched.active ? "running" : ""), text: sched.active ? t("status.running") : "—" })),
        scheduled.length ? h("button", {
          class: sched.active ? "ghost" : "", type: "button",
          onclick: async () => {
            try { await api("POST", "/api/scheduler", { action: sched.active ? "stop" : "start" }); rerender(); } catch (e) { toast(e.message, true); }
          }, text: sched.active ? t("sched.stop") : t("sched.start")
        }) : null),
      h("p", { class: "muted small", style: "margin:0", text: scheduled.length ? (sched.active ? t("sched.on") : t("sched.off")) : t("sched.none") }),
      sched.active && sched.upcoming.length ? h("p", { class: "small", style: "margin:.4rem 0 0" },
        h("strong", { text: t("sched.next") + " : " }),
        sched.upcoming.slice(0, 5).map(u => u.job + " " + fmtWall(u.at)).join(" · ")) : null,
      sched.error ? h("div", { class: "notice bad", style: "margin:.6rem 0 0", text: sched.error }) : null);

    if (!ov.jobs.length) {
      return [head, h("div", { class: "panel empty" }, h("p", { text: t("home.empty") }), h("a", { class: "button", href: "#/new", text: t("home.create") }))];
    }

    const cards = h("div", { class: "grid" }, ov.jobs.map(job => {
      const last = job.last_run;
      const running = !!job.running;
      return h("article", { class: "card" },
        h("div", { class: "inline", style: "justify-content:space-between" },
          h("h3", { style: "margin:0" }, h("a", { href: "#/job/" + encodeURIComponent(job.name), text: job.name })),
          running ? statusBadge("running") : (last ? statusBadge(last.status) : null)),
        h("div", { class: "inline small" },
          h("span", { class: "badge", text: t("job.type." + job.type) }),
          job.enabled ? null : h("span", { class: "badge warn", text: t("job.disabled") })),
        job.description ? h("p", { class: "muted small", style: "margin:0", text: job.description }) : null,
        h("dl", { class: "meta" },
          h("dt", { text: t("job.lastrun") }),
          h("dd", { text: last ? fmtDate(last.started_at) + " · " + last.items + " " + t("detail.items").toLowerCase() + (last.new_items ? ", " + last.new_items + " " + t("detail.new").toLowerCase() : "") + (last.changed_items ? ", " + last.changed_items + " " + t("detail.changed").toLowerCase() : "") : t("job.never") }),
          h("dt", { text: t("job.schedule") }),
          h("dd", { text: job.schedule ? describeCron(job.schedule) : t("job.manual") }),
          job.next_run ? h("dt", { text: t("job.nextrun") }) : null,
          job.next_run ? h("dd", { text: fmtWall(job.next_run) }) : null),
        h("div", { class: "actions" },
          h("button", { type: "button", disabled: running, onclick: () => runJob(job.name, rerender), text: running ? t("job.running") + "…" : "▶ " + t("job.run") }),
          h("a", { class: "button ghost", href: "#/job/" + encodeURIComponent(job.name), text: t("job.results") }),
          h("a", { class: "button ghost", href: "#/edit/" + encodeURIComponent(job.name), text: t("job.edit") })));
    }));

    const recent = h("section", { class: "panel" }, h("h2", { text: t("home.recent") }),
      ov.recent_runs.length ? runsTable(ov.recent_runs, true) : h("p", { class: "muted", text: t("home.norun") }));

    return [head, schedPanel, cards, recent];
  }

  function runsTable(runs, withJob) {
    return h("div", { class: "table-wrap" }, h("table", null,
      h("thead", null, h("tr", null,
        withJob ? h("th", { text: t("hist.job") }) : null,
        h("th", { text: t("hist.when") }), h("th", { text: t("hist.status") }),
        h("th", { text: t("hist.items") }), h("th", { text: t("hist.new") }), h("th", { text: t("hist.chg") }),
        h("th", { text: t("hist.pages") }), h("th", { text: t("hist.err") }), h("th", { text: t("detail.duration") }))),
      h("tbody", null, runs.map(r => h("tr", null,
        withJob ? h("td", null, h("a", { href: "#/job/" + encodeURIComponent(r.job), text: r.job })) : null,
        h("td", { text: fmtDate(r.started_at) }), h("td", null, statusBadge(r.status)),
        h("td", { class: "num", text: r.items }), h("td", { class: "num", text: r.new_items }), h("td", { class: "num", text: r.changed_items }),
        h("td", { class: "num", text: r.pages }), h("td", { class: "num", text: r.errors.length }), h("td", { text: fmtDuration(r.duration) }))))));
  }

  // ---------------------------------------------------------------- schedules
  function days() { return t("days").split(","); }

  function parseCron(expr) {
    if (!expr) return { kind: "none", time: "07:00", day: "1", cron: "" };
    const e = expr.trim();
    if (e === "@hourly" || e === "0 * * * *") return { kind: "hourly", time: "07:00", day: "1", cron: e };
    if (e === "@daily" || e === "@midnight") return { kind: "daily", time: "00:00", day: "1", cron: e };
    const m = e.match(/^(\d{1,2}) (\d{1,2}) \* \* (\*|mon-fri|1-5|[0-6]|sun|mon|tue|wed|thu|fri|sat)$/i);
    if (m && +m[1] < 60 && +m[2] < 24) {
      const time = String(m[2]).padStart(2, "0") + ":" + String(m[1]).padStart(2, "0");
      const d = m[3].toLowerCase();
      if (d === "*") return { kind: "daily", time, day: "1", cron: e };
      if (d === "mon-fri" || d === "1-5") return { kind: "weekdays", time, day: "1", cron: e };
      const names = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
      const idx = /^\d$/.test(d) ? +d : names.indexOf(d);
      return { kind: "weekly", time, day: String(idx), cron: e };
    }
    return { kind: "custom", time: "07:00", day: "1", cron: e };
  }

  function buildCron(s) {
    const [hh, mm] = (s.time || "07:00").split(":").map(x => parseInt(x, 10) || 0);
    switch (s.kind) {
      case "none": return "";
      case "hourly": return "0 * * * *";
      case "daily": return mm + " " + hh + " * * *";
      case "weekdays": return mm + " " + hh + " * * mon-fri";
      case "weekly": return mm + " " + hh + " * * " + s.day;
      default: return (s.cron || "").trim();
    }
  }

  function describeCron(expr) {
    const s = parseCron(expr);
    switch (s.kind) {
      case "hourly": return t("sch.hourly");
      case "daily": return t("sch.daily") + " " + s.time;
      case "weekdays": return t("sch.weekdays") + " " + s.time;
      case "weekly": return t("sch.weekly") + " " + days()[+s.day] + " " + t("sch.at") + " " + s.time;
      default: return expr;
    }
  }

  // ---------------------------------------------------------------- job form
  const TEMPLATES = {
    list: {
      name: "products", type: "list", description: "",
      start_urls: ["https://books.toscrape.com/catalogue/category/books/travel_2/index.html"],
      item: "article.product_pod", next_page: "li.next a", key: "url",
      fields: [
        { name: "title", selector: "h3 a", attr: "title" },
        { name: "price", selector: "p.price_color", type: "price" },
        { name: "in_stock", selector: "p.instock.availability" },
        { name: "url", selector: "h3 a", attr: "href", type: "url" }],
      outputs: ["html", "csv", "sql"], schedule: "0 7 * * *"
    },
    crawl: {
      name: "subject_watch", type: "crawl", description: "",
      start_urls: ["https://quotes.toscrape.com/"], keywords: ["inspirational", "humor"],
      max_depth: 2, max_pages: 30, allow: ["/tag/", "/page/"], fields: [], outputs: ["html", "json"], schedule: "0 8 * * 1"
    },
    feed: {
      name: "news", type: "feed", description: "", start_urls: ["https://hnrss.org/frontpage"],
      keywords: ["python", "database"], fields: [], outputs: ["html", "sqlite"], schedule: "0 * * * *"
    }
  };

  async function viewForm(name) {
    if (!meta) meta = await api("GET", "/api/meta");
    const project = await api("GET", "/api/project");
    let job;
    if (name) {
      job = project.jobs.find(j => j.name === name);
      if (!job) throw new Error(t("notfound"));
      job = JSON.parse(JSON.stringify(job));
    } else {
      job = JSON.parse(JSON.stringify(TEMPLATES.list));
      job.name = uniqueName(project.jobs, "products");
    }
    const root = h("div");
    const render = () => root.replaceChildren(...formNodes(job, name, project, render));
    render();
    return [root];
  }

  function uniqueName(jobs, base) {
    let n = base, i = 2;
    while (jobs.some(j => j.name === n)) n = base + "_" + i++;
    return n;
  }

  function formNodes(job, originalName, project, render) {
    const changed = () => { dirty = true; };
    const bind = (key, transform) => (ev) => {
      const el = ev.target;
      job[key] = el.type === "checkbox" ? el.checked : (transform ? transform(el.value) : el.value);
      changed();
    };
    const lines = v => v.split("\n").map(s => s.trim()).filter(Boolean);
    const commas = v => v.split(",").map(s => s.trim()).filter(Boolean);
    const fieldBox = (labelKey, input, hintKey) => h("div", { class: "field" }, h("label", null, t(labelKey), input), hintKey ? h("p", { class: "hint", text: t(hintKey) }) : null);
    const textInput = (key, extra) => h("input", Object.assign({ type: "text", value: job[key] || "", oninput: bind(key), spellcheck: "false" }, extra || {}));

    const head = h("div", { class: "page-head" },
      h("h1", { text: originalName ? t("form.edit", { name: originalName }) : t("form.new") }),
      originalName ? null : h("div", { class: "actions" },
        h("span", { class: "muted small", text: t("form.template") + " :" }),
        ["list", "crawl", "feed"].map(k => h("button", {
          type: "button", class: "ghost small", text: t("form.tpl." + k),
          onclick: () => {
            Object.keys(job).forEach(x => delete job[x]);
            Object.assign(job, JSON.parse(JSON.stringify(TEMPLATES[k])));
            job.name = uniqueName(project.jobs, TEMPLATES[k].name);
            render();
          }
        }))));

    // 1. where
    const typeChoice = h("fieldset", { class: "field" }, h("legend", { text: t("form.type") }),
      h("div", { class: "type-choice" }, ["list", "crawl", "feed"].map(k => h("label", null,
        h("input", {
          type: "radio", name: "jobtype", value: k, checked: job.type === k,
          onchange: () => { job.type = k; changed(); render(); }
        }),
        h("strong", { text: t("job.type." + k) }), h("span", { text: t("form.type." + k) })))));
    const s1 = h("section", { class: "panel" }, h("h2", { text: t("form.s1") }),
      h("div", { class: "form-grid" },
        fieldBox("form.name", textInput("name", { required: true, pattern: "[A-Za-z][A-Za-z0-9_]{0,62}", autocomplete: "off" }), "form.name.hint"),
        fieldBox("form.description", textInput("description"), "form.description.hint")),
      typeChoice,
      fieldBox("form.urls", h("textarea", { rows: 3, oninput: bind("start_urls", lines), spellcheck: "false", text: (job.start_urls || []).join("\n") }), "form.urls.hint"));

    // 2. what
    const s2 = h("section", { class: "panel" }, h("h2", { text: t("form.s2") }));
    if (job.type === "list") {
      s2.append(h("div", { class: "form-grid" },
        fieldBox("form.item", textInput("item"), "form.item.hint"),
        fieldBox("form.next", textInput("next_page"), "form.next.hint")));
    }
    if (job.type !== "feed") s2.append(fieldsEditor(job, changed, render));
    if (job.type === "list") {
      const names = (job.fields || []).map(f => f.name).filter(Boolean);
      s2.append(fieldBox("form.key", h("select", { onchange: bind("key") },
        h("option", { value: "", text: t("form.key.none") }),
        names.map(n => h("option", { value: n, text: n, selected: job.key === n }))), "form.key.hint"));
    }
    s2.append(h("div", { class: "form-grid" },
      fieldBox("form.keywords", h("input", { type: "text", value: (job.keywords || []).join(", "), oninput: bind("keywords", commas) }), "form.keywords.hint"),
      fieldBox("form.match", h("select", { onchange: bind("match") },
        h("option", { value: "any", text: t("form.match.any") }),
        h("option", { value: "all", text: t("form.match.all"), selected: job.match === "all" })))));
    if (job.type === "crawl") {
      s2.append(h("div", { class: "form-grid" },
        fieldBox("form.depth", h("input", { type: "number", min: 0, max: 10, value: job.max_depth ?? 2, oninput: bind("max_depth") })),
        fieldBox("form.follow", textInput("follow"), "form.follow.hint")),
        h("div", { class: "form-grid" },
          fieldBox("form.allow", h("textarea", { rows: 2, oninput: bind("allow", lines), text: (job.allow || []).join("\n") }), "form.regex.hint"),
          fieldBox("form.deny", h("textarea", { rows: 2, oninput: bind("deny", lines), text: (job.deny || []).join("\n") }), "form.regex.hint")),
        h("label", { class: "check" }, h("input", { type: "checkbox", checked: job.same_domain !== false, onchange: bind("same_domain") }), t("form.samedomain")),
        h("label", { class: "check" }, h("input", { type: "checkbox", checked: job.extract_products !== false, onchange: bind("extract_products") }), t("form.products")),
        h("label", { class: "check" }, h("input", { type: "checkbox", checked: !!job.products_only, onchange: bind("products_only") }), t("form.productsonly")));
    }

    // 3. when and how
    const s3 = h("section", { class: "panel" }, h("h2", { text: t("form.s3") }), scheduleEditor(job, changed));
    const outputs = new Set(job.outputs && job.outputs.length ? job.outputs : ["html", "csv"]);
    const dialect = h("label", { class: "inline", style: "font-weight:500" }, t("form.dialect"),
      h("select", { onchange: bind("sql_dialect") }, (meta.sql_dialects || ["sqlite", "postgresql", "mysql"]).map(d => h("option", { value: d, text: d, selected: (job.sql_dialect || "sqlite") === d }))));
    dialect.hidden = !outputs.has("sql");
    s3.append(h("fieldset", { class: "field" }, h("legend", { text: t("form.outputs") }),
      h("div", { class: "checks" }, (meta.outputs || []).map(o => h("label", { class: "check" },
        h("input", {
          type: "checkbox", checked: outputs.has(o), onchange: (ev) => {
            ev.target.checked ? outputs.add(o) : outputs.delete(o);
            job.outputs = (meta.outputs || []).filter(x => outputs.has(x));
            dialect.hidden = !outputs.has("sql");
            changed();
          }
        }), t("out." + o)))), dialect),
      h("div", { class: "form-grid" },
        fieldBox("form.maxpages", h("input", { type: "number", min: 1, value: job.max_pages ?? "", oninput: bind("max_pages") }), "form.maxpages.hint")),
      h("label", { class: "check" }, h("input", { type: "checkbox", checked: job.enabled !== false, onchange: bind("enabled") }), t("form.enabled")));

    // buttons and test result
    const previewBox = h("div");
    const testBtn = h("button", { type: "button", class: "ghost", text: t("form.test") });
    testBtn.addEventListener("click", async () => {
      testBtn.disabled = true; testBtn.textContent = t("form.testing");
      previewBox.replaceChildren();
      try {
        const res = await api("POST", "/api/preview", { job, pages: 1 });
        previewBox.replaceChildren(previewNodes(res));
      } catch (e) {
        previewBox.replaceChildren(h("div", { class: "notice bad", text: e.message }));
      } finally {
        testBtn.disabled = false; testBtn.textContent = t("form.test");
        previewBox.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
    const saveBtn = h("button", { type: "submit", text: t("form.save") });
    const form = h("form", {
      novalidate: true, onsubmit: async (ev) => {
        ev.preventDefault();
        saveBtn.disabled = true;
        try {
          const res = originalName
            ? await api("PUT", "/api/jobs/" + encodeURIComponent(originalName), job)
            : await api("POST", "/api/jobs", job);
          dirty = false;
          toast(t("form.saved", { name: res.saved }));
          location.hash = "#/job/" + encodeURIComponent(res.saved);
        } catch (e) {
          toast(e.message, true);
        } finally { saveBtn.disabled = false; }
      }
    }, s1, s2, s3,
      h("div", { class: "actions", style: "margin-bottom:1rem" }, saveBtn, testBtn,
        h("a", { class: "button ghost", href: originalName ? "#/job/" + encodeURIComponent(originalName) : "#/", text: t("form.cancel") }),
        originalName ? h("button", {
          type: "button", class: "danger", style: "margin-left:auto", text: t("form.delete"),
          onclick: async () => {
            if (!confirm(t("form.confirmdelete", { name: originalName }))) return;
            try {
              await api("DELETE", "/api/jobs/" + encodeURIComponent(originalName));
              dirty = false; toast(t("form.deleted", { name: originalName })); location.hash = "#/";
            } catch (e) { toast(e.message, true); }
          }
        }) : null),
      previewBox);
    return [head, form];
  }

  function fieldsEditor(job, changed, render) {
    job.fields = job.fields || [];
    const types = (meta && meta.field_types) || ["text", "html", "int", "float", "number", "price", "url", "date", "bool"];
    const rows = job.fields.map((f, i) => h("tr", null,
      h("td", null, h("input", { type: "text", value: f.name || "", "aria-label": t("form.f.name"), oninput: e => { f.name = e.target.value; changed(); }, onchange: render, spellcheck: "false" })),
      h("td", null, h("input", { type: "text", value: f.selector || "", "aria-label": t("form.f.selector"), oninput: e => { f.selector = e.target.value; changed(); }, spellcheck: "false" })),
      h("td", null, h("input", { type: "text", value: f.attr || "", placeholder: "text", "aria-label": t("form.f.attr"), list: "attrs", oninput: e => { f.attr = e.target.value; changed(); }, spellcheck: "false" })),
      h("td", null, h("select", { "aria-label": t("form.f.type"), onchange: e => { f.type = e.target.value; changed(); } }, types.map(ty => h("option", { value: ty, text: ty, selected: (f.type || "text") === ty })))),
      h("td", null, h("input", { type: "text", value: f.regex || "", "aria-label": t("form.f.regex"), oninput: e => { f.regex = e.target.value; changed(); }, spellcheck: "false" })),
      h("td", { class: "c" }, h("input", { type: "checkbox", checked: !!f.all, "aria-label": t("form.f.all"), onchange: e => { f.all = e.target.checked; changed(); } })),
      h("td", { class: "c" }, h("input", { type: "checkbox", checked: !!f.required, "aria-label": t("form.f.required"), onchange: e => { f.required = e.target.checked; changed(); } })),
      h("td", null, h("button", { type: "button", class: "ghost small", title: t("form.f.remove"), "aria-label": t("form.f.remove"), text: "✕", onclick: () => { job.fields.splice(i, 1); changed(); render(); } }))));
    return h("div", { class: "field" },
      h("label", { text: t("form.fields") }),
      h("p", { class: "hint", style: "margin:0 0 .4rem", text: job.type === "crawl" ? t("form.fields.crawl") : t("form.fields.hint") }),
      h("datalist", { id: "attrs" }, ["text", "html", "href", "src", "title", "alt", "content", "datetime", "data-id"].map(a => h("option", { value: a }))),
      h("div", { class: "table-wrap" }, h("table", { class: "fields-table" },
        h("thead", null, h("tr", null, ["form.f.name", "form.f.selector", "form.f.attr", "form.f.type", "form.f.regex", "form.f.all", "form.f.required"].map(k => h("th", { text: t(k) })), h("th"))),
        h("tbody", null, rows))),
      h("button", { type: "button", class: "ghost small", style: "margin-top:.5rem", text: "+ " + t("form.f.add"), onclick: () => { job.fields.push({ name: "", selector: "" }); changed(); render(); } }));
  }

  function scheduleEditor(job, changed) {
    const s = parseCron(job.schedule);
    const nextLine = h("p", { class: "next-runs" });
    const timeInput = h("input", { type: "time", value: s.time, "aria-label": t("sch.at") });
    const daySelect = h("select", { "aria-label": t("sch.weekly") }, days().map((d, i) => h("option", { value: String(i), text: d, selected: String(i) === s.day })));
    const cronInput = h("input", { type: "text", value: s.cron, placeholder: "*/30 7-22 * * *", spellcheck: "false", class: "mono", style: "max-width:16rem" });
    const kind = h("select", { "aria-label": t("form.schedule") }, ["none", "hourly", "daily", "weekdays", "weekly", "custom"].map(k => h("option", { value: k, text: t("sch." + k), selected: s.kind === k })));
    const atLabel = h("span", { text: t("sch.at") });
    let timer = null;
    const update = (fromUser) => {
      s.kind = kind.value; s.time = timeInput.value; s.day = daySelect.value; s.cron = cronInput.value;
      timeInput.hidden = !["daily", "weekdays", "weekly"].includes(s.kind);
      daySelect.hidden = atLabel.hidden = s.kind !== "weekly";
      cronInput.hidden = s.kind !== "custom";
      job.schedule = buildCron(s);
      if (fromUser) changed();
      clearTimeout(timer);
      nextLine.textContent = s.kind === "custom" ? t("sch.cron.hint") : "";
      if (!job.schedule) return;
      timer = setTimeout(async () => {
        try {
          const res = await api("GET", "/api/cron?expr=" + encodeURIComponent(job.schedule));
          nextLine.textContent = t("sch.next", { list: res.next.map(fmtWall).join(" · ") });
          nextLine.classList.remove("bad");
        } catch (e) { nextLine.textContent = e.message; }
      }, 300);
    };
    [kind, timeInput, daySelect].forEach(el => el.addEventListener("change", () => update(true)));
    cronInput.addEventListener("input", () => update(true));
    update(false);
    return h("div", { class: "field" }, h("label", { text: t("form.schedule") }),
      h("div", { class: "inline" }, kind, daySelect, atLabel, timeInput, cronInput), nextLine);
  }

  function previewNodes(res) {
    const box = h("section", { class: "panel" }, h("h2", { text: t("prev.title") }),
      h("p", { text: t("prev.summary", { count: res.count, pages: res.pages, seconds: String(res.seconds).replace(".", lang === "fr" ? "," : ".") }) }));
    if (res.errors.length) box.append(h("div", { class: "notice bad" }, h("ul", null, res.errors.map(e => h("li", { text: e })))));
    if (res.warnings.length) box.append(h("div", { class: "notice warn" }, h("ul", null, res.warnings.map(e => h("li", { text: e })))));
    if (!res.count) box.append(h("p", { class: "muted", text: t("prev.none") }));
    const table = itemsTable(res.columns, res.items);
    if (table) box.append(table);
    return box;
  }

  // ---------------------------------------------------------------- job details
  async function viewJob(name, tab) {
    const [ov, items] = await Promise.all([api("GET", "/api/overview"), api("GET", "/api/jobs/" + encodeURIComponent(name) + "/items?limit=50")]);
    const job = ov.jobs.find(j => j.name === name);
    if (!job) throw new Error(t("notfound"));
    const last = job.last_run;
    const running = job.running;
    if (running) {
      knownRunning.add(name);
      pollTimer = setTimeout(() => poll((st) => {
        const r = st.running[name];
        if (!r) { rerender(); return; }
        const logBox = document.getElementById("live-log");
        if (logBox) { logBox.textContent = r.log.join("\n"); logBox.scrollTop = logBox.scrollHeight; }
      }), 1000);
    }

    const head = h("div", { class: "page-head" },
      h("div", null,
        h("h1", null, job.name, " ", running ? statusBadge("running") : (last ? statusBadge(last.status) : null)),
        h("p", { class: "muted", style: "margin:0" }, t("job.type." + job.type), job.description ? " · " + job.description : "",
          " · ", job.schedule ? describeCron(job.schedule) : t("job.manual"), job.next_run ? " (" + t("job.nextrun").toLowerCase() + " : " + fmtWall(job.next_run) + ")" : "")),
      h("div", { class: "actions" },
        h("button", { type: "button", disabled: !!running, onclick: () => runJob(name, rerender), text: running ? t("job.running") + "…" : "▶ " + t("job.run") }),
        h("a", { class: "button ghost", href: "#/edit/" + encodeURIComponent(name), text: t("job.edit") })));

    const nodes = [head];
    if (running) {
      nodes.push(h("section", { class: "panel" }, h("h3", { text: t("detail.live") }),
        h("pre", { class: "log", id: "live-log", text: (running.log || []).join("\n") || "…" })));
    }
    if (last) {
      nodes.push(h("div", { class: "stats" },
        stat(last.items, t("detail.items")), stat(last.new_items, t("detail.new")), stat(last.changed_items, t("detail.changed")),
        stat(last.pages, t("detail.pages")), stat(fmtDuration(last.duration), t("detail.duration")), stat(fmtDate(last.started_at), t("job.lastrun"), true)));
      if (last.errors.length) nodes.push(h("details", { class: "notice bad", open: true }, h("summary", { text: t("detail.problems") + " (" + last.errors.length + ")" }), h("ul", null, last.errors.map(e => h("li", { text: e })))));
      if (last.warnings.length) nodes.push(h("details", { class: "notice warn" }, h("summary", { text: t("detail.skipped") + " (" + last.warnings.length + ")" }), h("ul", null, last.warnings.map(e => h("li", { text: e })))));
    }

    const tabs = ["results", "changes", "files", "history"];
    const body = h("div");
    const tabBar = h("div", { class: "tabs", role: "tablist" }, tabs.map(k => h("button", {
      type: "button", role: "tab", class: k === tab ? "active" : null, "aria-selected": k === tab ? "true" : "false",
      text: t("detail.tab." + k), onclick: () => { history.replaceState(null, "", "#/job/" + encodeURIComponent(name) + "/" + k); selectTab(k); }
    })));
    const selectTab = async (k) => {
      tabBar.querySelectorAll("button").forEach((b, i) => { b.classList.toggle("active", tabs[i] === k); b.setAttribute("aria-selected", tabs[i] === k); });
      body.replaceChildren(h("p", { class: "muted", text: t("loading") }));
      try {
        if (k === "results") body.replaceChildren(...resultsTab(name, items));
        else if (k === "changes") body.replaceChildren(await changesTab(name));
        else if (k === "files") body.replaceChildren(...await filesTab(name));
        else body.replaceChildren(await historyTab(name));
      } catch (e) { body.replaceChildren(h("div", { class: "notice bad", text: e.message })); }
    };
    selectTab(tabs.includes(tab) ? tab : "results");
    nodes.push(tabBar, body);
    return nodes;
  }

  function stat(value, label, small) {
    return h("div", { class: "stat" }, h("div", { class: "value", style: small ? "font-size:1rem" : null, text: value }), h("div", { class: "label", text: label }));
  }

  function resultsTab(name, first) {
    const state = { scope: "last", q: "", offset: 0, limit: 50 };
    const tableBox = h("div");
    const draw = (data) => {
      if (!data.total) { tableBox.replaceChildren(h("p", { class: "muted", text: t("detail.norecords") })); return; }
      const a = data.offset + 1, b = Math.min(data.offset + data.items.length, data.total);
      tableBox.replaceChildren(itemsTable(data.columns, data.items),
        h("div", { class: "pager" },
          h("span", { class: "muted small", text: t("detail.of", { a, b, n: data.total }) }),
          h("button", { type: "button", class: "ghost small", disabled: data.offset === 0, text: t("detail.prev"), onclick: () => { state.offset = Math.max(0, state.offset - state.limit); load(); } }),
          h("button", { type: "button", class: "ghost small", disabled: b >= data.total, text: t("detail.next"), onclick: () => { state.offset += state.limit; load(); } })));
    };
    const load = async () => {
      const qs = new URLSearchParams({ scope: state.scope, q: state.q, offset: state.offset, limit: state.limit });
      try { draw(await api("GET", "/api/jobs/" + encodeURIComponent(name) + "/items?" + qs)); } catch (e) { tableBox.replaceChildren(h("div", { class: "notice bad", text: e.message })); }
    };
    let timer = null;
    const search = h("input", { type: "search", placeholder: t("detail.search"), "aria-label": t("detail.search"), style: "max-width:22rem", oninput: (e) => { clearTimeout(timer); timer = setTimeout(() => { state.q = e.target.value; state.offset = 0; load(); }, 250); } });
    const scope = h("select", { "aria-label": t("detail.scope.last"), onchange: (e) => { state.scope = e.target.value; state.offset = 0; load(); } },
      h("option", { value: "last", text: t("detail.scope.last") }), h("option", { value: "all", text: t("detail.scope.all") }));
    draw(first);
    return [h("div", { class: "inline", style: "margin-bottom:.6rem" }, search, scope), tableBox];
  }

  async function changesTab(name) {
    const data = await api("GET", "/api/jobs/" + encodeURIComponent(name) + "/changes?limit=200");
    if (!data.changes.length) return h("p", { class: "muted", text: t("detail.nochanges") });
    return h("div", { class: "panel" }, h("ul", { class: "changes" }, data.changes.map(c => h("li", null,
      h("span", { class: "muted small", text: fmtDate(c.at) + " · " }),
      c.url && isHttp(c.url) ? h("a", { href: c.url, target: "_blank", rel: "noopener noreferrer nofollow", text: c.label }) : h("strong", { text: c.label }),
      " — ",
      c.kind === "new" ? h("span", { class: "badge ok", text: t("change.new") }) : [
        h("span", { text: t("change.changed", { field: c.field }) + " : " }),
        h("span", { class: "old", text: c.old ?? "—" }), " → ", h("span", { class: "new", text: c.new ?? "—" })]))));
  }

  async function filesTab(name) {
    const data = await api("GET", "/api/jobs/" + encodeURIComponent(name) + "/outputs");
    const exportRow = h("div", { class: "inline", style: "margin-bottom:.8rem" }, h("span", { class: "muted small", text: t("detail.export") }),
      (meta ? meta.outputs : ["html", "markdown", "csv", "json", "sql", "sqlite"]).map(fmt => h("button", {
        type: "button", class: "ghost small", text: t("out." + fmt),
        onclick: async () => {
          try { const res = await api("POST", "/api/jobs/" + encodeURIComponent(name) + "/export", { format: fmt }); toast(res.file); rerender(); }
          catch (e) { toast(e.message, true); }
        }
      })));
    if (!data.files.length) return [exportRow, h("p", { class: "muted", text: t("detail.nofiles") })];
    return [exportRow, h("p", { class: "muted small mono", text: data.folder }), h("div", { class: "table-wrap" }, h("table", null,
      h("tbody", null, data.files.map(f => h("tr", null,
        h("td", { class: "mono", text: f.name }),
        h("td", { class: "num muted", text: fmtSize(f.size) }),
        h("td", { class: "muted", text: fmtDate(f.modified) }),
        h("td", null, h("div", { class: "actions" },
          /\.sqlite$/.test(f.name) ? null : h("a", { class: "button ghost small", href: f.url, target: "_blank", rel: "noopener", text: t("detail.open") }),
          h("a", { class: "button ghost small", href: f.url + "?download=1", download: f.name, text: t("detail.download") }))))))))];
  }

  async function historyTab(name) {
    const data = await api("GET", "/api/runs?job=" + encodeURIComponent(name) + "&limit=100");
    if (!data.runs.length) return h("p", { class: "muted", text: t("home.norun") });
    return runsTable(data.runs, false);
  }

  // ---------------------------------------------------------------- settings
  async function viewSettings() {
    const project = await api("GET", "/api/project");
    const s = Object.assign({}, project.settings);
    const input = (key, type, extra) => h("input", Object.assign({ type: type || "text", value: s[key] ?? "", oninput: (e) => { s[key] = e.target.value; dirty = true; }, spellcheck: "false" }, extra || {}));
    const box = (labelKey, el, hintKey) => h("div", { class: "field" }, h("label", null, t(labelKey), el), hintKey ? h("p", { class: "hint", text: t(hintKey) }) : null);
    const saveBtn = h("button", { type: "submit", text: t("form.save") });
    const form = h("form", {
      class: "panel", onsubmit: async (ev) => {
        ev.preventDefault(); saveBtn.disabled = true;
        try { await api("PUT", "/api/settings", s); dirty = false; toast(t("set.saved")); } catch (e) { toast(e.message, true); }
        finally { saveBtn.disabled = false; }
      }
    },
      box("set.ua", input("user_agent", "text", { placeholder: "scrapeflow/1.0 (+https://...)" }), "set.ua.hint"),
      h("div", { class: "form-grid" },
        box("set.delay", input("delay", "number", { min: 0.5, step: 0.5 }), "set.delay.hint"),
        box("set.timeout", input("timeout", "number", { min: 1 })),
        box("set.retries", input("retries", "number", { min: 0, max: 10 })),
        box("set.maxpages", input("max_pages", "number", { min: 1 }))),
      h("div", { class: "form-grid" },
        box("set.timezone", input("timezone", "text", { placeholder: "Indian/Antananarivo" }), "set.timezone.hint"),
        box("set.database", input("database"), "set.paths.hint"),
        box("set.output", input("output_dir"), "set.paths.hint")),
      h("div", { class: "actions" }, saveBtn));

    const urlInput = h("input", { type: "url", placeholder: "https://example.com/page", "aria-label": "URL" });
    const answer = h("div");
    const robots = h("form", {
      class: "panel", onsubmit: async (ev) => {
        ev.preventDefault(); answer.replaceChildren(h("p", { class: "muted", text: t("loading") }));
        try {
          const r = await api("GET", "/api/robots?url=" + encodeURIComponent(urlInput.value.trim()));
          answer.replaceChildren(h("div", { class: "notice " + (r.allowed ? "ok" : "bad"), style: "margin:.6rem 0 0", text: r.allowed ? t("robots.yes", { delay: r.delay }) : t("robots.no") }));
        } catch (e) { answer.replaceChildren(h("div", { class: "notice bad", style: "margin:.6rem 0 0", text: e.message })); }
      }
    }, h("h2", { text: t("robots.title") }), h("p", { class: "hint", style: "margin:0 0 .5rem", text: t("robots.hint") }),
      h("div", { class: "inline" }, urlInput, h("button", { type: "submit", text: t("robots.check") })), answer);
    return [h("div", { class: "page-head" }, h("h1", { text: t("set.title") })),
      project.problem ? h("div", { class: "notice bad", text: t("problem", { msg: project.problem }) }) : null,
      form, robots].filter(Boolean);
  }

  // ---------------------------------------------------------------- start
  document.getElementById("lang").addEventListener("click", () => {
    lang = lang === "fr" ? "en" : "fr";
    localStorage.setItem("scrapeflow.lang", lang);
    translateStatic();
    rerender();
  });
  window.addEventListener("hashchange", (ev) => {
    if (dirty && !confirm(t("unsaved"))) {
      dirty = false;
      const i = ev.oldURL.indexOf("#");
      history.replaceState(null, "", i >= 0 ? ev.oldURL.slice(i) : "#/");
      dirty = true;
      return;
    }
    route();
  });
  window.addEventListener("beforeunload", (ev) => { if (dirty) { ev.preventDefault(); ev.returnValue = ""; } });

  translateStatic();
  api("GET", "/api/meta").then(m => {
    meta = m;
    document.getElementById("project-path").textContent = m.project;
    document.getElementById("version").textContent = "scrapeflow " + m.version;
  }).catch(() => { /* shown by the view */ });
  route();
})();
