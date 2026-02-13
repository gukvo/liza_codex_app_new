const TOTAL_STEPS = 6;
const UNKNOWN_TAG_MAX_LENGTH = 120;
const DEFAULT_LOCATION_TAG = "GB090-271-0581";
const REPORT_PAGE_SIZE = 12;

const state = {
  currentStep: 1,
  tags: [],
  equipmentUnits: [],
  equipmentDescriptions: {},
  linkedTags: [],
  problems: [],
  records: [],
  recordsPage: 1,
};

const elements = {
  tagFile: document.getElementById("tag-file"),
  uploadTagsBtn: document.getElementById("upload-tags-btn"),
  tagSummary: document.getElementById("tag-summary"),
  stepIndicator: document.getElementById("step-indicator"),
  form: document.getElementById("record-form"),
  equipmentUnit: document.getElementById("equipment-unit"),
  photos: document.getElementById("photos"),
  photoPreview: document.getElementById("photo-preview"),
  equipmentTag: document.getElementById("equipment-tag"),
  equipmentTagList: document.getElementById("equipment-tag-list"),
  equipmentUnknown: document.getElementById("equipment-unknown"),
  unknownTagField: document.getElementById("unknown-tag-field"),
  unknownTagManual: document.getElementById("unknown-tag-manual"),
  problemList: document.getElementById("problem-list"),
  additionalInfo: document.getElementById("additional-info"),
  reviewList: document.getElementById("review-list"),
  backBtn: document.getElementById("back-btn"),
  nextBtn: document.getElementById("next-btn"),
  saveBtn: document.getElementById("save-btn"),
  formMessage: document.getElementById("form-message"),
  recordsBody: document.getElementById("records-body"),
  recordsPrevBtn: document.getElementById("records-prev-btn"),
  recordsNextBtn: document.getElementById("records-next-btn"),
  recordsPageInfo: document.getElementById("records-page-info"),
  refreshTableBtn: document.getElementById("refresh-table-btn"),
  clearTableBtn: document.getElementById("clear-table-btn"),
};

const stepSections = Array.from(document.querySelectorAll(".step"));

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function setMessage(text, type = "") {
  elements.formMessage.textContent = text;
  elements.formMessage.classList.remove("ok", "error");
  if (type) {
    elements.formMessage.classList.add(type);
  }
}

function createOption(value, text) {
  const option = document.createElement("option");
  option.value = value;
  option.textContent = text;
  return option;
}

function createDatalistOption(value, label = "") {
  const option = document.createElement("option");
  option.value = value;
  if (label) {
    option.label = label;
  }
  return option;
}

function availableSensorTags() {
  if (state.linkedTags.length > 0) {
    return state.linkedTags.map((item) => item.code);
  }
  return state.tags;
}

function fillTagSelects() {
  const equipmentInput = elements.equipmentTag;
  const equipmentList = elements.equipmentTagList;
  equipmentList.innerHTML = "";
  const selectedEquipment = elements.equipmentUnit.value;
  const options = state.linkedTags.length > 0
    ? state.linkedTags
    : state.tags.map((code) => ({ code, description: "" }));

  if (!selectedEquipment) {
    equipmentInput.value = "";
    equipmentInput.disabled = true;
    equipmentInput.placeholder = "Сначала выберите оборудование на шаге 1";
    return;
  }

  if (options.length === 0) {
    equipmentInput.value = "";
    equipmentInput.disabled = true;
    equipmentInput.placeholder = "Для выбранного оборудования не найдено привязанных tag";
    return;
  }

  equipmentInput.disabled = elements.equipmentUnknown.checked;
  equipmentInput.placeholder = elements.equipmentUnknown.checked
    ? "Unknown отмечен: можно ввести tag вручную ниже"
    : `Tag для ${selectedEquipment}...`;

  const equipmentOptions = document.createDocumentFragment();
  options.forEach((item) => {
    equipmentOptions.append(createDatalistOption(item.code, item.description));
  });
  equipmentList.append(equipmentOptions);
}

function manualUnknownTagValue() {
  return elements.unknownTagManual.value.trim();
}

function syncUnknownTagMode() {
  const isUnknown = elements.equipmentUnknown.checked;
  elements.unknownTagField.hidden = !isUnknown;
  elements.unknownTagManual.disabled = !isUnknown;

  if (isUnknown) {
    elements.equipmentTag.value = "";
  } else {
    elements.unknownTagManual.value = "";
  }

  fillTagSelects();
}

function fillEquipmentUnits() {
  const select = elements.equipmentUnit;
  select.innerHTML = "";
  select.append(createOption("", "Выберите оборудование"));

  state.equipmentUnits.forEach((code) => {
    const description = state.equipmentDescriptions[code] || "";
    const label = description ? `${code} - ${description}` : code;
    select.append(createOption(code, label));
  });
}

function normalizeTagValue(value) {
  return value.trim().toLowerCase();
}

function resolveTag(value) {
  const sourceTags = availableSensorTags();
  const normalizedInput = normalizeTagValue(value);
  if (!normalizedInput) {
    return "";
  }
  return (
    sourceTags.find((tag) => normalizeTagValue(tag) === normalizedInput) ||
    ""
  );
}

async function loadTags() {
  const response = await fetch("/api/tags");
  const payload = await response.json();
  state.tags = Array.isArray(payload.tags) ? payload.tags : [];
  if (elements.tagSummary) {
    elements.tagSummary.textContent = `Загружено tag-номеров: ${state.tags.length}`;
  }
  fillTagSelects();
}

async function loadEquipmentUnits() {
  const response = await fetch("/api/equipment");
  const payload = await response.json();
  state.equipmentUnits = Array.isArray(payload.equipment) ? payload.equipment : [];
  state.equipmentDescriptions = {};
  if (Array.isArray(payload.equipment_details)) {
    payload.equipment_details.forEach((item) => {
      const code = typeof item?.code === "string" ? item.code.trim() : "";
      if (!code) {
        return;
      }
      state.equipmentDescriptions[code] = typeof item?.description === "string"
        ? item.description.trim()
        : "";
    });
  }
  fillEquipmentUnits();
}

async function loadLinkedTagsForEquipment(equipmentCode) {
  state.linkedTags = [];
  if (!equipmentCode) {
    fillTagSelects();
    return;
  }

  const response = await fetch(
    `/api/equipment/${encodeURIComponent(equipmentCode)}/linked-tags`,
  );
  const payload = await response.json();
  if (!response.ok) {
    setMessage(payload.error || "Не удалось загрузить структуру оборудования.", "error");
    fillTagSelects();
    return;
  }

  state.linkedTags = Array.isArray(payload.linked_tags) ? payload.linked_tags : [];
  fillTagSelects();
}

function renderProblemList() {
  elements.problemList.innerHTML = "";
  const grouped = new Map();
  state.problems.forEach((problem) => {
    const section = problem.section || "Other";
    if (!grouped.has(section)) {
      grouped.set(section, []);
    }
    grouped.get(section).push(problem);
  });

  grouped.forEach((items, section) => {
    const block = document.createElement("section");
    block.className = "problem-section";

    const title = document.createElement("h4");
    title.className = "problem-section-title";
    title.textContent = section;
    block.append(title);

    items.forEach((problem) => {
      const label = document.createElement("label");
      label.className = "problem-item";
      label.innerHTML = `
        <input type="checkbox" value="${escapeHtml(problem.id)}" />
        <div>
          <strong>${escapeHtml(problem.en)}</strong>
          <span>${escapeHtml(problem.ru)}</span>
        </div>
      `;
      block.append(label);
    });

    elements.problemList.append(block);
  });
}

async function loadProblems() {
  const response = await fetch("/api/problems");
  const payload = await response.json();
  state.problems = Array.isArray(payload.problems) ? payload.problems : [];
  renderProblemList();
}

function selectedProblemIds() {
  return Array.from(elements.problemList.querySelectorAll('input[type="checkbox"]:checked')).map(
    (node) => node.value,
  );
}

function renderPhotoPreview() {
  const files = Array.from(elements.photos.files || []).slice(0, 4);
  elements.photoPreview.innerHTML = "";
  files.forEach((file) => {
    const tag = document.createElement("span");
    tag.className = "photo-chip";
    tag.textContent = file.name;
    elements.photoPreview.append(tag);
  });
}

function renderReview() {
  const equipmentUnit = elements.equipmentUnit.value || "n/a";
  const sensorTag = elements.equipmentUnknown.checked
    ? manualUnknownTagValue() || "Unknown / Неизвестно"
    : resolveTag(elements.equipmentTag.value) || "n/a";
  const problems = selectedProblemIds()
    .map((id) => state.problems.find((item) => item.id === id))
    .filter(Boolean)
    .map((item) => `${item.en} / ${item.ru}`);
  const photosCount = Math.min((elements.photos.files || []).length, 4);
  const extra = elements.additionalInfo.value.trim() || "n/a";

  elements.reviewList.innerHTML = `
    <li>Оборудование: ${escapeHtml(equipmentUnit)}</li>
    <li>Tag датчика/прибора: ${escapeHtml(sensorTag)}</li>
    <li>Проблемы: ${escapeHtml(problems.join("; ") || "n/a")}</li>
    <li>Фото: ${photosCount}</li>
    <li>Комментарий: ${escapeHtml(extra)}</li>
  `;
}

function renderStep() {
  stepSections.forEach((section) => {
    const stepNumber = Number(section.dataset.step || "0");
    section.classList.toggle("active", stepNumber === state.currentStep);
  });

  elements.stepIndicator.textContent = `Шаг ${state.currentStep} из ${TOTAL_STEPS}`;
  elements.backBtn.disabled = state.currentStep === 1;
  elements.nextBtn.style.display = state.currentStep === TOTAL_STEPS ? "none" : "inline-flex";
  elements.saveBtn.style.display = state.currentStep === TOTAL_STEPS ? "inline-flex" : "none";

  if (state.currentStep === TOTAL_STEPS) {
    renderReview();
  }
}

function validateStep(step) {
  if (step === 1) {
    const equipmentUnit = elements.equipmentUnit.value;
    if (!state.equipmentUnits.includes(equipmentUnit)) {
      setMessage("Выберите оборудование из списка.", "error");
      return false;
    }
  }

  if (step === 2) {
    const count = (elements.photos.files || []).length;
    if (count < 1 || count > 4) {
      setMessage("Добавьте от 1 до 4 фотографий.", "error");
      return false;
    }
  }

  if (step === 3) {
    if (!elements.equipmentUnknown.checked) {
      const equipmentTag = resolveTag(elements.equipmentTag.value);
      if (!equipmentTag) {
        setMessage("Введите tag прибора из подсказок или отметьте Unknown.", "error");
        return false;
      }
      elements.equipmentTag.value = equipmentTag;
    } else {
      const manualTag = manualUnknownTagValue();
      if (manualTag.length > UNKNOWN_TAG_MAX_LENGTH) {
        setMessage(
          `Ручной tag слишком длинный (максимум ${UNKNOWN_TAG_MAX_LENGTH} символов).`,
          "error",
        );
        return false;
      }
    }
  }

  if (step === 5) {
    const note = elements.additionalInfo.value.trim();
    if (note.length > 2000) {
      setMessage("Доп. информация слишком длинная (максимум 2000 символов).", "error");
      return false;
    }
  }

  if (step === 4) {
    if (selectedProblemIds().length === 0) {
      setMessage("Выберите минимум одну проблему.", "error");
      return false;
    }
  }

  setMessage("");
  return true;
}

function resetFormForNewSession() {
  elements.form.reset();
  state.linkedTags = [];
  elements.equipmentUnknown.checked = false;
  syncUnknownTagMode();
  elements.problemList.querySelectorAll('input[type="checkbox"]').forEach((item) => {
    item.checked = false;
  });
  elements.photoPreview.innerHTML = "";
  state.currentStep = 1;
  fillTagSelects();
  renderStep();
}

function renderPhotoCell(photoFiles) {
  const files = Array.isArray(photoFiles) ? photoFiles.slice(0, 4) : [];
  if (files.length === 0) {
    return '<span class="muted">0 files</span>';
  }

  const tiles = files
    .map((file, index) => {
      const url = `/uploads/${encodeURIComponent(file)}`;
      return `
        <a
          class="report-photo"
          href="${url}"
          target="_blank"
          rel="noopener noreferrer"
          title="${escapeHtml(file)}"
        >
          <img src="${url}" alt="photo ${index + 1}" loading="lazy" />
          <span class="report-photo-index">${index + 1}</span>
        </a>
      `;
    })
    .join("");
  return `<div class="report-photo-grid">${tiles}</div>`;
}

function renderRecords(records) {
  elements.recordsBody.innerHTML = "";
  if (records.length === 0) {
    const row = document.createElement("tr");
    row.innerHTML = '<td colspan="8">Пока нет записей.</td>';
    elements.recordsBody.append(row);
    return;
  }

  records
    .slice()
    .reverse()
    .forEach((record) => {
      const row = document.createElement("tr");
      const problems = (record.problems || []).join("; ");
      const photosHtml = renderPhotoCell(record.photo_files || []);
      const recordId = escapeHtml(record.id || "");
      row.innerHTML = `
        <td>${escapeHtml(record.created_at || "")}</td>
        <td>${escapeHtml(record.location_tag || "")}</td>
        <td>${escapeHtml(record.equipment_unit || "")}</td>
        <td>${escapeHtml(record.equipment_tag || "")}</td>
        <td>${escapeHtml(problems)}</td>
        <td>${escapeHtml(record.additional_info || "")}</td>
        <td>${photosHtml}</td>
        <td>
          <button type="button" class="row-delete-btn" data-record-id="${recordId}">
            Удалить
          </button>
        </td>
      `;
      elements.recordsBody.append(row);
    });
}

function renderRecordsPager(totalRecords) {
  if (!elements.recordsPrevBtn || !elements.recordsNextBtn || !elements.recordsPageInfo) {
    return;
  }
  const totalPages = Math.max(1, Math.ceil(totalRecords / REPORT_PAGE_SIZE));
  const currentPage = Math.min(Math.max(1, state.recordsPage), totalPages);
  state.recordsPage = currentPage;

  const start = totalRecords === 0 ? 0 : (currentPage - 1) * REPORT_PAGE_SIZE + 1;
  const end = Math.min(currentPage * REPORT_PAGE_SIZE, totalRecords);
  elements.recordsPageInfo.textContent = `Показано ${start}-${end} из ${totalRecords} (стр. ${currentPage}/${totalPages})`;
  elements.recordsPrevBtn.disabled = currentPage <= 1;
  elements.recordsNextBtn.disabled = currentPage >= totalPages;
}

function renderRecordsPage() {
  const ordered = state.records.slice().reverse();
  const total = ordered.length;
  const totalPages = Math.max(1, Math.ceil(total / REPORT_PAGE_SIZE));
  if (state.recordsPage > totalPages) {
    state.recordsPage = totalPages;
  }
  if (state.recordsPage < 1) {
    state.recordsPage = 1;
  }

  const start = (state.recordsPage - 1) * REPORT_PAGE_SIZE;
  const pageRecords = ordered.slice(start, start + REPORT_PAGE_SIZE);
  renderRecords(pageRecords);
  renderRecordsPager(total);
}

async function loadRecords() {
  const response = await fetch("/api/records");
  const payload = await response.json();
  state.records = Array.isArray(payload.records) ? payload.records : [];
  renderRecordsPage();
}

async function deleteRecord(recordId) {
  const response = await fetch(`/api/records/${encodeURIComponent(recordId)}`, { method: "DELETE" });
  const payload = await response.json();
  if (!response.ok) {
    setMessage(payload.error || "Не удалось удалить запись.", "error");
    return;
  }
  setMessage("Запись удалена.", "ok");
  await loadRecords();
}

async function clearAllRecords() {
  const response = await fetch("/api/records", { method: "DELETE" });
  const payload = await response.json();
  if (!response.ok) {
    setMessage(payload.error || "Не удалось очистить таблицу.", "error");
    return;
  }
  setMessage(`Таблица очищена. Удалено записей: ${payload.cleared || 0}`, "ok");
  await loadRecords();
}

async function uploadTags() {
  if (!elements.tagFile) {
    return;
  }
  const file = elements.tagFile.files[0];
  if (!file) {
    setMessage("Выберите файл CSV/TXT со списком тэгов.", "error");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch("/api/tags/upload", { method: "POST", body: formData });
  const payload = await response.json();

  if (!response.ok) {
    setMessage(payload.error || "Не удалось загрузить список тэгов.", "error");
    return;
  }

  state.tags = payload.tags || [];
  setMessage(`Список обновлен. Добавлено тэгов: ${payload.count}`, "ok");
  fillTagSelects();
}

async function submitRecord() {
  if (![1, 2, 3, 4, 5].every((step) => validateStep(step))) {
    return;
  }

  const equipmentTag = resolveTag(elements.equipmentTag.value);
  const manualUnknownTag = manualUnknownTagValue();
  const formData = new FormData();
  formData.append("location_tag", DEFAULT_LOCATION_TAG);
  formData.append("equipment_unit", elements.equipmentUnit.value);
  formData.append("unknown_tag", elements.equipmentUnknown.checked ? "true" : "false");
  if (!elements.equipmentUnknown.checked) {
    formData.append("equipment_tag", equipmentTag);
  } else {
    formData.append("unknown_tag_text", manualUnknownTag);
  }
  formData.append("problems", JSON.stringify(selectedProblemIds()));
  formData.append("additional_info", elements.additionalInfo.value);

  Array.from(elements.photos.files || [])
    .slice(0, 4)
    .forEach((file) => formData.append("photos", file));

  const response = await fetch("/api/records", { method: "POST", body: formData });
  const payload = await response.json();
  if (!response.ok) {
    setMessage(payload.error || "Не удалось сохранить запись.", "error");
    return;
  }

  setMessage("Запись сохранена. Можно начинать новую сессию.", "ok");
  state.recordsPage = 1;
  await loadRecords();
  resetFormForNewSession();
}

if (elements.uploadTagsBtn) {
  elements.uploadTagsBtn.addEventListener("click", () => {
    uploadTags().catch(() => setMessage("Ошибка загрузки файла.", "error"));
  });
}

elements.equipmentUnknown.addEventListener("change", syncUnknownTagMode);

elements.equipmentUnit.addEventListener("change", () => {
  elements.equipmentTag.value = "";
  loadLinkedTagsForEquipment(elements.equipmentUnit.value).catch(() =>
    setMessage("Ошибка загрузки связанных tag.", "error"),
  );
});

[elements.equipmentTag].forEach((input) => {
  input.addEventListener("change", () => {
    const resolved = resolveTag(input.value);
    if (resolved) {
      input.value = resolved;
    }
  });
});

elements.photos.addEventListener("change", renderPhotoPreview);

elements.nextBtn.addEventListener("click", () => {
  if (!validateStep(state.currentStep)) {
    return;
  }
  state.currentStep += 1;
  renderStep();
});

elements.backBtn.addEventListener("click", () => {
  state.currentStep = Math.max(1, state.currentStep - 1);
  renderStep();
});

elements.refreshTableBtn.addEventListener("click", () => {
  loadRecords().catch(() => setMessage("Ошибка обновления таблицы.", "error"));
});

if (elements.recordsPrevBtn) {
  elements.recordsPrevBtn.addEventListener("click", () => {
    state.recordsPage = Math.max(1, state.recordsPage - 1);
    renderRecordsPage();
  });
}

if (elements.recordsNextBtn) {
  elements.recordsNextBtn.addEventListener("click", () => {
    state.recordsPage += 1;
    renderRecordsPage();
  });
}

elements.clearTableBtn.addEventListener("click", () => {
  const confirmed = window.confirm("Удалить все строки отчета и все сохраненные фото?");
  if (!confirmed) {
    return;
  }
  clearAllRecords().catch(() => setMessage("Ошибка очистки таблицы.", "error"));
});

elements.recordsBody.addEventListener("click", (event) => {
  const target = event.target;
  if (!(target instanceof Element)) {
    return;
  }
  const button = target.closest(".row-delete-btn");
  if (!(button instanceof HTMLButtonElement)) {
    return;
  }
  const recordId = button.dataset.recordId || "";
  if (!recordId) {
    return;
  }
  const confirmed = window.confirm("Удалить выбранную строку отчета?");
  if (!confirmed) {
    return;
  }
  deleteRecord(recordId).catch(() => setMessage("Ошибка удаления строки.", "error"));
});

elements.form.addEventListener("submit", (event) => {
  event.preventDefault();
  submitRecord().catch(() => setMessage("Ошибка сохранения.", "error"));
});

Promise.all([loadTags(), loadEquipmentUnits(), loadProblems(), loadRecords()])
  .then(() => {
    loadLinkedTagsForEquipment(elements.equipmentUnit.value).catch(() => {
      setMessage("Ошибка загрузки связанных tag.", "error");
    });
    renderStep();
  })
  .catch(() => {
    setMessage("Не удалось загрузить начальные данные.", "error");
    renderStep();
  });
