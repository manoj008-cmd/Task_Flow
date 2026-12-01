const state = {
  editingId: null,
  tasks: [],
};

const els = {
  form: document.getElementById("task-form"),
  formHeading: document.getElementById("form-heading"),
  taskId: document.getElementById("task-id"),
  title: document.getElementById("title"),
  description: document.getElementById("description"),
  priority: document.getElementById("priority"),
  dueDate: document.getElementById("due-date"),
  submitBtn: document.getElementById("submit-btn"),
  cancelEditBtn: document.getElementById("cancel-edit-btn"),
  feedback: document.getElementById("form-feedback"),
  taskList: document.getElementById("task-list"),
  taskCount: document.getElementById("task-count"),
  emptyState: document.getElementById("empty-state"),
  searchInput: document.getElementById("search-input"),
  filterPriority: document.getElementById("filter-priority"),
  filterStatus: document.getElementById("filter-status"),
  sortBy: document.getElementById("sort-by"),
  healthPill: document.getElementById("health-pill"),
  healthText: document.getElementById("health-text"),
};

function setFeedback(message, type = "") {
  els.feedback.textContent = message;
  els.feedback.className = `form-feedback ${type}`.trim();
}

function resetForm() {
  state.editingId = null;
  els.taskId.value = "";
  els.form.reset();
  els.priority.value = "Medium";
  els.formHeading.textContent = "Create Task";
  els.submitBtn.textContent = "Add Task";
  els.cancelEditBtn.classList.add("hidden");
}

function startEdit(task) {
  state.editingId = task.id;
  els.taskId.value = String(task.id);
  els.title.value = task.title;
  els.description.value = task.description || "";
  els.priority.value = task.priority;
  els.dueDate.value = task.due_date || "";
  els.formHeading.textContent = `Edit Task #${task.id}`;
  els.submitBtn.textContent = "Save Changes";
  els.cancelEditBtn.classList.remove("hidden");
  setFeedback("");
  els.title.focus();
}

async function checkHealth() {
  try {
    const res = await fetch("/health");
    const data = await res.json();
    if (res.ok && data.status === "healthy") {
      els.healthPill.className = "health-pill healthy";
      els.healthText.textContent = `Healthy · DB ${data.database}`;
    } else {
      els.healthPill.className = "health-pill unhealthy";
      els.healthText.textContent = "Unhealthy";
    }
  } catch {
    els.healthPill.className = "health-pill unhealthy";
    els.healthText.textContent = "Health check failed";
  }
}

async function fetchTasks() {
  const params = new URLSearchParams();
  const search = els.searchInput.value.trim();
  if (search) params.set("search", search);
  if (els.filterPriority.value) params.set("priority", els.filterPriority.value);
  if (els.filterStatus.value) params.set("status", els.filterStatus.value);
  if (els.sortBy.value) params.set("sort", els.sortBy.value);

  const query = params.toString();
  const res = await fetch(`/tasks${query ? `?${query}` : ""}`);
  const data = await res.json();
  state.tasks = data.tasks || [];
  renderTasks();
}

function renderTasks() {
  els.taskList.innerHTML = "";
  els.taskCount.textContent = String(state.tasks.length);

  if (state.tasks.length === 0) {
    els.emptyState.classList.remove("hidden");
    return;
  }
  els.emptyState.classList.add("hidden");

  for (const task of state.tasks) {
    const li = document.createElement("li");
    li.className = `task-item ${task.status === "completed" ? "completed" : ""}`;

    const main = document.createElement("div");
    main.className = "task-main";

    const titleRow = document.createElement("div");
    titleRow.className = "task-title-row";

    const titleSpan = document.createElement("span");
    titleSpan.className = "task-title";
    titleSpan.textContent = task.title;
    titleRow.appendChild(titleSpan);

    const priorityBadge = document.createElement("span");
    priorityBadge.className = `badge priority-${task.priority}`;
    priorityBadge.textContent = task.priority;
    titleRow.appendChild(priorityBadge);

    if (task.status === "completed") {
      const statusBadge = document.createElement("span");
      statusBadge.className = "badge status-completed";
      statusBadge.textContent = "Completed";
      titleRow.appendChild(statusBadge);
    }

    main.appendChild(titleRow);

    if (task.description) {
      const desc = document.createElement("p");
      desc.className = "task-desc";
      desc.textContent = task.description;
      main.appendChild(desc);
    }

    const meta = document.createElement("div");
    meta.className = "task-meta";
    meta.textContent = task.due_date ? `Due: ${task.due_date}` : "No due date";
    main.appendChild(meta);

    const actions = document.createElement("div");
    actions.className = "task-actions";

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = "btn btn-secondary btn-small";
    toggleBtn.textContent = task.status === "completed" ? "Reopen" : "Complete";
    toggleBtn.addEventListener("click", () => toggleStatus(task));

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-secondary btn-small";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", () => startEdit(task));

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-danger btn-small";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", () => deleteTask(task.id));

    actions.append(toggleBtn, editBtn, delBtn);
    li.append(main, actions);
    els.taskList.appendChild(li);
  }
}

async function handleSubmit(event) {
  event.preventDefault();
  const payload = {
    title: els.title.value,
    description: els.description.value,
    priority: els.priority.value,
    due_date: els.dueDate.value || null,
  };

  const isEdit = state.editingId !== null;
  const url = isEdit ? `/tasks/${state.editingId}` : "/tasks";
  const method = isEdit ? "PUT" : "POST";

  try {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      setFeedback(data.error || "Request failed.", "error");
      return;
    }
    setFeedback(data.message || "Saved.", "success");
    resetForm();
    await fetchTasks();
  } catch {
    setFeedback("Network error while saving task.", "error");
  }
}

async function toggleStatus(task) {
  const nextStatus = task.status === "completed" ? "pending" : "completed";
  await fetch(`/tasks/${task.id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: nextStatus }),
  });
  await fetchTasks();
}

async function deleteTask(taskId) {
  await fetch(`/tasks/${taskId}`, { method: "DELETE" });
  if (state.editingId === taskId) {
    resetForm();
  }
  await fetchTasks();
}

els.form.addEventListener("submit", handleSubmit);
els.cancelEditBtn.addEventListener("click", resetForm);
els.searchInput.addEventListener("input", fetchTasks);
els.filterPriority.addEventListener("change", fetchTasks);
els.filterStatus.addEventListener("change", fetchTasks);
els.sortBy.addEventListener("change", fetchTasks);

checkHealth();
fetchTasks();
