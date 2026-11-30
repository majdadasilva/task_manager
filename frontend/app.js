"use strict";

const API_BASE = "/api";

const PRIORITY_LABELS = { high: "Haute", medium: "Moyenne", low: "Basse" };
const STATUS_LABELS = { todo: "À faire", in_progress: "En cours", done: "Terminée" };
const NEXT_STATUS = {
  todo: { value: "in_progress", label: "Démarrer la tâche", icon: "▶" },
  in_progress: { value: "done", label: "Marquer comme terminée", icon: "✓" },
  done: { value: "todo", label: "Rouvrir la tâche", icon: "↺" },
};

const state = {
  tasks: [],
  filters: { q: "", status: "all", priority: "all", sort: "created_desc" },
  editingId: null,
  pendingDeleteId: null,
};

const $ = (id) => document.getElementById(id);

const els = {
  list: $("task-list"),
  emptyState: $("empty-state"),
  emptyTitle: $("empty-title"),
  emptyText: $("empty-text"),
  emptyAction: $("empty-action"),
  resultCount: $("result-count"),
  statTotal: $("stat-total"),
  statTodo: $("stat-todo"),
  statProgress: $("stat-progress"),
  statDone: $("stat-done"),
  search: $("search"),
  filterStatus: $("filter-status"),
  filterPriority: $("filter-priority"),
  sort: $("sort"),
  resetFilters: $("reset-filters"),
  newTask: $("new-task"),
  themeToggle: $("theme-toggle"),
  taskDialog: $("task-dialog"),
  taskForm: $("task-form"),
  dialogTitle: $("dialog-title"),
  submitTask: $("submit-task"),
  closeDialog: $("close-dialog"),
  cancelDialog: $("cancel-dialog"),
  fieldTitle: $("field-title"),
  fieldDescription: $("field-description"),
  fieldPriority: $("field-priority"),
  fieldStatus: $("field-status"),
  fieldDue: $("field-due"),
  formError: $("form-error"),
  confirmDialog: $("confirm-dialog"),
  confirmText: $("confirm-text"),
  confirmCancel: $("confirm-cancel"),
  confirmOk: $("confirm-ok"),
  toastRegion: $("toast-region"),
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    });
  } catch (error) {
    throw new Error("Impossible de contacter le serveur. Vérifiez qu'il est bien lancé.");
  }

  let data = null;
  if (response.status !== 204) {
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
  }
  if (!response.ok) {
    throw new Error(data?.error || `Erreur inattendue (${response.status}).`);
  }
  return data;
}

function queryString() {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(state.filters)) {
    if (value && value !== "all") params.set(key, value);
  }
  const serialized = params.toString();
  return serialized ? `?${serialized}` : "";
}

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}

function isOverdue(task) {
  if (!task.due_date || task.status === "done") return false;
  return task.due_date < new Date().toISOString().slice(0, 10);
}

function buildTaskCard(task) {
  const card = el(
    "article",
    `task-card priority-${task.priority}${task.status === "done" ? " is-done" : ""}`
  );
  card.dataset.id = task.id;

  const bar = el("div", "priority-bar");
  const body = el("div", "task-body");

  const top = el("div", "task-top");
  top.append(el("h3", "task-title", task.title));
  const badges = el("div", "badges");
  badges.append(
    el("span", `badge badge-priority ${task.priority}`, PRIORITY_LABELS[task.priority] || task.priority),
    el("span", `badge badge-status ${task.status}`, STATUS_LABELS[task.status] || task.status)
  );
  top.append(badges);

  const description = el(
    "p",
    `task-description${task.description ? "" : " muted"}`,
    task.description || "Aucune description"
  );

  const meta = el("div", "task-meta");
  if (task.due_date) {
    const overdue = isOverdue(task);
    meta.append(
      el(
        "span",
        `meta-item${overdue ? " overdue" : ""}`,
        `${overdue ? "⚠ En retard · " : "📅 Échéance : "}${formatDate(task.due_date)}`
      )
    );
  }
  if (task.created_at) {
    meta.append(el("span", "meta-item", `Créée le ${formatDate(task.created_at)}`));
  }

  body.append(top, description, meta);

  const actions = el("div", "task-actions");
  const next = NEXT_STATUS[task.status] || NEXT_STATUS.todo;

  const statusButton = el("button", "icon-btn", next.icon);
  statusButton.type = "button";
  statusButton.title = next.label;
  statusButton.setAttribute("aria-label", next.label);
  statusButton.addEventListener("click", () =>
    updateTask(task.id, { status: next.value }, "Statut mis à jour.")
  );

  const editButton = el("button", "icon-btn", "✎");
  editButton.type = "button";
  editButton.title = "Modifier la tâche";
  editButton.setAttribute("aria-label", "Modifier la tâche");
  editButton.addEventListener("click", () => openTaskDialog(task));

  const deleteButton = el("button", "icon-btn danger", "🗑");
  deleteButton.type = "button";
  deleteButton.title = "Supprimer la tâche";
  deleteButton.setAttribute("aria-label", "Supprimer la tâche");
  deleteButton.addEventListener("click", () => confirmDelete(task));

  actions.append(statusButton, editButton, deleteButton);
  card.append(bar, body, actions);
  return card;
}

function renderTasks() {
  els.list.replaceChildren();
  const tasks = state.tasks;
  const count = tasks.length;
  els.resultCount.textContent = `${count} tâche${count > 1 ? "s" : ""}`;

  els.emptyState.hidden = count > 0;
  if (count === 0) {
    const filtered = Object.values(state.filters).some(
      (value) => value && value !== "all"
    );
    els.emptyTitle.textContent = filtered
      ? "Aucun résultat"
      : "Aucune tâche pour le moment";
    els.emptyText.textContent = filtered
      ? "Essayez de modifier vos filtres ou votre recherche."
      : "Créez votre première tâche pour commencer.";
    els.emptyAction.hidden = filtered;
    return;
  }

  const fragment = document.createDocumentFragment();
  for (const task of tasks) fragment.append(buildTaskCard(task));
  els.list.append(fragment);
}

function renderStats(stats) {
  els.statTotal.textContent = stats.total;
  els.statTodo.textContent = stats.todo;
  els.statProgress.textContent = stats.in_progress;
  els.statDone.textContent = stats.done;
}

async function loadAll() {
  try {
    const [tasks, stats] = await Promise.all([
      request(`/tasks${queryString()}`),
      request("/stats"),
    ]);
    state.tasks = tasks;
    renderTasks();
    renderStats(stats);
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function updateTask(id, fields, successMessage = "Tâche mise à jour.") {
  try {
    await request(`/tasks/${id}`, { method: "PATCH", body: JSON.stringify(fields) });
    showToast(successMessage, "success");
    await loadAll();
  } catch (error) {
    showToast(error.message, "error");
  }
}

function openTaskDialog(task = null) {
  state.editingId = task ? task.id : null;
  els.taskForm.reset();
  els.formError.hidden = true;
  els.formError.textContent = "";
  els.dialogTitle.textContent = task ? "Modifier la tâche" : "Nouvelle tâche";
  els.submitTask.textContent = task ? "Enregistrer" : "Créer la tâche";

  if (task) {
    els.fieldTitle.value = task.title;
    els.fieldDescription.value = task.description || "";
    els.fieldPriority.value = task.priority;
    els.fieldStatus.value = task.status;
    els.fieldDue.value = task.due_date || "";
  } else {
    els.fieldPriority.value = "medium";
    els.fieldStatus.value = "todo";
  }

  els.taskDialog.showModal();
  els.fieldTitle.focus();
}

function confirmDelete(task) {
  state.pendingDeleteId = task.id;
  els.confirmText.textContent = `Supprimer « ${task.title} » ? Cette action est irréversible.`;
  els.confirmDialog.showModal();
}

function showToast(message, type = "info") {
  const toast = el("div", `toast ${type}`, message);
  els.toastRegion.append(toast);
  window.setTimeout(() => {
    toast.classList.add("hide");
    window.setTimeout(() => toast.remove(), 260);
  }, 3500);
}

function initTheme() {
  const saved = localStorage.getItem("tm-theme");
  if (saved === "dark" || saved === "light") {
    document.documentElement.dataset.theme = saved;
  }
  updateThemeIcon();
}

function currentTheme() {
  return document.documentElement.dataset.theme ||
    (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}

function updateThemeIcon() {
  els.themeToggle.textContent = currentTheme() === "dark" ? "☀️" : "🌙";
}

function resetFilters() {
  state.filters = { q: "", status: "all", priority: "all", sort: "created_desc" };
  els.search.value = "";
  els.filterStatus.value = "all";
  els.filterPriority.value = "all";
  els.sort.value = "created_desc";
  loadAll();
}

function bindEvents() {
  els.newTask.addEventListener("click", () => openTaskDialog());
  els.emptyAction.addEventListener("click", () => openTaskDialog());

  els.closeDialog.addEventListener("click", () => els.taskDialog.close());
  els.cancelDialog.addEventListener("click", () => els.taskDialog.close());
  els.confirmCancel.addEventListener("click", () => els.confirmDialog.close());

  let searchTimer;
  els.search.addEventListener("input", (event) => {
    window.clearTimeout(searchTimer);
    const value = event.target.value;
    searchTimer = window.setTimeout(() => {
      state.filters.q = value.trim();
      loadAll();
    }, 250);
  });

  els.filterStatus.addEventListener("change", (event) => {
    state.filters.status = event.target.value;
    loadAll();
  });
  els.filterPriority.addEventListener("change", (event) => {
    state.filters.priority = event.target.value;
    loadAll();
  });
  els.sort.addEventListener("change", (event) => {
    state.filters.sort = event.target.value;
    loadAll();
  });
  els.resetFilters.addEventListener("click", resetFilters);

  els.taskForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = {
      title: els.fieldTitle.value,
      description: els.fieldDescription.value,
      priority: els.fieldPriority.value,
      status: els.fieldStatus.value,
      due_date: els.fieldDue.value || null,
    };

    const wasEditing = Boolean(state.editingId);
    els.submitTask.disabled = true;
    try {
      if (wasEditing) {
        await request(`/tasks/${state.editingId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      } else {
        await request("/tasks", { method: "POST", body: JSON.stringify(payload) });
      }
      els.taskDialog.close();
      showToast(wasEditing ? "Tâche mise à jour." : "Tâche créée.", "success");
      await loadAll();
    } catch (error) {
      els.formError.textContent = error.message;
      els.formError.hidden = false;
    } finally {
      els.submitTask.disabled = false;
    }
  });

  els.confirmOk.addEventListener("click", async () => {
    if (!state.pendingDeleteId) return;
    els.confirmOk.disabled = true;
    try {
      await request(`/tasks/${state.pendingDeleteId}`, { method: "DELETE" });
      els.confirmDialog.close();
      showToast("Tâche supprimée.", "success");
      await loadAll();
    } catch (error) {
      showToast(error.message, "error");
    } finally {
      els.confirmOk.disabled = false;
      state.pendingDeleteId = null;
    }
  });

  els.themeToggle.addEventListener("click", () => {
    const next = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("tm-theme", next);
    updateThemeIcon();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "n" || event.ctrlKey || event.metaKey || event.altKey) return;
    const tag = document.activeElement?.tagName;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(tag)) return;
    if (els.taskDialog.open || els.confirmDialog.open) return;
    event.preventDefault();
    openTaskDialog();
  });
}

initTheme();
bindEvents();
loadAll();
