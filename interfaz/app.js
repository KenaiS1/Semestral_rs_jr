const $ = (selector) => document.querySelector(selector);
const STORAGE_KEY = "heartwise-conversations-v2";
const toast = $("#toast");
let toastTimer;
let activeId = null;
let pending = false;
let apiKey = ""; // Solo memoria de esta pestaña; nunca se persiste.

function notify(message) {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2500);
}

function readThreads() {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(value) ? value : [];
  } catch { return []; }
}
let threads = readThreads();
function saveThreads() {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(threads)); }
  catch { notify("El navegador no permitió guardar el historial local."); }
}
function activeThread() { return threads.find((thread) => thread.id === activeId); }
function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function renderThreadList() {
  const list = $("#threadList");
  list.replaceChildren();
  const sorted = [...threads].sort((a, b) => b.updatedAt - a.updatedAt);
  $("#threadCount").textContent = String(sorted.length);
  if (!sorted.length) {
    list.append(makeElement("div", "no-messages", "Tus consultas aparecerán aquí"));
    return;
  }
  for (const thread of sorted) {
    const button = makeElement("button", `thread-item${thread.id === activeId ? " active" : ""}`, thread.title);
    button.type = "button";
    button.title = thread.title;
    button.addEventListener("click", () => openThread(thread.id));
    list.append(button);
  }
}

function citationCard(citation) {
  const row = makeElement("div", "source-row");
  row.append(makeElement("div", "source-type", "▤"));
  const body = makeElement("div", "source-text");
  body.append(makeElement("strong", "", citation.documento || "Documento del corpus"));
  body.append(makeElement("small", "", `Sección: ${citation.seccion_id || "—"} · ${citation.anio_original || ""}`));
  body.append(makeElement("div", "source-snippet", citation.texto_citado || "Fragmento recuperado del documento."));
  const start = citation.pagina_pdf_inicio;
  const end = citation.pagina_pdf_fin;
  const pages = start ? (end && end !== start ? `pp. ${start}–${end}` : `p. ${start}`) : "Página s/d";
  row.append(body, makeElement("span", "page-badge", pages));
  return row;
}

function assistantMessage(message) {
  const wrapper = makeElement("article", "message-assistant");
  wrapper.append(makeElement("div", "assistant-mark", "✳"));
  const content = makeElement("div", "assistant-content");
  const label = makeElement("div", "assistant-label");
  label.append(document.createTextNode("Heartwise"), makeElement("small", "", "Respuesta de la API"));
  content.append(label);

  const card = makeElement("div", "answer-card");
  const top = makeElement("div", "answer-top");
  const citations = message.citas || [];
  const statusText = message.estado === "respondida" ? `Evidencia encontrada · ${citations.length} cita${citations.length === 1 ? "" : "s"}`
    : message.estado === "emergencia" ? "Aviso de emergencia"
      : message.estado === "bloqueada" ? "Consulta bloqueada por seguridad"
        : message.estado === "error" ? "No se pudo conectar con la API" : "Sin evidencia suficiente";
  const status = makeElement("div", `status${message.estado === "respondida" ? "" : " warning"}`);
  status.append(makeElement("span", "status-dot"), makeElement("span", "", statusText));
  const copy = makeElement("button", "copy-btn message-copy", "Copiar respuesta");
  copy.type = "button";
  copy.addEventListener("click", async () => {
    const refs = citations.map((cite) => `${cite.documento}, p. ${cite.pagina_pdf_inicio ?? "s/d"}`).join("\n");
    try {
      await navigator.clipboard.writeText(`${message.respuesta}${message.aviso ? `\n\n${message.aviso}` : ""}${refs ? `\n\nFuentes:\n${refs}` : ""}`);
      notify("Respuesta copiada.");
    } catch { notify("El navegador no permitió copiar al portapapeles."); }
  });
  top.append(status, copy);

  const body = makeElement("div", "answer-body");
  body.append(makeElement("p", "", message.respuesta || "La API no devolvió texto de respuesta."));
  if (message.aviso) body.append(makeElement("p", "", message.aviso));
  body.append(makeElement("div", "caution", "Información general con fines educativos; no sustituye una evaluación ni las indicaciones de un profesional de salud."));
  card.append(top, body);
  if (citations.length) {
    const sources = makeElement("div", "sources");
    const heading = makeElement("div", "sources-heading");
    heading.append(makeElement("h3", "", "Fuentes consultadas"), makeElement("span", "", `${citations.length} fragmento${citations.length === 1 ? "" : "s"} recuperado${citations.length === 1 ? "" : "s"}`));
    sources.append(heading, ...citations.map(citationCard));
    card.append(sources);
  }
  content.append(card);
  wrapper.append(content);
  return wrapper;
}

function renderConversation(showPending = false) {
  const thread = activeThread();
  if (!thread) return;
  $("#pageTitle").textContent = thread.title;
  const messages = $("#messages");
  messages.replaceChildren();
  thread.messages.forEach((message) => {
    if (message.role === "user") {
      const row = makeElement("div", "message-user");
      row.append(makeElement("div", "user-bubble", message.text));
      messages.append(row);
    } else messages.append(assistantMessage(message));
  });
  if (showPending) {
    const row = makeElement("div", "message-assistant");
    row.append(makeElement("div", "assistant-mark", "✳"));
    const pendingText = makeElement("div", "message-pending", "Consultando HEARTWISE");
    const dots = makeElement("span", "typing-dots");
    dots.append(document.createElement("i"), document.createElement("i"), document.createElement("i"));
    pendingText.append(dots);
    row.append(pendingText);
    messages.append(row);
  }
  renderThreadList();
  requestAnimationFrame(() => { $("#chatScroll").scrollTop = $("#chatScroll").scrollHeight; });
}

function openThread(id) {
  if (!threads.some((thread) => thread.id === id)) return;
  activeId = id;
  document.body.classList.remove("history-open", "dashboard-mode");
  document.body.classList.add("chat-mode");
  $("#consultNav").classList.add("active");
  $("#dashboardNav").classList.remove("active");
  renderConversation();
}
function startNewChat() {
  activeId = null;
  pending = false;
  document.body.classList.remove("history-open", "chat-mode", "dashboard-mode");
  $("#pageTitle").textContent = "Asistente cardiovascular";
  $("#consultNav").classList.add("active");
  $("#dashboardNav").classList.remove("active");
  $("#question").value = "";
  renderThreadList();
  requestAnimationFrame(() => $("#question").focus());
}
function showDashboard() {
  document.body.classList.remove("history-open", "chat-mode");
  document.body.classList.add("dashboard-mode");
  $("#pageTitle").textContent = "Dashboard";
  $("#dashboardNav").classList.add("active");
  $("#consultNav").classList.remove("active");
}

function askForApiKey() {
  if (apiKey) return Promise.resolve(apiKey);
  const modal = $("#apiKeyModal");
  const input = $("#apiKeyInput");
  modal.hidden = false;
  input.value = "";
  input.focus();
  return new Promise((resolve) => {
    const finish = (value) => {
      modal.hidden = true;
      $("#connectApiKey").removeEventListener("click", connect);
      $("#cancelApiKey").removeEventListener("click", cancel);
      modal.removeEventListener("keydown", onKey);
      resolve(value);
    };
    const connect = () => {
      const value = input.value.trim();
      if (!value) { input.focus(); return; }
      apiKey = value;
      finish(value);
    };
    const cancel = () => finish("");
    const onKey = (event) => { if (event.key === "Escape") cancel(); if (event.key === "Enter") connect(); };
    $("#connectApiKey").addEventListener("click", connect);
    $("#cancelApiKey").addEventListener("click", cancel);
    modal.addEventListener("keydown", onKey);
  });
}

async function submitQuestion(input) {
  const query = input.value.trim();
  if (!query || pending) { if (!query) input.focus(); return; }
  const key = await askForApiKey();
  if (!key) return;
  let thread = activeThread();
  if (!thread) {
    thread = { id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, title: query.slice(0, 48), updatedAt: Date.now(), messages: [] };
    threads.unshift(thread);
    activeId = thread.id;
  }
  if (!thread.messages.length) thread.title = query.slice(0, 48);
  thread.messages.push({ role: "user", text: query });
  thread.updatedAt = Date.now();
  saveThreads();
  input.value = "";
  pending = true;
  document.body.classList.add("chat-mode");
  renderConversation(true);
  $("#askBtn").disabled = true;
  $("#chatAskBtn").disabled = true;
  try {
    const response = await fetch("/api/v1/consultas", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": key },
      body: JSON.stringify({ pregunta: query })
    });
    if (response.status === 401) apiKey = "";
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || `La API respondió con error ${response.status}.`);
    thread.messages.push({ role: "assistant", ...data });
  } catch (error) {
    thread.messages.push({ role: "assistant", estado: "error", respuesta: error.message || "No se pudo conectar con la API.", citas: [], aviso: "Verifica que el servicio HEARTWISE esté activo y vuelve a intentarlo." });
  } finally {
    thread.updatedAt = Date.now();
    saveThreads();
    pending = false;
    $("#askBtn").disabled = false;
    $("#chatAskBtn").disabled = false;
    renderConversation();
  }
}

$("#newChatBtn").addEventListener("click", startNewChat);
$("#consultNav").addEventListener("click", startNewChat);
$("#dashboardNav").addEventListener("click", showDashboard);
$("#mobileHistoryBtn").addEventListener("click", () => document.body.classList.toggle("history-open"));
document.addEventListener("click", (event) => {
  if (document.body.classList.contains("history-open") && !event.target.closest("aside") && !event.target.closest("#mobileHistoryBtn")) document.body.classList.remove("history-open");
});
$("#sourcesNav").addEventListener("click", () => notify("Fuentes y páginas aparecen en cada respuesta de la API."));
$("#aboutNav").addEventListener("click", () => notify("Asistente informativo basado en recuperación aumentada del corpus."));
$("#askBtn").addEventListener("click", () => submitQuestion($("#question")));
$("#chatAskBtn").addEventListener("click", () => submitQuestion($("#chatQuestion")));
$("#clearApiKey").addEventListener("click", () => { apiKey = ""; notify("Clave olvidada en esta pestaña."); });
document.querySelectorAll(".suggestion").forEach((button) => button.addEventListener("click", () => {
  $("#question").value = button.dataset.query || button.textContent.trim();
  $("#question").focus();
}));
for (const input of [$("#question"), $("#chatQuestion")]) {
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); submitQuestion(input); }
  });
}
renderThreadList();
