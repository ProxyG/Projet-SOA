"use strict";

/* Interface de démonstration du Formation Service : un onglet par use case,
   chaque bouton appelle directement l'endpoint REST correspondant. */

let API = "/api/v1";
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function toast(message, ok = true) {
  const el = $("#toast");
  el.textContent = message;
  el.className = `show ${ok ? "ok" : "ko"}`;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => (el.className = ""), 3500);
}

class ApiError extends Error {
  constructor(status, body) {
    let message = body?.message;
    if (!message && Array.isArray(body?.detail)) {
      message = body.detail.map((d) => `${d.loc?.slice(1).join(".")} : ${d.msg}`).join(" ; ");
    }
    super(message || body?.detail || `Erreur HTTP ${status}`);
    this.status = status;
    this.body = body;
  }
}

async function api(method, path, body) {
  const response = await fetch(API + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}

/* Exécute une action et affiche l'erreur éventuelle sans casser l'interface. */
async function run(action, successMessage) {
  try {
    const result = await action();
    if (successMessage) toast(successMessage);
    return result;
  } catch (err) {
    toast(err.message, false);
    return undefined;
  }
}

const badge = (text, cls = text) => `<span class="badge ${esc(cls)}">${esc(text)}</span>`;
const bar = (percent) => `<div class="bar"><div style="width:${Math.min(100, percent)}%"></div></div>`;
const barRow = (label, value, max, suffix = "") =>
  `<div class="bar-row"><span title="${esc(label)}">${esc(label)}</span>${bar(max ? (100 * value) / max : 0)}<span>${esc(value)}${suffix}</span></div>`;
const formData = (form) => Object.fromEntries(new FormData(form).entries());
const csv = (text) => String(text || "").split(",").map((s) => s.trim()).filter(Boolean);
const ids = (text) => csv(text).map(Number).filter((n) => Number.isInteger(n) && n > 0);
const empty = (text) => `<p class="muted">${esc(text)}</p>`;

function table(headers, rows) {
  if (!rows.length) return empty("Aucun élément.");
  return `<table><thead><tr>${headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${rows.join("")}</tbody></table>`;
}

function fillSelect(select, options, placeholder) {
  const current = select.value;
  select.innerHTML = (placeholder ? `<option value="">${esc(placeholder)}</option>` : "") +
    options.map(([value, label]) => `<option value="${esc(value)}">${esc(label)}</option>`).join("");
  if ([...select.options].some((o) => o.value === current)) select.value = current;
}

/* ---------- Navigation ---------- */

const loaders = {};

$$("#tabs button").forEach((button) =>
  button.addEventListener("click", () => {
    $$("#tabs button").forEach((b) => b.classList.toggle("active", b === button));
    $$(".tab").forEach((t) => t.classList.toggle("active", t.id === button.dataset.tab));
    loaders[button.dataset.tab]?.();
  }),
);

/* ---------- Référentiels partagés (enums, listes déroulantes) ---------- */

let courses = [];
let sessions = [];

async function loadEnums() {
  const schemas = (await fetch("/openapi.json").then((r) => r.json())).components.schemas;
  const opts = (name) => schemas[name].enum.map((v) => [v, v]);
  fillSelect($("#c-domain"), opts("Domain"), "Tous domaines");
  fillSelect($("#c-level"), opts("Level"), "Tous niveaux");
  fillSelect($("#e-f-status"), opts("EnrollmentStatus"), "Tous statuts");
  $$(".sel-domain").forEach((s) => fillSelect(s, opts("Domain")));
  $$(".sel-level").forEach((s) => fillSelect(s, opts("Level")));
  $$(".sel-modality").forEach((s) => fillSelect(s, opts("Modality")));
}

async function refreshReferences() {
  courses = await api("GET", "/courses");
  sessions = await api("GET", "/sessions");
  $$(".sel-course").forEach((s) => fillSelect(s, courses.map((c) => [c.id, `${c.id} · ${c.code} · ${c.title}`])));
  const open = sessions.filter((s) => s.available_seats > 0 && s.start_date >= new Date().toISOString().slice(0, 10));
  $$(".sel-session").forEach((s) =>
    fillSelect(s, open.map((x) => [x.id, `Session ${x.id} · ${x.course.code} · ${x.start_date} · ${x.available_seats} place(s)`])),
  );
}

/* ---------- UC1 Catalogue ---------- */

async function loadCourses() {
  const params = new URLSearchParams();
  for (const [key, id] of [["q", "#c-q"], ["skill", "#c-skill"], ["domain", "#c-domain"], ["level", "#c-level"]]) {
    if ($(id).value) params.set(key, $(id).value);
  }
  const list = await api("GET", `/courses?${params}`);
  $("#c-list").innerHTML = table(
    ["Id", "Code", "Titre", "Domaine", "Niveau", "Durée", "QCM"],
    list.map((c) => `<tr class="clickable" data-id="${c.id}"><td>${c.id}</td><td><code>${esc(c.code)}</code></td>
      <td>${esc(c.title)}</td><td>${esc(c.domain)}</td><td>${esc(c.level)}</td><td>${c.duration_hours} h</td>
      <td>${c.has_assessment ? badge("oui", "ok") : ""}</td></tr>`),
  );
  $$("#c-list tr[data-id]").forEach((tr) => tr.addEventListener("click", () => showCourse(tr.dataset.id)));
}

async function showCourse(id) {
  const c = await run(() => api("GET", `/courses/${id}`));
  if (!c) return;
  $("#c-detail").innerHTML = `
    <h3>${esc(c.title)} <code>${esc(c.code)}</code></h3>
    <p>${esc(c.description) || '<span class="muted">Pas de description</span>'}</p>
    <p>${badge(c.domain, "")} ${badge(c.level, "")} ${badge(c.modality, "")} ${badge(c.duration_hours + " h", "")}</p>
    <p><strong>Compétences :</strong> ${c.skills.map(esc).join(", ") || "aucune"}</p>
    <p><strong>Prérequis :</strong> ${c.prerequisites.map((p) => `<code>${esc(p.code)}</code>`).join(", ") || "aucun"}</p>
    <p><strong>Modules :</strong></p>
    <ol>${c.modules.map((m) => `<li>${esc(m.title)} <span class="muted small">(id ${m.id})</span></li>`).join("")}</ol>
    <div class="row">
      <input id="c-new-module" placeholder="Nouveau module">
      <button class="secondary" id="c-add-module">Ajouter le module</button>
    </div>
    <div class="row" style="margin-top:8px">
      <button class="secondary" id="c-edit">Modifier titre et durée</button>
      <button class="danger" id="c-delete">Supprimer la formation</button>
    </div>`;
  $("#c-add-module").onclick = async () => {
    const title = $("#c-new-module").value.trim();
    if (!title) return;
    if (await run(() => api("POST", `/courses/${id}/modules`, { title }), "Module ajouté")) showCourse(id);
  };
  $("#c-edit").onclick = async () => {
    const title = prompt("Titre", c.title);
    if (title === null) return;
    const hours = prompt("Durée en heures", c.duration_hours);
    if (hours === null) return;
    const body = { title, duration_hours: Number(hours) };
    if (await run(() => api("PATCH", `/courses/${id}`, body), "Formation modifiée")) {
      showCourse(id);
      loadCourses();
    }
  };
  $("#c-delete").onclick = async () => {
    if (!confirm(`Supprimer la formation ${c.code} ?`)) return;
    if ((await run(() => api("DELETE", `/courses/${id}`), "Formation supprimée")) !== undefined) {
      $("#c-detail").innerHTML = empty("Formation supprimée.");
      loadCourses();
      refreshReferences();
    }
  };
}

$("#c-search").onclick = () => run(loadCourses);
$("#c-form").onsubmit = async (event) => {
  event.preventDefault();
  const f = formData(event.target);
  const body = {
    code: f.code, title: f.title, description: f.description, domain: f.domain, level: f.level,
    modality: f.modality, duration_hours: Number(f.duration_hours), skills: csv(f.skills),
    modules: f.modules.split("\n").map((t) => t.trim()).filter(Boolean).map((title) => ({ title })),
    prerequisite_ids: ids(f.prerequisites),
  };
  const created = await run(() => api("POST", "/courses", body), "Formation créée");
  if (created) {
    event.target.reset();
    await loadCourses();
    refreshReferences();
    showCourse(created.id);
  }
};
loaders.catalogue = () => run(loadCourses);

/* ---------- UC2 Parcours ---------- */

async function loadPaths() {
  const paths = await api("GET", "/paths");
  fillSelect($("#p-select"), paths.map((p) => [p.id, p.title]));
  $("#p-list").innerHTML = paths.length ? paths.map((p) => `
    <div class="card">
      <h3>${esc(p.title)} ${badge(p.target_role, "")}</h3>
      <p class="muted">${esc(p.description)}</p>
      <ol>${p.steps.map((s) => `<li><code>${esc(s.course.code)}</code> ${esc(s.course.title)} <span class="muted">(${s.course.duration_hours} h)</span></li>`).join("")}</ol>
      <p><strong>Total :</strong> ${p.total_hours} h</p>
      <button class="danger small" data-delete="${p.id}">Supprimer</button>
    </div>`).join("") : empty("Aucun parcours.");
  $$("#p-list [data-delete]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Supprimer ce parcours ?")) return;
    if ((await run(() => api("DELETE", `/paths/${b.dataset.delete}`), "Parcours supprimé")) !== undefined) loadPaths();
  }));
}

$("#p-progress-form").onsubmit = async (event) => {
  event.preventDefault();
  const f = formData(event.target);
  const p = await run(() => api("GET", `/paths/${f.path}/progress/${encodeURIComponent(f.engineer)}`));
  if (!p) return;
  $("#p-progress").innerHTML = `
    <p><strong>${esc(p.engineer_id)}</strong> : ${p.completed_courses} / ${p.total_courses} formation(s) terminée(s)</p>
    ${bar(p.percent)} <p>${p.percent} %</p>
    <ul class="timeline">${p.steps.map((s) => `<li>${s.completed ? badge("terminée", "ok") : badge("à faire", "")}
      <span>${s.position}. ${esc(s.course_title)}</span></li>`).join("")}</ul>
    <p>${p.next_course ? `Prochaine formation conseillée : <strong>${esc(p.next_course.title)}</strong>` : "Parcours terminé."}</p>`;
};

$("#p-form").onsubmit = async (event) => {
  event.preventDefault();
  const f = formData(event.target);
  const body = { title: f.title, target_role: f.target_role, description: f.description, course_ids: ids(f.course_ids) };
  if (await run(() => api("POST", "/paths", body), "Parcours créé")) {
    event.target.reset();
    loadPaths();
  }
};
loaders.parcours = () => run(loadPaths);

/* ---------- UC3 Sessions ---------- */

async function loadSessions() {
  const list = await api("GET", `/sessions?upcoming=${$("#s-upcoming").checked}`);
  $("#s-list").innerHTML = table(
    ["Id", "Formation", "Dates", "Formateur", "Lieu", "Remplissage", ""],
    list.map((s) => `<tr><td>${s.id}</td><td><code>${esc(s.course.code)}</code> ${esc(s.course.title)}</td>
      <td>${s.start_date} au ${s.end_date}</td><td>${esc(s.trainer)}</td><td>${esc(s.location)}</td>
      <td>${bar((100 * s.reserved_seats) / s.capacity)}<span class="small">${s.reserved_seats} / ${s.capacity}</span></td>
      <td class="row"><button class="secondary small" data-cap="${s.id}" data-val="${s.capacity}">Capacité</button>
      <button class="danger small" data-del="${s.id}">Supprimer</button></td></tr>`),
  );
  $$("#s-list [data-cap]").forEach((b) => (b.onclick = async () => {
    const value = prompt("Nouvelle capacité", b.dataset.val);
    if (value === null) return;
    if (await run(() => api("PATCH", `/sessions/${b.dataset.cap}`, { capacity: Number(value) }), "Capacité modifiée")) loadSessions();
  }));
  $$("#s-list [data-del]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Supprimer cette session ?")) return;
    if ((await run(() => api("DELETE", `/sessions/${b.dataset.del}`), "Session supprimée")) !== undefined) {
      loadSessions();
      refreshReferences();
    }
  }));
}

$("#s-upcoming").onchange = () => run(loadSessions);
$("#s-form").onsubmit = async (event) => {
  event.preventDefault();
  const f = formData(event.target);
  const body = { ...f, course_id: Number(f.course_id), capacity: Number(f.capacity) };
  if (await run(() => api("POST", "/sessions", body), "Session planifiée")) {
    event.target.reset();
    loadSessions();
    refreshReferences();
  }
};
loaders.sessions = () => run(loadSessions);

/* ---------- UC4 Inscriptions ---------- */

async function loadEnrollments() {
  const params = new URLSearchParams();
  if ($("#e-f-engineer").value) params.set("engineer_id", $("#e-f-engineer").value);
  if ($("#e-f-status").value) params.set("status", $("#e-f-status").value);
  const list = await api("GET", `/enrollments?${params}`);
  const courseCode = (id) => courses.find((c) => c.id === id)?.code ?? id;
  $("#e-list").innerHTML = table(
    ["Id", "Ingénieur", "Session", "Formation", "Statut", "Motif d'échec", ""],
    list.slice().reverse().map((e) => `<tr><td>${e.id}</td><td>${esc(e.engineer_id)}</td><td>${e.session_id}</td>
      <td><code>${esc(courseCode(e.course_id))}</code></td><td>${badge(e.status)}</td>
      <td class="small">${esc(e.failure_reason)}</td>
      <td class="row"><button class="secondary small" data-saga="${e.id}">Saga</button>
      ${["PENDING", "CONFIRMED"].includes(e.status) ? `<button class="danger small" data-cancel="${e.id}">Annuler</button>` : ""}</td></tr>`),
  );
  $$("#e-list [data-saga]").forEach((b) => (b.onclick = () => showSaga(b.dataset.saga)));
  $$("#e-list [data-cancel]").forEach((b) => (b.onclick = async () => {
    if (await run(() => api("POST", `/enrollments/${b.dataset.cancel}/cancel`), "Inscription annulée, place libérée")) {
      loadEnrollments();
      refreshReferences();
    }
  }));
}

async function showSaga(enrollmentId) {
  const trace = await run(() => api("GET", `/enrollments/${enrollmentId}/saga`));
  if (!trace) return;
  $("#e-saga").innerHTML = `
    <p class="small">Inscription ${trace.enrollment_id} · saga <code>${esc(trace.saga_id)}</code></p>
    <ul class="timeline">${trace.steps.map((s) => `<li><code>${esc(s.step)}</code>${badge(s.status)}
      <span class="small muted">${esc(s.detail)}</span></li>`).join("")}</ul>`;
}

$("#e-form").onsubmit = async (event) => {
  event.preventDefault();
  const f = formData(event.target);
  const body = { engineer_id: f.engineer_id, session_id: Number(f.session_id) };
  try {
    const e = await api("POST", "/enrollments", body);
    $("#e-result").innerHTML = `<div class="result ok">Inscription ${e.id} ${badge(e.status)} pour ${esc(e.engineer_id)}.</div>`;
    showSaga(e.id);
  } catch (err) {
    $("#e-result").innerHTML = `<div class="result ko"><strong>Échec (HTTP ${err.status}) :</strong> ${esc(err.message)}</div>`;
    if (err.body?.enrollment_id) showSaga(err.body.enrollment_id);
  }
  loadEnrollments();
  refreshReferences();
};
$("#e-search").onclick = () => run(loadEnrollments);
loaders.inscriptions = () => run(async () => {
  await refreshReferences();
  await loadEnrollments();
});

/* ---------- UC5 Progression ---------- */

async function loadEngineerProgress(engineer) {
  const list = await api("GET", `/engineers/${encodeURIComponent(engineer)}/progress`);
  if (!list.length) {
    $("#g-list").innerHTML = `<div class="card">${empty("Aucune inscription confirmée pour cet ingénieur.")}</div>`;
    return;
  }
  const details = await Promise.all(list.map((p) => api("GET", `/courses/${p.course_id}`)));
  $("#g-list").innerHTML = list.map((p, i) => `
    <div class="card">
      <h3>${esc(p.course_title)} ${badge(p.status)}</h3>
      <p class="small muted">Inscription n° ${p.enrollment_id} · ${p.completed_modules} / ${p.total_modules} module(s)</p>
      ${bar(p.percent)} <p>${p.percent} %</p>
      ${details[i].modules.map((m) => `<label class="module"><input type="checkbox" data-enr="${p.enrollment_id}" data-mod="${m.id}"
        ${p.completed_module_ids.includes(m.id) ? "checked disabled" : ""}> ${esc(m.title)}</label>`).join("")}
    </div>`).join("");
  $$("#g-list input[data-mod]").forEach((box) => (box.onchange = async () => {
    const done = await run(() => api("POST", `/enrollments/${box.dataset.enr}/modules/${box.dataset.mod}/complete`), "Module validé");
    if (done?.status === "COMPLETED") toast("Formation terminée : l'évaluation est disponible dans l'onglet Certification");
    loadEngineerProgress(engineer);
  }));
}

$("#g-form").onsubmit = (event) => {
  event.preventDefault();
  run(() => loadEngineerProgress(formData(event.target).engineer));
};

/* ---------- UC6 Évaluation et certification ---------- */

function certificateHtml(c) {
  return `<div class="result ok"><strong>Certificat ${esc(c.code)}</strong><br>
    ${esc(c.engineer_id)} · ${esc(c.course_title)} · score ${c.score} % · délivré le ${esc(c.issued_at.slice(0, 10))}</div>`;
}

async function loadAttempts(enrollmentId) {
  const attempts = await api("GET", `/enrollments/${enrollmentId}/attempts`);
  $("#a-attempts").innerHTML = attempts.length ? `<h3 style="margin-top:12px">Tentatives</h3>` + table(
    ["N°", "Score", "Résultat", "Date"],
    attempts.map((a, i) => `<tr><td>${i + 1}</td><td>${a.score} %</td><td>${a.passed ? badge("réussi", "ok") : badge("échoué", "ko")}</td>
      <td>${esc(a.submitted_at.slice(0, 16).replace("T", " "))}</td></tr>`),
  ) : "";
}

$("#a-load").onsubmit = async (event) => {
  event.preventDefault();
  const enrollmentId = formData(event.target).enrollment;
  $("#a-result").innerHTML = "";
  const quiz = await run(async () => {
    const enrollment = await api("GET", `/enrollments/${enrollmentId}`);
    return api("GET", `/courses/${enrollment.course_id}/assessment`);
  });
  if (!quiz) {
    $("#a-quiz").innerHTML = "";
    return;
  }
  $("#a-quiz").innerHTML = `
    <p class="small muted">Score minimal ${quiz.passing_score} % · ${quiz.max_attempts} tentative(s) maximum</p>
    <form id="a-submit">${quiz.questions.map((q) => `
      <div class="quiz-q"><strong>${q.index + 1}. ${esc(q.question)}</strong>
      ${q.choices.map((choice, ci) => `<label><input type="radio" name="q${q.index}" value="${ci}" required> ${esc(choice)}</label>`).join("")}
      </div>`).join("")}
      <button>Soumettre</button></form>`;
  $("#a-submit").onsubmit = async (e) => {
    e.preventDefault();
    const values = formData(e.target);
    const answers = quiz.questions.map((q) => Number(values[`q${q.index}`]));
    const r = await run(() => api("POST", `/enrollments/${enrollmentId}/attempts`, { answers }));
    if (r) {
      $("#a-result").innerHTML = r.passed
        ? certificateHtml(r.certificate)
        : `<div class="result ko">Score ${r.score} % : échec. Tentatives restantes : ${r.attempts_remaining}.</div>`;
    }
    loadAttempts(enrollmentId);
  };
  loadAttempts(enrollmentId);
};

$("#v-form").onsubmit = async (event) => {
  event.preventDefault();
  try {
    const c = await api("GET", `/certificates/${encodeURIComponent(formData(event.target).code.trim())}`);
    $("#v-result").innerHTML = certificateHtml(c);
  } catch (err) {
    $("#v-result").innerHTML = `<div class="result ko">${esc(err.message)}</div>`;
  }
};

$("#ec-form").onsubmit = async (event) => {
  event.preventDefault();
  const list = await run(() => api("GET", `/engineers/${encodeURIComponent(formData(event.target).engineer)}/certificates`));
  if (list) $("#ec-list").innerHTML = list.length ? list.map(certificateHtml).join("") : empty("Aucun certificat.");
};

function parseQuestions(text) {
  return text.split(/\n\s*\n/).map((block) => block.split("\n").map((l) => l.trim()).filter(Boolean))
    .filter((lines) => lines.length).map(([question, ...choices]) => ({
      question,
      choices: choices.map((c) => c.replace(/^\*/, "").trim()),
      answer: Math.max(0, choices.findIndex((c) => c.startsWith("*"))),
    }));
}

$("#q-form").onsubmit = async (event) => {
  event.preventDefault();
  const f = formData(event.target);
  const body = {
    passing_score: Number(f.passing_score), max_attempts: Number(f.max_attempts), questions: parseQuestions(f.questions),
  };
  if (await run(() => api("PUT", `/courses/${f.course_id}/assessment`, body), "QCM enregistré")) $("#q-load").click();
};

$("#q-load").onclick = async () => {
  const courseId = $("#q-form [name=course_id]").value;
  try {
    const q = await api("GET", `/courses/${courseId}/assessment`);
    $("#q-current").innerHTML = `<h3 style="margin-top:12px">QCM actuel (réponses masquées)</h3>
      <p class="small muted">Score minimal ${q.passing_score} % · ${q.max_attempts} tentative(s)</p>
      <ol>${q.questions.map((x) => `<li>${esc(x.question)}<br><span class="muted small">${x.choices.map(esc).join(" / ")}</span></li>`).join("")}</ol>`;
  } catch (err) {
    $("#q-current").innerHTML = empty(err.message);
  }
};

$("#q-delete").onclick = async () => {
  const courseId = $("#q-form [name=course_id]").value;
  if (!confirm("Supprimer le QCM de cette formation ?")) return;
  if ((await run(() => api("DELETE", `/courses/${courseId}/assessment`), "QCM supprimé")) !== undefined) {
    $("#q-current").innerHTML = "";
  }
};

/* ---------- UC8 Statistiques ---------- */

async function loadStats() {
  const [o, top, skills, pass, fill] = await Promise.all([
    api("GET", "/stats/overview"), api("GET", "/stats/top-courses?limit=5"), api("GET", "/stats/skills"),
    api("GET", "/stats/pass-rates"), api("GET", "/stats/sessions-fill?upcoming=true"),
  ]);
  const tile = (value, label) => `<div class="tile"><div class="value">${esc(value)}</div><div class="label">${esc(label)}</div></div>`;
  const s = o.enrollments_by_status;
  $("#st-overview").innerHTML = [
    tile(o.courses, "formations"), tile(o.learning_paths, "parcours"), tile(o.upcoming_sessions, "sessions à venir"),
    tile(s.CONFIRMED + s.COMPLETED, "inscriptions actives"), tile(s.FAILED, "sagas échouées"),
    tile(o.certificates_issued, "certificats délivrés"), tile(`${o.certification_rate} %`, "taux de certification"),
  ].join("");
  const maxTop = Math.max(1, ...top.map((t) => t.enrollments));
  $("#st-top").innerHTML = top.length ? top.map((t) => barRow(t.title, t.enrollments, maxTop)).join("") : empty("Aucune inscription.");
  const maxSkill = Math.max(1, ...skills.map((x) => x.enrollments));
  $("#st-skills").innerHTML = skills.length ? skills.slice(0, 10).map((x) => barRow(x.skill, x.enrollments, maxSkill)).join("") : empty("Aucune donnée.");
  $("#st-pass").innerHTML = table(
    ["Formation", "Candidats", "Certifiés", "Taux", "Score moyen"],
    pass.map((p) => `<tr><td>${esc(p.title)}</td><td>${p.candidates}</td><td>${p.certified}</td><td>${p.pass_rate} %</td><td>${p.average_score} %</td></tr>`),
  );
  $("#st-fill").innerHTML = fill.length ? fill.map((f) => barRow(`${f.start_date} · ${f.course_title}`, f.fill_rate, 100, " %")).join("") : empty("Aucune session à venir.");
}
loaders.stats = () => run(loadStats);

/* ---------- Démarrage ---------- */

(async () => {
  try {
    const config = await fetch("/ui/config").then((r) => r.json());
    API = config.api_prefix;
    const health = await fetch("/health").then((r) => r.json());
    $("#health").outerHTML = badge(`${health.service} ${health.version} : ${health.status}`, health.status === "UP" ? "ok" : "ko");
    await loadEnums();
    await refreshReferences();
    await loadCourses();
  } catch (err) {
    toast(`Service injoignable : ${err.message}`, false);
  }
})();
