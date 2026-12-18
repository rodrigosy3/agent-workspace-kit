/* ==========================================================================
   Agent Workspace Launcher — Lógica SPA y puente window.pywebview.api
   ========================================================================== */

(() => {
  "use strict";

  const INVALID_WIN_CHARS = /[<>:"/\\|?*\x00-\x1f]/;
  const RESERVED_WIN_NAMES = new Set([
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
  ]);

  const state = {
    config: {
      repo_url: "",
      last_parent_dir: "",
      theme: "system",
      opacity_level: 0.84,
    },
    sync: {
      status: "unconfigured",
      repo_url: "",
      has_cache: false,
      offline_available: false,
      commit_hash: "",
      commit_date: "",
      message: "",
    },
    catalog: {
      has_agents_md: false,
      roles_count: 0,
      base_skills_count: 0,
      vault_skills_count: 0,
      categories: [],
      skills: [],
    },
    window: {
      on_top: false,
      translucent: false,
    },
    form: {
      project_name: "",
      parent_dir: "",
      run_git_init: true,
      selected_skills: new Set(),
      search_query: "",
      validation: {
        valid: false,
        name_error: "",
        parent_error: "",
        target_error: "",
        target_path: "",
      },
    },
    ui: {
      isSyncing: false,
      isCreating: false,
      settingsOpen: false,
      draftTheme: "system",
      lastCreatedPath: null,
      hadConnectError: false,
    },
  };

  // Referencias DOM
  const el = {
    themeMeta: document.getElementById("theme-color-meta"),
    statusPill: document.getElementById("status-pill"),
    statusText: document.getElementById("status-text"),
    btnSync: document.getElementById("btn-sync"),
    btnPin: document.getElementById("btn-pin"),
    btnTranslucent: document.getElementById("btn-translucent"),
    btnTheme: document.getElementById("btn-theme"),
    btnSettings: document.getElementById("btn-settings"),

    offlineBanner: document.getElementById("offline-banner"),
    offlineBannerText: document.getElementById("offline-banner-text"),

    viewEmpty: document.getElementById("view-empty"),
    emptyForm: document.getElementById("empty-repo-form"),
    emptyRepoUrl: document.getElementById("empty-repo-url"),
    emptyRepoError: document.getElementById("empty-repo-error"),
    btnEmptyConnect: document.getElementById("btn-empty-connect"),
    btnEmptyConnectLabel: document.getElementById("btn-empty-connect-label"),

    viewWorkspace: document.getElementById("view-workspace"),
    inputProjectName: document.getElementById("input-project-name"),
    errorProjectName: document.getElementById("error-project-name"),
    inputParentDir: document.getElementById("input-parent-dir"),
    btnBrowse: document.getElementById("btn-browse"),
    errorParentDir: document.getElementById("error-parent-dir"),
    pathPreviewBox: document.getElementById("path-preview-box"),
    pathPreviewValue: document.getElementById("path-preview-value"),
    successTargetPath: document.getElementById("success-target-path"),
    errorTargetPath: document.getElementById("error-target-path"),
    toggleGitInit: document.getElementById("toggle-git-init"),

    summaryAgents: document.getElementById("summary-agents"),
    summaryRolesCount: document.getElementById("summary-roles-count"),
    summaryBaseSkillsCount: document.getElementById("summary-base-skills-count"),

    selectionCounter: document.getElementById("selection-counter"),
    inputSkillSearch: document.getElementById("input-skill-search"),
    btnClearSearch: document.getElementById("btn-clear-search"),
    btnSelectAll: document.getElementById("btn-select-all"),
    btnClearAll: document.getElementById("btn-clear-all"),
    catalogList: document.getElementById("catalog-list"),

    actionBar: document.getElementById("action-bar"),
    feedbackIdle: document.getElementById("feedback-idle"),
    feedbackSuccess: document.getElementById("feedback-success"),
    successText: document.getElementById("success-text"),
    btnOpenFolder: document.getElementById("btn-open-folder"),
    btnCreateAnother: document.getElementById("btn-create-another"),
    feedbackError: document.getElementById("feedback-error"),
    btnCreateProject: document.getElementById("btn-create-project"),
    btnCreateLabel: document.getElementById("btn-create-label"),

    settingsBackdrop: document.getElementById("settings-backdrop"),
    settingsSheet: document.getElementById("settings-sheet"),
    btnCloseSettings: document.getElementById("btn-close-settings"),
    btnCancelSettings: document.getElementById("btn-cancel-settings"),
    settingsForm: document.getElementById("settings-form"),
    settingsRepoUrl: document.getElementById("settings-repo-url"),
    settingsRepoError: document.getElementById("settings-repo-error"),
    settingsOpacity: document.getElementById("settings-opacity"),
    settingsOpacityValue: document.getElementById("settings-opacity-value"),
    settingsCommitMeta: document.getElementById("settings-commit-meta"),
    btnSaveSettings: document.getElementById("btn-save-settings"),
    btnSaveSettingsLabel: document.getElementById("btn-save-settings-label"),
    segmentButtons: Array.from(document.querySelectorAll(".segment-btn")),
  };

  let validationTimer = null;
  let lastTriggerBeforeSheet = null;
  const mediaDark = window.matchMedia("(prefers-color-scheme: dark)");

  function getApi() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function formatCommitDate(isoDate) {
    if (!isoDate) return "";
    try {
      const date = new Date(isoDate);
      if (Number.isNaN(date.getTime())) return "";
      return new Intl.DateTimeFormat("es", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
    } catch {
      return "";
    }
  }

  function resolveEffectiveTheme(themePref) {
    if (themePref === "dark" || themePref === "light") {
      return themePref;
    }
    return mediaDark.matches ? "dark" : "light";
  }

  function applyTheme(themePref) {
    const effective = resolveEffectiveTheme(themePref);
    document.documentElement.dataset.theme = effective;
    el.themeMeta.setAttribute("content", effective === "dark" ? "#1C1C1E" : "#F5F5F7");
  }

  function applyTranslucentClass(enabled) {
    document.documentElement.dataset.translucent = enabled ? "true" : "false";
    el.btnTranslucent.setAttribute("aria-pressed", enabled ? "true" : "false");
  }

  function setButtonLoading(button, labelEl, isLoading, loadingText, idleText) {
    const spinner = button.querySelector(".btn-spinner");
    button.disabled = isLoading;
    if (spinner) {
      spinner.classList.toggle("hidden", !isLoading);
    }
    if (labelEl) {
      labelEl.textContent = isLoading ? loadingText : idleText;
    }
  }

  /* ========================================================================
     Renderizado de Estado Global
     ======================================================================== */

  function renderToolbar() {
    const { sync, window: win } = state;

    el.btnPin.setAttribute("aria-pressed", win.on_top ? "true" : "false");
    applyTranslucentClass(win.translucent);
    el.btnSync.classList.toggle("is-spinning", state.ui.isSyncing);
    el.btnSync.disabled = state.ui.isSyncing || !state.config.repo_url;

    const formattedDate = formatCommitDate(sync.commit_date);

    if (state.ui.isSyncing) {
      el.statusPill.dataset.state = "neutral";
      el.statusText.textContent = "Sincronizando…";
      el.statusPill.title = "Sincronizando repositorio Git…";
    } else if (sync.status === "synced") {
      el.statusPill.dataset.state = "synced";
      el.statusText.textContent = sync.commit_hash
        ? `Sincronizado · ${sync.commit_hash}`
        : "Sincronizado";
      el.statusPill.title = formattedDate
        ? `Último commit: ${sync.commit_hash} (${formattedDate})`
        : "Repositorio sincronizado";
    } else if (sync.has_cache && (sync.status === "error" || sync.status === "offline")) {
      el.statusPill.dataset.state = "offline";
      el.statusText.textContent = sync.commit_hash
        ? `Caché local · ${sync.commit_hash}`
        : "Caché local";
      el.statusPill.title = sync.message || "Trabajando en modo offline con la última caché válida.";
    } else if (sync.status === "error") {
      el.statusPill.dataset.state = "error";
      el.statusText.textContent = "Error de conexión";
      el.statusPill.title = sync.message || "No se pudo conectar con el repositorio.";
    } else {
      el.statusPill.dataset.state = "neutral";
      el.statusText.textContent = "Sin repositorio";
      el.statusPill.title = "Configura una URL de GitHub para comenzar.";
    }

    // Banner offline si falló la red pero hay caché válida
    if (!state.ui.isSyncing && sync.status === "error" && sync.has_cache) {
      el.offlineBannerText.textContent = `Modo offline: ${sync.message} Puedes crear proyectos usando la caché local.`;
      el.offlineBanner.classList.remove("hidden");
    } else {
      el.offlineBanner.classList.add("hidden");
    }
  }

  function renderViews() {
    const showWorkspace = Boolean(state.sync.has_cache);

    el.viewEmpty.classList.toggle("hidden", showWorkspace);
    el.viewWorkspace.classList.toggle("hidden", !showWorkspace);
    el.actionBar.classList.toggle("hidden", !showWorkspace);

    if (!showWorkspace) {
      if (state.config.repo_url && !el.emptyRepoUrl.value) {
        el.emptyRepoUrl.value = state.config.repo_url;
      }
      if (state.sync.status === "error" && state.sync.message) {
        state.ui.hadConnectError = true;
        el.emptyRepoError.textContent = state.sync.message;
        el.emptyRepoError.classList.remove("hidden");
        el.emptyRepoUrl.setAttribute("aria-invalid", "true");
        el.btnEmptyConnectLabel.textContent = "Reintentar";
      } else {
        state.ui.hadConnectError = false;
        el.emptyRepoError.classList.add("hidden");
        el.emptyRepoUrl.removeAttribute("aria-invalid");
        el.btnEmptyConnectLabel.textContent = "Conectar y sincronizar";
      }
      return;
    }

    // Resumen base del kit
    el.summaryAgents.textContent = state.catalog.has_agents_md ? "AGENTS.md" : "Falta";
    el.summaryRolesCount.textContent = String(state.catalog.roles_count || 0);
    el.summaryBaseSkillsCount.textContent = String(state.catalog.base_skills_count || 0);

    renderCatalog();
    renderValidation();
  }

  function getFilteredCategories() {
    const q = state.form.search_query.trim().toLowerCase();
    const categories = state.catalog.categories || [];
    if (!q) return categories;

    const filtered = [];
    for (const cat of categories) {
      const catMatches = cat.name.toLowerCase().includes(q);
      const matchingSkills = catMatches
        ? cat.skills
        : cat.skills.filter(
            (s) =>
              s.name.toLowerCase().includes(q) ||
              s.id.toLowerCase().includes(q) ||
              s.description.toLowerCase().includes(q)
          );
      if (matchingSkills.length > 0) {
        filtered.push({ name: cat.name, skills: matchingSkills });
      }
    }
    return filtered;
  }

  function renderCatalog() {
    const validIds = new Set((state.catalog.skills || []).map((s) => s.id));
    for (const id of Array.from(state.form.selected_skills)) {
      if (!validIds.has(id)) {
        state.form.selected_skills.delete(id);
      }
    }

    const count = state.form.selected_skills.size;
    el.selectionCounter.textContent = count === 1 ? "1 seleccionada" : `${count} seleccionadas`;

    const allSkillsCount = (state.catalog.skills || []).length;
    el.btnSelectAll.disabled = allSkillsCount === 0;
    el.btnClearAll.disabled = count === 0;
    el.btnClearSearch.classList.toggle("hidden", !state.form.search_query);

    const categories = getFilteredCategories();
    el.catalogList.textContent = "";

    if (allSkillsCount === 0) {
      const empty = document.createElement("div");
      empty.className = "catalog-empty";
      empty.textContent = "No hay skills opcionales dentro de kit/vault/ en este repositorio.";
      el.catalogList.appendChild(empty);
      return;
    }

    if (categories.length === 0) {
      const empty = document.createElement("div");
      empty.className = "catalog-empty";
      empty.textContent = `Sin coincidencias para “${state.form.search_query.trim()}”.`;
      el.catalogList.appendChild(empty);
      return;
    }

    const fragment = document.createDocumentFragment();
    for (const category of categories) {
      const group = document.createElement("section");
      group.className = "category-group";

      const heading = document.createElement("div");
      heading.className = "category-heading";

      const titleSpan = document.createElement("span");
      titleSpan.textContent = category.name;

      const countSpan = document.createElement("span");
      countSpan.className = "category-count";
      countSpan.textContent = String(category.skills.length);

      heading.append(titleSpan, countSpan);
      group.appendChild(heading);

      const list = document.createElement("div");
      list.className = "skill-items";

      for (const skill of category.skills) {
        const isSelected = state.form.selected_skills.has(skill.id);

        const row = document.createElement("label");
        row.className = "skill-row";
        row.dataset.selected = isSelected ? "true" : "false";

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.className = "skill-checkbox";
        checkbox.checked = isSelected;
        checkbox.value = skill.id;
        checkbox.addEventListener("change", () => {
          if (checkbox.checked) {
            state.form.selected_skills.add(skill.id);
          } else {
            state.form.selected_skills.delete(skill.id);
          }
          row.dataset.selected = checkbox.checked ? "true" : "false";
          const nextCount = state.form.selected_skills.size;
          el.selectionCounter.textContent =
            nextCount === 1 ? "1 seleccionada" : `${nextCount} seleccionadas`;
          el.btnClearAll.disabled = nextCount === 0;
        });

        const body = document.createElement("span");
        body.className = "skill-body";

        const nameLine = document.createElement("span");
        nameLine.className = "skill-name-line";

        const nameEl = document.createElement("span");
        nameEl.className = "skill-name";
        nameEl.setAttribute("translate", "no");
        nameEl.textContent = skill.name;

        nameLine.appendChild(nameEl);

        const descEl = document.createElement("span");
        descEl.className = "skill-desc";
        descEl.textContent = skill.description;

        body.append(nameLine, descEl);
        row.append(checkbox, body);
        list.appendChild(row);
      }

      group.appendChild(list);
      fragment.appendChild(group);
    }

    el.catalogList.appendChild(fragment);
  }

  /* ========================================================================
     Validación en Vivo de Nombre y Ruta
     ======================================================================== */

  function localValidateName(name) {
    const cleaned = (name || "").trim();
    if (!cleaned) return "";
    if (cleaned === "." || cleaned === "..") {
      return "El nombre del proyecto no puede ser '.' ni '..'.";
    }
    if (INVALID_WIN_CHARS.test(cleaned)) {
      return 'El nombre contiene caracteres inválidos en Windows (< > : " / \\ | ? *).';
    }
    if (cleaned.endsWith(".") || cleaned.endsWith(" ")) {
      return "El nombre no puede terminar en punto ni en espacio.";
    }
    const stem = cleaned.split(".")[0].toUpperCase();
    if (RESERVED_WIN_NAMES.has(stem)) {
      return `“${cleaned}” es un nombre reservado por Windows. Elige otro.`;
    }
    return "";
  }

  function normalizePathForCompare(pathValue) {
    return (pathValue || "").trim().replace(/\//g, "\\").replace(/\\+$/, "").toLowerCase();
  }

  function joinPreviewPath(parentDir, projectName) {
    const parent = (parentDir || "").trim();
    const name = (projectName || "").trim();
    if (!parent && !name) return "Selecciona una ubicación y un nombre…";
    if (!parent) return `<ubicación>\\${name}`;
    if (!name) return parent;
    const sep = parent.endsWith("\\") || parent.endsWith("/") ? "" : "\\";
    return `${parent}${sep}${name}`;
  }

  function renderValidation() {
    const { project_name, parent_dir, validation } = state.form;
    const cleanedName = project_name.trim();
    const cleanedParent = parent_dir.trim();
    const resolvedPath = validation.target_path || joinPreviewPath(cleanedParent, cleanedName);

    const isJustCreatedTarget = Boolean(
      state.ui.lastCreatedPath &&
      cleanedName &&
      cleanedParent &&
      normalizePathForCompare(resolvedPath) === normalizePathForCompare(state.ui.lastCreatedPath)
    );

    const showNameError = Boolean(cleanedName && validation.name_error && !isJustCreatedTarget);
    el.errorProjectName.textContent = showNameError ? validation.name_error : "";
    el.errorProjectName.classList.toggle("hidden", !showNameError);
    el.inputProjectName.setAttribute("aria-invalid", showNameError ? "true" : "false");

    const showParentError = Boolean(cleanedParent && validation.parent_error && !isJustCreatedTarget);
    el.errorParentDir.textContent = showParentError ? validation.parent_error : "";
    el.errorParentDir.classList.toggle("hidden", !showParentError);

    const showTargetError = Boolean(validation.target_error && !isJustCreatedTarget);
    el.errorTargetPath.textContent = showTargetError ? validation.target_error : "";
    el.errorTargetPath.classList.toggle("hidden", !showTargetError);

    el.successTargetPath.textContent = isJustCreatedTarget
      ? "Proyecto creado correctamente en esta ruta."
      : "";
    el.successTargetPath.classList.toggle("hidden", !isJustCreatedTarget);

    el.pathPreviewValue.textContent = resolvedPath;
    el.pathPreviewBox.dataset.created = isJustCreatedTarget ? "true" : "false";
    el.pathPreviewBox.dataset.invalid =
      !isJustCreatedTarget && (showNameError || showParentError || showTargetError)
        ? "true"
        : "false";

    const canCreate = Boolean(
      !isJustCreatedTarget &&
      state.sync.has_cache &&
      state.catalog.has_agents_md &&
      cleanedName &&
      cleanedParent &&
      validation.valid &&
      !state.ui.isCreating
    );
    el.btnCreateProject.disabled = !canCreate;

    if (!state.ui.lastCreatedPath && el.feedbackError.classList.contains("hidden")) {
      if (canCreate) {
        el.feedbackIdle.textContent = "Listo para generar el proyecto nuevo.";
      } else if (!cleanedName || !cleanedParent) {
        el.feedbackIdle.textContent = "Completa el nombre y la ubicación para habilitar la creación.";
      } else {
        el.feedbackIdle.textContent = "Corrige la ruta o el nombre para continuar.";
      }
    }
  }

  async function runLiveValidation() {
    const name = state.form.project_name;
    const parent = state.form.parent_dir;
    const localErr = localValidateName(name);

    if (!name.trim() || !parent.trim() || localErr) {
      state.form.validation = {
        valid: false,
        name_error: localErr,
        parent_error: "",
        target_error: "",
        target_path: joinPreviewPath(parent, name),
      };
      renderValidation();
      return;
    }

    const api = getApi();
    if (!api) return;

    try {
      const result = await api.validate_project(name, parent);
      if (state.form.project_name === name && state.form.parent_dir === parent) {
        state.form.validation = result;
        renderValidation();
      }
    } catch {
      // Ignorar fallo transitorio de validación en vivo
    }
  }

  function scheduleValidation() {
    clearTimeout(validationTimer);
    // Actualización inmediata del preview y validación local sin latencia
    const localErr = localValidateName(state.form.project_name);
    state.form.validation = {
      ...state.form.validation,
      valid: false,
      name_error: localErr,
      target_error: "",
      target_path: joinPreviewPath(state.form.parent_dir, state.form.project_name),
    };
    renderValidation();
    validationTimer = setTimeout(runLiveValidation, 120);
  }

  function resetActionFeedback() {
    state.ui.lastCreatedPath = null;
    el.feedbackSuccess.classList.add("hidden");
    el.feedbackError.classList.add("hidden");
    el.feedbackIdle.classList.remove("hidden");
  }

  /* ========================================================================
     Acciones conectadas al Backend Python
     ======================================================================== */

  async function loadInitialState() {
    const api = getApi();
    if (!api) return;

    state.ui.isSyncing = true;
    renderToolbar();

    try {
      const payload = await api.get_initial_state();
      hydrateFromPayload(payload);
    } catch (err) {
      state.sync.status = "error";
      state.sync.message = "No se pudo inicializar el estado del launcher.";
    } finally {
      state.ui.isSyncing = false;
      renderToolbar();
      renderViews();
      await runLiveValidation();
    }
  }

  function hydrateFromPayload(payload) {
    if (!payload) return;
    if (payload.config) {
      state.config = { ...state.config, ...payload.config };
      applyTheme(state.config.theme);
      if (state.config.last_parent_dir && !state.form.parent_dir) {
        state.form.parent_dir = state.config.last_parent_dir;
        el.inputParentDir.value = state.form.parent_dir;
      }
    }
    if (payload.sync) {
      state.sync = { ...state.sync, ...payload.sync };
    }
    if (payload.catalog) {
      state.catalog = { ...state.catalog, ...payload.catalog };
    }
    if (payload.window) {
      state.window = { ...state.window, ...payload.window };
    }
  }

  async function handleSync(repoUrlOverride = null) {
    const api = getApi();
    if (!api || state.ui.isSyncing) return;

    state.ui.isSyncing = true;
    renderToolbar();

    try {
      const payload =
        repoUrlOverride !== null
          ? await api.sync_repository(repoUrlOverride)
          : await api.sync_repository();
      hydrateFromPayload(payload);
      return payload;
    } finally {
      state.ui.isSyncing = false;
      renderToolbar();
      renderViews();
      await runLiveValidation();
    }
  }

  async function handleEmptyConnect(event) {
    event.preventDefault();
    const url = el.emptyRepoUrl.value.trim();
    if (!url) {
      el.emptyRepoError.textContent = "Ingresa la URL del repositorio de GitHub.";
      el.emptyRepoError.classList.remove("hidden");
      el.emptyRepoUrl.setAttribute("aria-invalid", "true");
      el.emptyRepoUrl.focus();
      return;
    }

    el.emptyRepoError.classList.add("hidden");
    el.emptyRepoUrl.removeAttribute("aria-invalid");
    setButtonLoading(
      el.btnEmptyConnect,
      el.btnEmptyConnectLabel,
      true,
      "Conectando…",
      state.ui.hadConnectError ? "Reintentar" : "Conectar y sincronizar"
    );

    try {
      const result = await handleSync(url);
      if (result && result.ok) {
        el.inputProjectName.focus();
      }
    } finally {
      setButtonLoading(
        el.btnEmptyConnect,
        el.btnEmptyConnectLabel,
        false,
        "Conectando…",
        state.ui.hadConnectError ? "Reintentar" : "Conectar y sincronizar"
      );
    }
  }

  async function handleTogglePin() {
    const api = getApi();
    if (!api) return;
    const next = !state.window.on_top;
    const res = await api.set_on_top(next);
    state.window.on_top = Boolean(res && res.on_top);
    renderToolbar();
  }

  async function handleToggleTranslucent() {
    const api = getApi();
    if (!api) return;
    const next = !state.window.translucent;
    const res = await api.set_translucent(next);
    state.window.translucent = Boolean(res && res.translucent);
    renderToolbar();
  }

  async function handleQuickThemeToggle() {
    const api = getApi();
    const currentEffective = resolveEffectiveTheme(state.config.theme);
    const nextTheme = currentEffective === "dark" ? "light" : "dark";
    state.config.theme = nextTheme;
    applyTheme(nextTheme);
    if (api) {
      await api.set_theme(nextTheme);
    }
  }

  async function handleBrowse() {
    const api = getApi();
    if (!api) return;
    const res = await api.browse_parent_dir();
    if (res && res.ok && res.path) {
      state.form.parent_dir = res.path;
      el.inputParentDir.value = res.path;
      resetActionFeedback();
      await runLiveValidation();
    }
  }

  async function handleCreateProject() {
    const api = getApi();
    if (!api || state.ui.isCreating) return;

    await runLiveValidation();
    if (!state.form.validation.valid) {
      if (state.form.validation.name_error) el.inputProjectName.focus();
      return;
    }

    state.ui.isCreating = true;
    resetActionFeedback();
    setButtonLoading(el.btnCreateProject, el.btnCreateLabel, true, "Creando…", "Crear proyecto");

    try {
      const selected = Array.from(state.form.selected_skills);
      const res = await api.create_project(
        state.form.project_name.trim(),
        state.form.parent_dir.trim(),
        selected,
        el.toggleGitInit.checked
      );

      if (res && res.ok) {
        state.ui.lastCreatedPath = res.target_path;
        const skillsCount = (res.copied_skills || []).length;
        const suffix = res.git_warning ? ` (${res.git_warning})` : "";
        el.successText.textContent = `Proyecto creado con ${res.copied_roles} roles y ${skillsCount} skills.${suffix}`;
        el.feedbackIdle.classList.add("hidden");
        el.feedbackError.classList.add("hidden");
        el.feedbackSuccess.classList.remove("hidden");
        // Revalidar para reflejar que esa ruta ahora existe y evitar sobrescribirla por accidente
        await runLiveValidation();
      } else {
        el.feedbackIdle.classList.add("hidden");
        el.feedbackSuccess.classList.add("hidden");
        el.feedbackError.textContent = (res && res.message) || "No se pudo crear el proyecto.";
        el.feedbackError.classList.remove("hidden");
      }
    } catch {
      el.feedbackIdle.classList.add("hidden");
      el.feedbackSuccess.classList.add("hidden");
      el.feedbackError.textContent = "Ocurrió un error inesperado al generar el proyecto.";
      el.feedbackError.classList.remove("hidden");
    } finally {
      state.ui.isCreating = false;
      setButtonLoading(el.btnCreateProject, el.btnCreateLabel, false, "Creando…", "Crear proyecto");
      renderValidation();
    }
  }

  async function handleOpenCreatedFolder() {
    const api = getApi();
    if (!api || !state.ui.lastCreatedPath) return;
    await api.open_folder(state.ui.lastCreatedPath);
  }

  function handleCreateAnother() {
    state.form.project_name = "";
    el.inputProjectName.value = "";
    resetActionFeedback();
    scheduleValidation();
    el.inputProjectName.focus();
  }

  /* ========================================================================
     Sheet de Configuración
     ======================================================================== */

  function updateSegmentedThemeUI(themeValue) {
    state.ui.draftTheme = themeValue;
    for (const btn of el.segmentButtons) {
      btn.setAttribute("aria-checked", btn.dataset.themeOption === themeValue ? "true" : "false");
    }
  }

  function openSettingsSheet() {
    if (state.ui.settingsOpen) return;
    lastTriggerBeforeSheet = document.activeElement;
    state.ui.settingsOpen = true;

    el.settingsRepoUrl.value = state.config.repo_url || "";
    el.settingsRepoError.classList.add("hidden");
    el.settingsRepoUrl.removeAttribute("aria-invalid");
    updateSegmentedThemeUI(state.config.theme || "system");

    const pct = Math.round((state.config.opacity_level || 0.84) * 100);
    el.settingsOpacity.value = String(pct);
    el.settingsOpacityValue.textContent = `${pct}%`;

    const formattedDate = formatCommitDate(state.sync.commit_date);
    if (state.sync.has_cache && state.sync.commit_hash) {
      el.settingsCommitMeta.textContent = formattedDate
        ? `Caché local en commit ${state.sync.commit_hash} · ${formattedDate}`
        : `Caché local en commit ${state.sync.commit_hash}`;
    } else {
      el.settingsCommitMeta.textContent = "";
    }

    el.settingsBackdrop.classList.remove("hidden");
    el.settingsBackdrop.setAttribute("aria-hidden", "false");
    requestAnimationFrame(() => {
      el.settingsBackdrop.classList.add("is-open");
      el.settingsRepoUrl.focus();
    });
  }

  function closeSettingsSheet() {
    if (!state.ui.settingsOpen) return;
    state.ui.settingsOpen = false;
    el.settingsBackdrop.classList.remove("is-open");
    el.settingsBackdrop.setAttribute("aria-hidden", "true");

    const finishClose = () => {
      if (!state.ui.settingsOpen) {
        el.settingsBackdrop.classList.add("hidden");
      }
    };
    setTimeout(finishClose, 220);

    if (lastTriggerBeforeSheet && typeof lastTriggerBeforeSheet.focus === "function") {
      lastTriggerBeforeSheet.focus();
    }
  }

  async function handleSaveSettings(event) {
    event.preventDefault();
    const api = getApi();
    if (!api) return;

    const repoUrl = el.settingsRepoUrl.value.trim();
    const opacityLevel = Number(el.settingsOpacity.value) / 100;

    el.settingsRepoError.classList.add("hidden");
    el.settingsRepoUrl.removeAttribute("aria-invalid");
    setButtonLoading(
      el.btnSaveSettings,
      el.btnSaveSettingsLabel,
      true,
      "Probando conexión…",
      "Guardar y probar conexión"
    );

    try {
      const res = await api.save_settings(repoUrl, state.ui.draftTheme, opacityLevel);
      if (res && res.config) {
        hydrateFromPayload(res);
        renderToolbar();
        renderViews();
        await runLiveValidation();
      }
      if (res && res.ok) {
        closeSettingsSheet();
      } else {
        el.settingsRepoError.textContent =
          (res && res.message) || "No se pudo conectar con el repositorio indicado.";
        el.settingsRepoError.classList.remove("hidden");
        el.settingsRepoUrl.setAttribute("aria-invalid", "true");
        el.settingsRepoUrl.focus();
      }
    } finally {
      setButtonLoading(
        el.btnSaveSettings,
        el.btnSaveSettingsLabel,
        false,
        "Probando conexión…",
        "Guardar y probar conexión"
      );
    }
  }

  /* ========================================================================
     Eventos y Atajos de Teclado
     ======================================================================== */

  function bindEvents() {
    mediaDark.addEventListener("change", () => {
      if (state.config.theme === "system") {
        applyTheme("system");
      }
    });

    el.btnSync.addEventListener("click", () => handleSync());
    el.btnPin.addEventListener("click", handleTogglePin);
    el.btnTranslucent.addEventListener("click", handleToggleTranslucent);
    el.btnTheme.addEventListener("click", handleQuickThemeToggle);
    el.btnSettings.addEventListener("click", openSettingsSheet);

    el.emptyForm.addEventListener("submit", handleEmptyConnect);

    el.inputProjectName.addEventListener("input", () => {
      state.form.project_name = el.inputProjectName.value;
      resetActionFeedback();
      scheduleValidation();
    });

    el.inputProjectName.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !el.btnCreateProject.disabled) {
        event.preventDefault();
        handleCreateProject();
      }
    });

    el.btnBrowse.addEventListener("click", handleBrowse);

    el.inputSkillSearch.addEventListener("input", () => {
      state.form.search_query = el.inputSkillSearch.value;
      renderCatalog();
    });

    el.btnClearSearch.addEventListener("click", () => {
      state.form.search_query = "";
      el.inputSkillSearch.value = "";
      renderCatalog();
      el.inputSkillSearch.focus();
    });

    el.btnSelectAll.addEventListener("click", () => {
      for (const cat of getFilteredCategories()) {
        for (const skill of cat.skills) {
          state.form.selected_skills.add(skill.id);
        }
      }
      renderCatalog();
    });

    el.btnClearAll.addEventListener("click", () => {
      state.form.selected_skills.clear();
      renderCatalog();
    });

    el.btnCreateProject.addEventListener("click", handleCreateProject);
    el.btnOpenFolder.addEventListener("click", handleOpenCreatedFolder);
    el.btnCreateAnother.addEventListener("click", handleCreateAnother);

    // Settings sheet
    el.btnCloseSettings.addEventListener("click", closeSettingsSheet);
    el.btnCancelSettings.addEventListener("click", closeSettingsSheet);
    el.settingsBackdrop.addEventListener("click", (event) => {
      if (event.target === el.settingsBackdrop) {
        closeSettingsSheet();
      }
    });
    el.settingsForm.addEventListener("submit", handleSaveSettings);

    for (const segBtn of el.segmentButtons) {
      segBtn.addEventListener("click", () => {
        updateSegmentedThemeUI(segBtn.dataset.themeOption);
      });
    }

    el.settingsOpacity.addEventListener("input", () => {
      el.settingsOpacityValue.textContent = `${el.settingsOpacity.value}%`;
    });

    // Atajos de teclado de escritorio
    window.addEventListener("keydown", (event) => {
      const mod = event.ctrlKey || event.metaKey;

      if (event.key === "Escape") {
        if (state.ui.settingsOpen) {
          event.preventDefault();
          closeSettingsSheet();
        } else if (document.activeElement === el.inputSkillSearch && state.form.search_query) {
          event.preventDefault();
          state.form.search_query = "";
          el.inputSkillSearch.value = "";
          renderCatalog();
        }
        return;
      }

      if (!mod) return;
      const key = event.key.toLowerCase();

      if (key === ",") {
        event.preventDefault();
        if (state.ui.settingsOpen) {
          closeSettingsSheet();
        } else {
          openSettingsSheet();
        }
      } else if (key === "f" && state.sync.has_cache && !state.ui.settingsOpen) {
        event.preventDefault();
        el.inputSkillSearch.focus();
        el.inputSkillSearch.select();
      } else if (key === "r" && state.config.repo_url && !state.ui.settingsOpen) {
        event.preventDefault();
        handleSync();
      } else if (key === "t") {
        event.preventDefault();
        handleTogglePin();
      } else if (key === "g") {
        event.preventDefault();
        handleToggleTranslucent();
      } else if (key === "d") {
        event.preventDefault();
        handleQuickThemeToggle();
      }
    });
  }

  function bootstrap() {
    applyTheme("system");
    bindEvents();

    if (getApi()) {
      loadInitialState();
    } else {
      window.addEventListener("pywebviewready", () => {
        loadInitialState();
      });
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
