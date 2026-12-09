const $ = (id) => document.getElementById(id);
const el = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const button = (label, action, style = "secondary") => {
  const node = el("button", label, style);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
};
const names = (value) => String(value).replaceAll("_", " ");
const pct = (value) => value == null ? "—" : Number(value).toFixed(1) + "%";
const statuses = {met: "Met", not_met: "Missing", partially_met: "Partial", unknown: "Unknown"};
let selections = new Map();
const manualSelections = selections;
const roleSelections = new Map();
const credentials = new Map();
const completedCourses = new Map();
const jobSkillPanels = new Map();
const customSkillSections = new Map();
const anchors = new Map();
const responsibility = [
  ["entry", "Entry / trainee", "Learn the work and perform assigned tasks under close guidance."],
  ["junior", "Junior", "Handle routine tasks with guidance available."],
  ["mid", "Mid-level", "Complete standard work independently and resolve common problems."],
  ["senior", "Senior specialist", "Own complex work and advise others in your specialty."],
  ["lead", "Team lead", "Coordinate team delivery and guide technical or operational decisions."],
  ["manager", "Manager", "Set team priorities and own staffing, resources, or delivery outcomes."],
  ["executive", "Executive", "Set direction and make decisions across multiple teams or an organization."],
  ["unknown", "Not assessed", ""],
];
const targets = new Map();
let setup, mode = "discover", posting, militaryCode;
let militaryTitles = [];
let role = null;
let manual = false;
let skillsReady = false;
let listingAnswers = {};
let experienceYears = {};
let resultsVersion = 0;
let militaryVersion = 0;
let suggestionVersion = 0;
let roleSkillVersion = 0;
const savedMatches = new Map();
const PROFILE_KEY = "career-match.profiles.v1";
let profileStore = {version: 1, active: null, profiles: []};
let profilesReady = false;
let restoringProfile = false;
let storageRecoveryNeeded = false;
let blankProfileState;
let searchStarted = false;
let wizardIndex = 0;

// One MOS per specialty, shown as "JOB CODE - MOS JOB TITLE", e.g. "1C1X1 - Air Traffic Control".
// Its skill levels are selected through the responsibility in the role.
function codeLabel(code) {
  return `${code.code} - ${code.title}`;
}

// With an MOS the responsibility is required, because it selects the skill level.
function scopeOptions() {
  const required = Boolean(militaryCode) && !manual;
  const value = $("role-scope").value;
  selectOptions($("role-scope"), [["", required ? "Choose responsibility (required)" : "Choose responsibility (optional)"],
    ...responsibility.filter(([id]) => !required || id !== "unknown").map(([id, label]) => [id, label])]);
  $("role-scope").value = [...$("role-scope").options].some((option) => option.value === value) ? value : "";
  $("role-scope").required = required;
}

function encodeState(value) {
  return JSON.stringify(value, (key, item) => item instanceof Map
    ? {kind: "Map", entries: [...item]} : item instanceof Set
      ? {kind: "Set", entries: [...item]} : item);
}

function decodeState(value) {
  return JSON.parse(value, (key, item) => item?.kind === "Map" ? new Map(item.entries)
    : item?.kind === "Set" ? new Set(item.entries) : item);
}

function captureState() {
  return encodeState({
    fields: Object.fromEntries(["name", "branch", "grade", "custom-title", "role-scope", "role-years",
      "degree", "degree-field", "course-branch", "category", "zip-code"].map((id) => [id, $(id).value])),
    manualSelections, roleSelections, credentials, completedCourses, targets, savedMatches,
    militaryCode, militaryTitles, role: role ? {id: role.id, label: role.label,
      key: [...roleSelections].find(([, entry]) => entry === role.entry)?.[0]} : null,
    manual, skillsReady, listingAnswers, experienceYears, posting, mode
  });
}

function validateState(encoded) {
  const state = decodeState(encoded);
  if (!state || !state.fields || !Array.isArray(state.militaryTitles) ||
      !["discover", "compare", "posting", "insights"].includes(state.mode) || !state.posting ||
      !state.listingAnswers || !state.experienceYears) throw new Error("Invalid profile data.");
  for (const key of ["manualSelections", "roleSelections", "credentials", "completedCourses", "targets", "savedMatches"]) {
    if (!(state[key] instanceof Map)) throw new Error("Invalid profile collections.");
  }
  const skillMaps = [state.manualSelections];
  const migrateCourses = [...state.roleSelections.values()].some((entry) => entry.courseIds === undefined);
  for (const entry of state.roleSelections.values()) {
    if (!(entry.selections instanceof Map)) throw new Error("Invalid military role skills.");
    // Older saves held courses globally; preserve their links when upgrading.
    if (entry.credentials === undefined) entry.credentials = new Map();
    if (entry.qualifications === undefined) entry.qualifications = new Map();
    if (entry.dismissedSkills === undefined) entry.dismissedSkills = new Set();
    if (!(entry.dismissedSkills instanceof Set)) throw new Error("Invalid removed-skill list.");
    if (entry.courseIds === undefined) entry.courseIds = new Set(
      [...entry.selections.values()].flatMap((skill) => [...skill.courses || []]));
    if (!(entry.credentials instanceof Map) || !(entry.qualifications instanceof Map) ||
        !(entry.courseIds instanceof Set)) throw new Error("Invalid military qualifications.");
    for (const [id, item] of entry.selections) {
      if (item.category_id === "certifications") {
        entry.credentials.set(id, item);
        entry.selections.delete(id);
      }
    }
    skillMaps.push(entry.selections);
  }
  if (migrateCourses && state.roleSelections.size === 1) {
    const entry = [...state.roleSelections.values()][0];
    for (const id of state.completedCourses.keys()) {
      if (![...state.roleSelections.values()].some((other) => other.courseIds.has(id))) entry.courseIds.add(id);
    }
  }
  for (const skills of skillMaps) for (const skill of skills.values()) {
    if (!(skill.courses instanceof Set)) throw new Error("Invalid course links.");
  }
  if (state.role && !state.roleSelections.has(state.role.key)) throw new Error("Missing military role.");
  for (const course of state.completedCourses.values()) {
    if (!Array.isArray(course.skills)) throw new Error("Invalid course data.");
  }
  return state;
}

function restoreState(encoded) {
  const state = validateState(encoded);
  restoringProfile = true;
  try {
    resetCode();
    for (const section of customSkillSections.values()) section.close();
    for (const [key, target] of Object.entries({manualSelections, roleSelections, credentials,
      completedCourses, targets, savedMatches})) {
      target.clear();
      for (const [id, item] of state[key]) target.set(id, item);
    }
    militaryCode = state.militaryCode;
    militaryTitles = state.militaryTitles;
    manual = state.manual;
    skillsReady = Boolean(state.role) || state.manual || state.skillsReady;
    listingAnswers = state.listingAnswers;
    experienceYears = state.experienceYears;
    posting = state.posting;
    selectOptions($("grade"), rankOptions(militaryCode?.personnel_category));
    $("zip-code").value = "";
    for (const [id, value] of Object.entries(state.fields)) {
      if (["name", "branch", "grade", "custom-title", "role-scope", "role-years", "degree", "degree-field", "course-branch", "category", "zip-code"].includes(id)) $(id).value = value;
    }
    role = state.role ? {...state.role, entry: roleSelections.get(state.role.key)} : null;
    $("role-years").value = role?.entry.years ?? "";
    if (role) {
      role.entry.skillLoading = false;
      Object.assign(role.entry, {roleId: role.id, label: role.label, code: militaryCode,
        branch: $("branch").value, grade: $("grade").value, titles: militaryTitles});
    }
    selections = role ? role.entry.selections : manualSelections;
    $("manual").hidden = manual;
    $("military-selection").hidden = !militaryCode;
    scopeOptions();
    $("military-selection").textContent = militaryCode ? codeLabel(militaryCode) : "";
    $("role-selection").hidden = !role || role.id === "custom";
    $("role-selection").textContent = role?.label || "";
    updateScope();
    updateDegreeField();
    renderCredentials();
    renderMilitaryCredentials();
    renderProfile();
    renderCourses();
    renderRoleSkills();
    updateSteps();
    showMode(state.mode);
    renderSavedMatches();
    refreshSuggestions();
    if (role && role.id !== "custom") loadRoleSkills();
  } finally { restoringProfile = false; }
}

function profileStatus(message, error = false) {
  $("profile-status").textContent = message;
  $("profile-status").classList.toggle("error", error);
}

function renderProfileMenu() {
  const labels = profileStore.profiles.map((profile) => {
    const state = validateState(profile.state);
    const roles = [...state.roleSelections.values()];
    const context = [...new Set(roles.map((entry) => [entry.code?.code, entry.title || entry.label]
      .filter(Boolean).join(" · ")).filter(Boolean))];
    if (!context.length) context.push(...[state.militaryCode?.code, state.fields["custom-title"] || state.role?.label].filter(Boolean));
    return profile.name + (context.length ? " — " + context.join(" / ") : "");
  });
  selectOptions($("saved-profile"), [["", "Start a new entry"],
    ...profileStore.profiles.map((profile, index) => [profile.id,
      labels[index] + (labels.filter((label) => label === labels[index]).length > 1
        ? ` (${labels.slice(0, index + 1).filter((label) => label === labels[index]).length})` : "")])]);
  $("saved-profile").value = profileStore.active || "";
}

function persistProfiles() {
  if (storageRecoveryNeeded) {
    profileStatus("Existing saved data could not be read. Download a backup of current work, or choose Save to profile to replace unreadable storage.", true);
    return false;
  }
  try {
    localStorage.setItem(PROFILE_KEY, JSON.stringify(profileStore));
    profileStatus("Saved on this device · " + new Date().toLocaleTimeString());
    return true;
  } catch {
    profileStatus("Local saving is unavailable or storage is full. Download a backup to keep your changes.", true);
    return false;
  }
}

function saveActiveProfile(create = false) {
  if (!profilesReady || restoringProfile) return;
  const name = $("name").value.trim();
  if (!name) {
    if (create) {
      profileStatus("Enter your name above before saving your profile.", true);
      $("name").focus();
    }
    return;
  }
  let profile = profileStore.profiles.find((item) => item.id === profileStore.active);
  if (!profile && create) profile = createLocalProfile();
  if (!profile) return;
  profile.name = name;
  profile.state = captureState();
  profile.updated = new Date().toISOString();
  renderProfileMenu();
  persistProfiles();
}

function createLocalProfile() {
  const profile = {id: crypto.randomUUID(), name: $("name").value.trim(), state: captureState()};
  profileStore.profiles.push(profile);
  profileStore.active = profile.id;
  renderProfileMenu();
  return profile;
}

function startNewEntry() {
  saveActiveProfile();
  profileStore.active = null;
  restoreState(blankProfileState);
  renderProfileMenu();
  if (profileStore.profiles.length) persistProfiles();
  profileStatus("Complete your information, then choose Save to profile.");
}

function renderSavedMatches() {
  $("saved-match-count").textContent = `(${savedMatches.size})`;
  const host = $("saved-matches");
  host.replaceChildren();
  if (!savedMatches.size) host.append(el("p", "Use Save match on a career result to keep it here.", "muted hint"));
  for (const [id, job] of savedMatches) {
    const row = el("div", null, "check");
    const text = el("div");
    text.append(el("strong", job.title), el("p", job.soc_code, "muted hint"));
    row.append(text, button("Compare", () => addTarget(job)), button("Remove", () => {
      savedMatches.delete(id); renderSavedMatches(); saveActiveProfile();
    }, "text-button"));
    host.append(row);
  }
}

function initializeProfiles() {
  blankProfileState = captureState();
  try {
    const stored = localStorage.getItem(PROFILE_KEY);
    if (stored) {
      const parsed = JSON.parse(stored);
      validateBackup(parsed);
      profileStore = parsed;
      const active = parsed.profiles.find((item) => item.id === parsed.active);
      if (active) restoreState(active.state);
    }
    renderProfileMenu();
    profileStatus("Use Save to profile when you finish. Your entered name becomes the profile name.");
  } catch {
    storageRecoveryNeeded = true;
    profileStore = {version: 1, active: null, profiles: []};
    renderProfileMenu();
    profileStatus("Saved profiles could not be loaded. The existing storage has been left untouched. Download a backup of current work before saving.", true);
  }
  profilesReady = true;
  renderSavedMatches();
  $("save-profile").addEventListener("click", () => {
    storageRecoveryNeeded = false;
    saveActiveProfile(true);
  });
  $("saved-profile").addEventListener("change", () => {
    const id = $("saved-profile").value;
    if (!id) { startNewEntry(); return; }
    saveActiveProfile();
    const next = profileStore.profiles.find((item) => item.id === id);
    restoreState(next.state);
    profileStore.active = id;
    renderProfileMenu(); persistProfiles();
  });
  $("delete-profile").addEventListener("click", () => {
    if (!profileStore.active) return;
    if (!confirm("Delete this profile and its saved matches from this browser?")) return;
    profileStore.profiles = profileStore.profiles.filter((item) => item.id !== profileStore.active);
    const next = profileStore.profiles[0];
    restoreState(next?.state || blankProfileState);
    if (next) {
      profileStore.active = next.id;
    } else profileStore.active = null;
    renderProfileMenu(); persistProfiles();
  });
  $("export-profiles").addEventListener("click", () => {
    saveActiveProfile();
    const url = URL.createObjectURL(new Blob([JSON.stringify(profileStore, null, 2)], {type: "application/json"}));
    const link = el("a"); link.href = url; link.download = "career-match-profiles.json";
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  $("import-profiles").addEventListener("click", () => $("profile-file").click());
  $("profile-file").addEventListener("change", async () => {
    const file = $("profile-file").files[0];
    try {
      if (!file) return;
      if (file.size > 20_000_000) throw new Error("Backup must be smaller than 20 MB.");
      const imported = JSON.parse(await file.text());
      validateBackup(imported);
      saveActiveProfile();
      // Import copies so an existing profile is never overwritten.
      for (const item of imported.profiles) profileStore.profiles.push({...item, id: crypto.randomUUID()});
      renderProfileMenu(); persistProfiles();
      profileStatus("Backup imported. Choose a profile from Open a saved profile.");
    } catch (error) { profileStatus("Could not import backup: " + error.message, true); }
    finally { $("profile-file").value = ""; }
  });
  // Defer until the existing control's synchronous handler has updated app state.
  for (const event of ["input", "change", "click"]) document.addEventListener(event, (e) => {
    if (e.target.closest(".workspace")) queueMicrotask(saveActiveProfile);
  });
  window.addEventListener("pagehide", () => saveActiveProfile());
}

function validateBackup(value) {
  if (value?.version !== 1 || !Array.isArray(value.profiles) || !value.profiles.length) throw new Error("Unsupported profile backup.");
  const ids = new Set();
  for (const profile of value.profiles) {
    if (typeof profile.id !== "string" || ids.has(profile.id) || typeof profile.name !== "string" ||
        typeof profile.state !== "string") throw new Error("Invalid profile record.");
    ids.add(profile.id);
    validateState(profile.state);
  }
}

async function api(path, body) {
  const response = await fetch(path, body === undefined ? undefined : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error || "The request failed.");
    error.status = response.status;
    throw error;
  }
  return result;
}

function status(message = "", error = false) {
  $("status").textContent = message;
  $("status").hidden = !message;
  $("status").classList.toggle("error", error);
}

function invalidate() {
  renderCareerHistory();
  resultsVersion++;
  jobSkillPanels.clear();
  if ($("results").childElementCount || !$("status").hidden) {
    $("results").replaceChildren();
    status("Run the match to see updated results.");
  }
}

function selectOptions(node, options) {
  node.replaceChildren(...options.map(([value, label]) => new Option(label, value)));
}

async function searchJobTitles(query) {
  try {
    return await api("/api/military/titles?" + query);
  } catch (error) {
    if (error.status !== 404) throw error;
    // A server left running before an update serves new assets with older routes.
    const result = await api("/api/military?" + query);
    return {...result, options: result.options.map((occupation) => ({
      id: "mos", label: occupation.title, occupation
    }))};
  }
}

function useTypedJobTitle(value) {
  const title = value.trim();
  if (!title) return;
  chooseRole({id: "custom", label: ""});
  role.entry.title = title;
  $("custom-title").value = title;
  updateSteps(); invalidate(); saveActiveProfile();
  $("mos-step").scrollIntoView({block: "nearest"});
}

let pickerCount = 0;

function picker(container, {label, path, params = () => ({}), localOptions, search, describe, choose, acceptText}) {
  const wrap = el("div", null, "picker");
  const id = "picker-" + (++pickerCount);
  const input = el("input");
  input.type = "search";
  input.id = id;
  input.autocomplete = "off";
  const menu = el("div", null, "options");
  menu.id = id + "-options";
  menu.hidden = true;
  menu.setAttribute("role", "group");
  menu.setAttribute("aria-label", label + " suggestions");
  input.setAttribute("aria-controls", menu.id);
  const announcer = el("p", "", "visually-hidden");
  announcer.setAttribute("role", "status");
  // A bare <label> placed just before the container names this field; otherwise show the label here.
  const outerLabel = container.previousElementSibling;
  if (outerLabel?.tagName === "LABEL" && (!outerLabel.htmlFor || outerLabel.htmlFor.startsWith("picker-"))) {
    outerLabel.htmlFor = id;
    input.placeholder = label;
    wrap.append(input, menu, announcer);
  } else {
    const fieldLabel = el("label", label);
    fieldLabel.htmlFor = id;
    input.placeholder = "Type to search";
    wrap.append(fieldLabel, input, menu, announcer);
  }
  let next;
  if (acceptText) {
    const actions = el("div", null, "actions");
    next = button("Next: use this job title", () => {
      const value = input.value.trim();
      if (!value) return;
      close(); input.value = ""; next.disabled = true;
      acceptText(value);
    }, "");
    next.disabled = true;
    actions.append(next);
    wrap.append(actions);
    wrap.append(el("p", "Select a catalog suggestion, or type your own title and choose Next to continue to MOS and rank.", "muted hint"));
  }
  container.replaceChildren(wrap);
  let version = 0;
  let timer;

  function close() {
    clearTimeout(timer);
    version++;
    menu.hidden = true;
    announcer.textContent = "";
  }

  async function load(offset = 0) {
    const requestedVersion = ++version;
    const query = new URLSearchParams({...params(), q: input.value, offset});
    menu.hidden = false;
    if (!offset) menu.replaceChildren(el("p", "Searching…"));
    try {
      const result = localOptions
        ? {options: localOptions(input.value), has_more: false}
        : search ? await search(query) : await api(path + "?" + query);
      if (requestedVersion !== version || !wrap.isConnected) return;
      if (!offset) menu.replaceChildren();
      if (!result.options.length) menu.append(el("p", "No results found."));
      for (const option of result.options) {
        menu.append(button(describe(option), () => {
          input.value = "";
          if (next) next.disabled = true;
          input.focus();
          close();
          choose(option);
        }));
      }
      if (result.has_more) {
        const more = button("More results", () => {
          more.disabled = true;
          load(offset + result.options.length).finally(() => more.remove());
        });
        menu.append(more);
      }
      const shown = offset + result.options.length;
      announcer.textContent = shown
        ? `${shown} suggestion${shown === 1 ? "" : "s"}${result.has_more ? ", more available" : ""}. Press Down Arrow to move through them.`
        : "No results found.";
    } catch (error) {
      if (requestedVersion !== version) return;
      const message = acceptText
        ? "Suggestions are unavailable. Type your job title and choose Next to continue." : error.message;
      menu.replaceChildren(el("p", message, "error"));
      announcer.textContent = message;
    }
  }
  input.addEventListener("focus", () => load());
  input.addEventListener("click", () => { if (menu.hidden) load(); });
  input.addEventListener("input", () => {
    if (next) next.disabled = !input.value.trim();
    clearTimeout(timer);
    version++;
    timer = setTimeout(() => load(), 180);
  });
  wrap.addEventListener("focusout", (event) => {
    if (!wrap.contains(event.relatedTarget)) close();
  });
  wrap.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      input.focus();
      close();
    }
    if (event.target === input && (event.key === "ArrowDown" || event.key === "Enter") && !menu.hidden) {
      event.preventDefault();
      const first = menu.querySelector("button");
      if (event.key === "Enter") first?.click();
      else first?.focus();
      return;
    }
    if (menu.contains(event.target) && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      const items = [...menu.querySelectorAll("button:not(:disabled)")];
      const index = items.indexOf(event.target) + (event.key === "ArrowDown" ? 1 : -1);
      if (index < 0) input.focus();
      else items[Math.min(index, items.length - 1)]?.focus();
    }
  });
  return close;
}

function addSelection(item, courseId = null, keepResults = false) {
  if (!manual && !role) { militaryStatus("Choose the job title that this military skill was earned in.", true); return; }
  if (courseId && role) role.entry.courseIds.add(courseId);
  const id = item.feature_id || item.id;
  role?.entry.dismissedSkills?.delete(id);
  const collection = role && item.category_id === "certifications" ? role.entry.credentials : selections;
  const existing = collection.get(id);
  if (existing) {
    if (item.level != null && (existing.level == null || item.level > existing.level)) existing.level = item.level;
    if (!existing.family && item.family) existing.family = item.family;
    if (courseId) {
      if (!existing.courses) existing.courses = new Set();
      existing.courses.add(courseId);
    }
    else existing.direct = true;
    refreshSkills(keepResults);
    return;
  }
  if (!canAddSelection(id)) return;
  collection.set(id, {
    feature_id: id, label: item.label, category_id: item.category_id, family: item.family,
    status: item.status || "self_reported", level: item.level ?? null,
    direct: courseId === null, courses: new Set(courseId ? [courseId] : [])
  });
  refreshSkills(keepResults);
}

function canAddSelection(id) {
  const combined = combinedCareerSkills();
  if (combined.has(id) || combined.size < 200) return true;
  earnedStatus("The profile can contain up to 200 skills and certificates.");
  status("The profile can contain up to 200 skills and certificates.", true);
  return false;
}

function refreshSkills(keepResults = false) {
  renderCareerHistory();
  renderProfile();
  renderCourses();
  renderRoleSkills();
  renderMilitaryCredentials();
  refreshSuggestions();
  if (keepResults) {
    resultsVersion++;
    status("Profile updated. Run the match again to refresh scores.");
  } else invalidate();
  for (const [panel, render] of jobSkillPanels) {
    if (panel.isConnected) render();
    else jobSkillPanels.delete(panel);
  }
}

function renderProfile() {
  const list = $("selections");
  list.replaceChildren();
  const customRole = Boolean(role);
  list.hidden = customRole;
  for (const section of customSkillSections.values()) section.list.replaceChildren();
  if (!selections.size && !customRole) list.append(el("p", "Add skills you have used to start matching.", "muted hint"));
  for (const item of selections.values()) {
    if (role && item.category_id === "certifications") continue;
    const row = el("div", null, "selection");
    const heading = el("div", null, "heading-row");
    const remove = button("Remove", () => {
      selections.delete(item.feature_id);
      // Keep a removed job-code skill from being re-attached when rank or title changes.
      if (role?.entry) (role.entry.dismissedSkills ??= new Set()).add(item.feature_id);
      refreshSkills();
    }, "text-button");
    remove.setAttribute("aria-label", "Remove " + item.label);
    heading.append(el("strong", item.label), remove);
    const controls = el("div");
    const evidence = el("select");
    evidence.setAttribute("aria-label", item.label + " evidence");
    selectOptions(evidence, [["self_reported", "I have it"], ["not_held", "I don’t have it"], ["unknown", "Not assessed"]]);
    evidence.value = item.status;
    evidence.addEventListener("change", () => {
      item.status = evidence.value;
      refreshSkills();
    });
    controls.append(evidence);
    const examples = anchors.get(item.feature_id) || [];
    if (examples.length && item.status === "self_reported") {
      const level = el("select");
      level.setAttribute("aria-label", item.label + " proficiency");
      selectOptions(level, [["", "Choose a task example (optional)"],
        ...examples.map((example) => [example.value, example.description])]);
      level.value = item.level ?? "";
      const hint = el("p", null, "muted hint");
      const updateHint = () => {
        hint.textContent = examples.find((example) => example.value === item.level)?.description
          || "Choose the most demanding example that reflects work you’ve done.";
      };
      updateHint();
      level.addEventListener("change", () => {
        item.level = level.value === "" ? null : Number(level.value);
        updateHint();
        invalidate();
      });
      controls.append(level, hint);
    }
    row.append(heading, controls);
    if (item.automatic) row.append(el("p", "Auto-attached · " + (item.reason || "Review for this job"), "muted hint"));
    if (item.courses?.size) {
      const courseNames = [...item.courses].map((id) => completedCourses.get(id)?.title).filter(Boolean);
      row.append(el("p", courseNames.join(" · "), "muted hint"));
    }
    const group = customRole && customSkillSections.get(profileSkillFamily(item));
    (group ? group.list : list).append(row);
  }
  for (const section of customSkillSections.values()) {
    const count = section.list.childElementCount;
    section.summary.textContent = `${section.label} · ${count} added`;
  }
}

function profileSkillFamily(item) {
  if (customSkillSections.has(item.family)) return item.family;
  const element = (item.feature_id || item.id || "").replace(/^element:/, "");
  if (/^(2\.B\.5\.|4\.A\.4\.b\.)/.test(element) || ["2.B.1.e", "2.C.1.a"].includes(element)) return "leadership";
  if (/^2\.B\.3\./.test(element) || ["2.B.4.g", "2.B.4.h"].includes(element)) return "technical";
  if (/^2\.B\.1\./.test(element) || ["2.A.1.a", "2.A.1.b", "2.A.1.c", "2.A.1.d"].includes(element)) return "communication";
  if (["essential_skills", "transferable_skills"].includes(item.category_id)) return "problem_solving";
  if (item.category_id === "knowledge") return "knowledge";
  if (item.category_id === "software") return "tools";
  return "activities";
}

function initializeCustomSkillSections() {
  const definitions = [
    ["leadership", "Leadership & management", "Leading people, coaching, coordinating teams, and managing resources."],
    ["technical", "Technical & systems", "Operating, maintaining, troubleshooting, designing, and evaluating systems."],
    ["communication", "Communication & teamwork", "Writing, speaking, listening, coordinating, and working with others."],
    ["problem_solving", "Problem solving & learning", "Making decisions, thinking critically, solving problems, and learning."],
    ["activities", "Work activities & tasks", "The work you performed and responsibilities you handled."],
    ["knowledge", "Occupational knowledge", "Subject knowledge you applied in this role."],
    ["tools", "Software & tools", "Applications and software you used to do the job."],
  ];
  const host = $("custom-skill-sections");
  host.replaceChildren();
  customSkillSections.clear();
  for (const [family, label, description] of definitions) {
    const section = el("details", null, "custom-skill-section");
    section.open = ["leadership", "technical"].includes(family);
    const summary = el("summary", label + " · 0 added");
    const search = el("div");
    const list = el("div", null, "custom-role-selections");
    section.append(summary, el("p", description, "muted hint"), list, search);
    const close = picker(search, {
      label: "Search " + label.toLowerCase() + " skills for this job", path: "/api/skills",
      params: () => ({...skillSearchParams(), family, strict_family: "1"}),
      describe: (skill) => skill.label,
      choose: (skill) => {
        const existing = selections.get(skill.id);
        if (existing && existing.status !== "verified") existing.status = "self_reported";
        addSelection(skill);
      }
    });
    customSkillSections.set(family, {label, summary, list, close});
    host.append(section);
  }
}

function earnedStatus(message = "") {
  $("earned-status").textContent = message;
  $("earned-status").hidden = !message;
}

function renderCredentialList(list, collection, military = false) {
  list.replaceChildren();
  for (const item of collection.values()) {
    const row = el("div", null, "selection");
    const heading = el("div", null, "heading-row");
    const remove = button("Remove", () => {
      collection.delete(item.feature_id);
      renderCredentials(); renderMilitaryCredentials();
      invalidate();
    }, "text-button");
    remove.setAttribute("aria-label", "Remove " + item.label);
    heading.append(el("strong", item.label), remove);
    const evidence = el("select");
    evidence.setAttribute("aria-label", item.label + " credential status");
    selectOptions(evidence, [["self_reported", "Earned"], ["not_held", "Not earned"], ["unknown", "Not assessed"]]);
    evidence.value = item.status;
    evidence.addEventListener("change", () => { item.status = evidence.value; invalidate(); });
    row.append(heading, evidence);
    if (!military && role) row.append(button("Move to this military job / MOS", () => {
      role.entry.credentials.set(item.feature_id, item);
      credentials.delete(item.feature_id);
      renderCredentials(); renderMilitaryCredentials(); invalidate();
    }, "text-button"));
    list.append(row);
  }
}

function renderCredentials() {
  renderCredentialList($("credentials"), credentials);
}

function renderMilitaryCredentials() {
  $("military-credentials-step").hidden = !role;
  $("military-courses-step").hidden = !role;
  if (!role) { $("military-earned-context").textContent = ""; return; }
  const label = role.entry.title || role.label || "this military job";
  $("military-earned-context").textContent = `Earned as ${label} · ${militaryCode?.code || "MOS not recorded"}. Skills, military credentials and training below stay with this assignment.`;
  renderCredentialList($("military-credentials"), role.entry.credentials, true);
  const list = $("military-qualifications");
  list.replaceChildren();
  for (const [id, item] of role.entry.qualifications) {
    const row = el("div", null, "check");
    row.append(el("span", item.label + " · earned in this job"), button("Remove", () => {
      role.entry.qualifications.delete(id); renderMilitaryCredentials(); invalidate();
    }, "text-button"));
    list.append(row);
  }
}

function addMilitaryQualification() {
  if (!role) return;
  const label = $("military-qualification-name").value.trim();
  if (!label) { $("military-qualification-name").focus(); return; }
  if ([...role.entry.qualifications.values()].some((item) => item.label.toLowerCase() === label.toLowerCase())) return;
  role.entry.qualifications.set(crypto.randomUUID(), {label, status: "self_reported"});
  $("military-qualification-name").value = "";
  renderMilitaryCredentials(); invalidate();
}

function addCredential(item, military = false) {
  if (military && !role) return;
  const collection = military ? role.entry.credentials : credentials;
  const id = item.feature_id || item.id;
  if (collection.has(id) || !canAddSelection(id)) return;
  collection.set(id, {
    feature_id: id, label: item.label, category_id: "certifications", status: "self_reported"
  });
  renderCredentials();
  renderMilitaryCredentials();
  invalidate();
}

function addCourse(course) {
  if (!role) { militaryStatus("Choose a military job title before adding military training.", true); return; }
  completedCourses.set(course.course_id, course);
  role.entry.courseIds.add(course.course_id);
  renderCourses();
}

function removeCourse(courseId) {
  if (role) role.entry.courseIds.delete(courseId);
  if (![...roleSelections.values()].some((entry) => entry.courseIds?.has(courseId))) completedCourses.delete(courseId);
  const profiles = role ? [role.entry.selections, role.entry.credentials] : [manualSelections];
  for (const profile of profiles) {
    for (const [id, skill] of profile) {
      if (skill.courses?.delete(courseId) && !skill.courses.size && !skill.direct) profile.delete(id);
    }
  }
  refreshSkills();
}

function unlinkCourseSkill(featureId, courseId) {
  const collection = role?.entry.credentials.has(featureId) ? role.entry.credentials : selections;
  const skill = collection.get(featureId);
  if (!skill) return;
  skill.courses.delete(courseId);
  if (!skill.courses.size && !skill.direct) collection.delete(featureId);
  refreshSkills();
}

function renderCourses() {
  const list = $("completed-courses");
  list.replaceChildren();
  for (const course of completedCourses.values()) {
    if (!role) continue;
    if (!role.entry.courseIds.has(course.course_id)) {
      if ([...roleSelections.values()].some((entry) => entry.courseIds?.has(course.course_id))) continue;
      // Ambiguous training in older backups needs an explicit assignment.
      list.append(el("p", course.title + " · saved training not yet assigned to a job", "muted hint"),
        button("Assign " + course.title + " to this job / MOS", () => {
          role.entry.courseIds.add(course.course_id); renderCourses(); invalidate();
        }));
      continue;
    }
    const card = el("div", null, "selection");
    const heading = el("div", null, "heading-row");
    const remove = button("Remove", () => removeCourse(course.course_id), "text-button");
    remove.setAttribute("aria-label", "Remove course " + course.title);
    heading.append(el("strong", course.title), remove);
    const source = el("a", "Course source");
    source.href = course.source_url;
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    card.append(heading, el("p", [course.branch, course.school, course.identifier].filter(Boolean).join(" · "), "muted hint"), source);
    if (course.edition) card.append(el("p", course.edition, "muted hint"));
    if (course.source_locator || course.description) {
      const details = el("details", null, "profile-section");
      details.append(el("summary", "Course details"));
      if (course.source_locator) details.append(el("p", course.source_locator, "muted hint"));
      if (course.description) details.append(el("p", course.description));
      card.append(details);
    }
    if (!course.skills.length) {
      card.append(el("p", "This course has no mapped skills yet. Add skills you learned or practiced in the course.", "muted hint"));
      const categoryId = "course-skill-category-" + course.course_id;
      const categoryLabel = el("label", "Skill category");
      categoryLabel.htmlFor = categoryId;
      const category = el("select");
      category.id = categoryId;
      category.setAttribute("aria-label", "Skill category for " + course.title);
      selectOptions(category, Object.entries(setup.skill_families));
      const search = el("div");
      card.append(categoryLabel, category, search,
        el("p", "Your additions are self-reported course experience and will be included in your profile's match.", "muted hint"));
      const close = picker(search, {
        label: "Search skills learned in " + course.title, path: "/api/skills",
        params: () => ({family: category.value}),
        describe: (skill) => skill.label,
        choose: (skill) => addSelection(skill, course.course_id)
      });
      category.addEventListener("change", close);
    }
    for (const skill of course.skills) {
      const row = el("div", null, "check");
      const text = el("div");
      text.append(el("strong", skill.label), el("p", skill.outcome, "muted hint"));
      const linked = (selections.get(skill.feature_id) || role.entry.credentials.get(skill.feature_id))?.courses?.has(course.course_id);
      const add = button(linked ? "Linked" : "Add skill", () => addSelection(skill, course.course_id));
      add.setAttribute("aria-label", (linked ? "Linked " : "Add skill ") + skill.label + " from " + course.title);
      add.disabled = linked;
      row.append(text, add);
      card.append(row);
    }
    const mappedIds = new Set(course.skills.map((skill) => skill.feature_id));
    for (const skill of [...selections.values(), ...role.entry.credentials.values()]) {
      if (!skill.courses?.has(course.course_id) || mappedIds.has(skill.feature_id)) continue;
      const row = el("div", null, "check");
      const text = el("div");
      text.append(el("strong", skill.label), el("p", "Added by you · self-reported", "muted hint"));
      const unlink = button("Unlink", () => unlinkCourseSkill(skill.feature_id, course.course_id), "text-button");
      unlink.setAttribute("aria-label", "Unlink " + skill.label + " from " + course.title);
      row.append(text, unlink);
      card.append(row);
    }
    list.append(card);
  }
}

function loadProfile(profile) {
  enterManual();
  selections.clear();
  credentials.clear();
  completedCourses.clear();
  roleSelections.clear();
  for (const item of profile.selections) {
    const hasAnchor = anchors.get(item.feature_id)?.some((example) => example.value === item.level);
    const target = item.category_id === "certifications" ? credentials : selections;
    target.set(item.feature_id, {...item, level: hasAnchor ? item.level : null, direct: true, courses: new Set()});
  }
  $("degree").value = profile.education?.level || "";
  $("degree-field").value = profile.education?.field || "";
  listingAnswers = structuredClone(profile.listing_assessments || {});
  experienceYears = {...profile.related_experience_years_by_soc};
  skillsReady = true;
  updateDegreeField();
  updateSteps();
  renderCredentials();
  refreshSkills();
}

function profilePayload() {
  const profile = {
    selections: [...combinedCareerSkills().values()].map(({feature_id, status, level}) => ({
      feature_id, status, ...(level == null ? {} : {level, scale_id: "LV"})
    })),
    listing_assessments: listingAnswers,
    related_experience_years_by_soc: experienceYears,
    work_experience: [...roleSelections.values()].map((entry) => ({
      years: entry.years ?? null, responsibility: entry.scope || null}))
  };
  if ($("degree").value) {
    profile.education = {level: $("degree").value, field: degreeNeedsField() ? $("degree-field").value.trim() || null : null};
  }
  return profile;
}

function combinedCareerSkills() {
  const combined = new Map();
  const held = (item) => ["self_reported", "verified"].includes(item.status);
  const priority = {not_held: 0, unknown: 1, self_reported: 2, verified: 3};
  const sources = [manualSelections, ...[...roleSelections.values()].flatMap((entry) =>
    [entry.selections, entry.credentials || new Map()]), credentials];
  for (const source of sources) for (const [id, item] of source) {
    const current = combined.get(id);
    if (!current) {
      combined.set(id, {...item, level: held(item) ? item.level ?? null : null});
      continue;
    }
    const levels = [current, item].filter(held).map((skill) => skill.level).filter((level) => level != null);
    if ((priority[item.status] ?? 1) > (priority[current.status] ?? 1)) {
      combined.set(id, {...item});
    }
    combined.get(id).level = levels.length ? Math.max(...levels) : null;
  }
  return combined;
}

function roleMetadata(entry, key) {
  // Earlier backups used the MOS, grade and title as the role key.
  let legacy = [];
  try { legacy = JSON.parse(key); } catch { /* New keys are UUIDs. */ }
  return {
    id: entry.roleId || legacy[2] || "custom",
    label: entry.label || (legacy[2] === "custom" ? "" : legacy[2]) || "",
    code: Object.hasOwn(entry, "code") ? entry.code : (militaryCode?.military_code_id === legacy[0] ? militaryCode :
      legacy[0] ? {military_code_id: legacy[0], code: legacy[0], title: ""} : null),
    branch: entry.branch || $("branch").value,
    grade: entry.grade || legacy[1] || "",
    titles: entry.titles || militaryTitles,
  };
}

function yearsLabel(years) {
  return years == null ? "" : `${years} ${years === 1 ? "year" : "years"}`;
}

// Years in the job being edited; blank or invalid entries are left unassessed.
function setRoleYears() {
  if (!role) return;
  const value = $("role-years").value.trim();
  const years = Number(value);
  role.entry.years = value !== "" && Number.isFinite(years) && years >= 0 && years <= 70 ? years : null;
  updateSteps();
  invalidate();
}

function renderCareerHistory() {
  $("career-history").hidden = !roleSelections.size;
  const host = $("career-roles");
  host.replaceChildren();
  for (const [key, entry] of roleSelections) {
    const info = roleMetadata(entry, key);
    const row = el("div", null, "selection");
    row.append(el("strong", entry.title || info.label || "Untitled job"),
      el("p", [info.branch, info.code?.code, info.grade, yearsLabel(entry.years), `${entry.selections.size} skills`,
        `${entry.credentials?.size || 0} military certificates`, `${entry.qualifications?.size || 0} qualifications`,
        `${entry.courseIds?.size || 0} courses`].filter(Boolean).join(" · "), "muted hint"));
    const actions = el("div", null, "actions");
    actions.append(button(role?.entry === entry ? "Editing this job" : "Edit job", () => editCareerRole(key)),
      button("Remove job", () => removeCareerRole(key), "text-button"));
    row.append(actions); host.append(row);
  }
  const combined = combinedCareerSkills();
  $("career-skill-summary").textContent = `Combined career skills and certificates (${combined.size} unique)`;
  const list = $("career-skills");
  list.replaceChildren();
  for (const item of combined.values()) {
    list.append(el("p", item.label + " · " + (item.status === "not_held" ? "Not held" : item.status === "unknown"
      ? "Not assessed" : item.level == null ? "Held · level not assessed" : "Highest level: " + item.level), "muted hint"));
  }
}

function editCareerRole(key) {
  const entry = roleSelections.get(key);
  if (!entry) return;
  const info = roleMetadata(entry, key);
  const state = decodeState(captureState());
  state.militaryCode = info.code;
  state.militaryTitles = info.titles;
  state.manual = false;
  state.skillsReady = true;
  state.role = {id: info.id, label: info.label, key};
  Object.assign(state.fields, {branch: info.branch, grade: info.grade,
    "custom-title": entry.title, "role-scope": entry.scope, "role-years": entry.years ?? ""});
  restoreState(encodeState(state));
  invalidate();
}

function addCareerRole() {
  resetCode();
  manual = false;
  selections = manualSelections;
  $("manual").hidden = false;
  renderProfile(); renderCourses(); updateSteps(); renderCareerHistory(); invalidate();
  $("title-picker").scrollIntoView({block: "nearest"});
}

function removeCareerRole(key) {
  const entry = roleSelections.get(key);
  if (!entry) return;
  const active = role?.entry === entry;
  roleSelections.delete(key);
  for (const id of entry.courseIds || []) {
    if (![...roleSelections.values()].some((other) => other.courseIds?.has(id))) completedCourses.delete(id);
  }
  if (active) {
    resetRole();
    selections = manualSelections;
    const next = roleSelections.keys().next().value;
    if (next) editCareerRole(next);
    else { manual = true; skillsReady = true; renderProfile(); renderCourses(); updateSteps(); }
  }
  renderCareerHistory(); invalidate();
}

function metric(value, label) {
  const node = el("div", null, "metric");
  node.append(el("strong", value), el("span", label));
  return node;
}

function scoreBar(value, label) {
  const bar = el("progress", null, "bar");
  bar.max = 100;
  bar.value = value ?? 0;
  bar.setAttribute("aria-label", label);
  return bar;
}

function checklist(title, items) {
  const block = el("div");
  block.append(el("h3", title));
  for (const item of items) {
    const row = el("div", null, "check");
    row.append(el("span", item.listing_text || item.label || names(item.kind)),
      el("strong", statuses[item.status] || item.status, item.status));
    block.append(row);
  }
  if (!items.length) block.append(el("p", "None listed.", "muted"));
  return block;
}

function missingJobSkills(result) {
  const section = el("details", null, "profile-section");
  section.append(el("summary", "Add skills required by this job you already have here:"));
  section.append(el("p", "Browse the catalog skills, knowledge, tools, and activities associated with this career. Add only those you already have.", "muted hint"));
  const input = el("input");
  input.type = "search";
  input.placeholder = "Search this job's missing skills";
  input.setAttribute("aria-label", "Search missing skills for " + result.title);
  const count = el("p", "", "muted hint");
  count.setAttribute("aria-live", "polite");
  const list = el("div", null, "candidates");
  section.append(input, count, list);
  let candidates = null;
  let loading = false;
  function render() {
    if (candidates === null) return;
    const combined = combinedCareerSkills();
    const missing = candidates.filter((skill) => !["self_reported", "verified"].includes(combined.get(skill.feature_id)?.status));
    const query = input.value.trim().toLowerCase();
    const visible = missing.filter((skill) => (skill.label + " " + names(skill.category_id)).toLowerCase().includes(query));
    count.textContent = `${visible.length} of ${missing.length} skills available to add`;
    list.replaceChildren();
    for (const skill of visible) {
      const row = el("div", null, "check");
      const text = el("div");
      text.append(el("strong", skill.label), el("p", names(skill.category_id), "muted hint"));
      const add = button("Add skill", () => {
        const existing = selections.get(skill.feature_id);
        if (existing) existing.status = "self_reported";
        addSelection(skill, null, true);
      });
      add.setAttribute("aria-label", "Add " + skill.label + " from job " + result.title);
      row.append(text, add);
      list.append(row);
    }
    if (!visible.length) list.append(el("p", missing.length ? "No skills match your search." : "All available skills for this job are already in your profile.", "muted hint"));
  }
  input.addEventListener("input", render);
  section.addEventListener("toggle", async () => {
    if (!section.open || loading || candidates !== null) return;
    loading = true;
    count.textContent = "Loading job skills…";
    try {
      const response = await api("/api/job-skills", {soc_code: result.soc_code, profile: profilePayload()});
      if (!section.isConnected) return;
      candidates = response.options;
      jobSkillPanels.set(section, render);
      render();
    } catch (error) {
      count.textContent = error.message + " Close and reopen this section to retry.";
    } finally { loading = false; }
  });
  return section;
}

let recommendationPanelId = 0;
function qualificationResources(result, listing = null) {
  const section = el("details", null, "profile-section qualification-resources");
  section.append(el("summary", "Find training and contacts for qualification gaps"));
  const exploreDirectory = el("a", "Explore more options (opens new tab)", "primary-link");
  const directoryUrl = () => "/directory?soc=" + encodeURIComponent(result.soc_code || "") + "&zip=" + encodeURIComponent($("zip-code").value.trim());
  exploreDirectory.href = directoryUrl();
  exploreDirectory.target = "_blank";
  exploreDirectory.rel = "noopener noreferrer";
  exploreDirectory.addEventListener("click", () => {
    exploreDirectory.href = directoryUrl();
  });
  section.append(exploreDirectory);
  section.append(el("p", "Find up to two nearby campus programs and three online programs in subjects linked to this job. Degree and field requirements filter the results before location. Schools, contact details, and delivery options come from the federal IPEDS directory.", "muted hint"));
  const id = `resource-zip-${++recommendationPanelId}`;
  const form = el("form", null, "resource-search");
  const label = el("label", "US ZIP code");
  label.htmlFor = id;
  const zip = el("input");
  zip.id = id; zip.inputMode = "numeric"; zip.maxLength = 10;
  zip.required = true; zip.pattern = "[0-9]{5}(-[0-9]{4})?";
  zip.value = $("zip-code").value;
  const submit = el("button", "Find options"); submit.type = "submit";
  const message = el("p", "Enter a ZIP code to find options.", "muted hint");
  message.setAttribute("role", "status");
  const content = el("div");
  form.append(label, zip, submit); section.append(form, message, content);
  let request = 0;
  // Shows US numbers as (877) 445-7180 instead of a run of digits; anything else stays as listed.
  function formatPhone(phone) {
    const digits = phone.replace(/\D/g, "").replace(/^1(?=\d{10}$)/, "");
    return digits.length === 10 ? `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}` : phone.trim();
  }
  function link(label, href, context = "", note = "") {
    const node = el("a", label);
    // Screen-reader link lists show links out of context, so name the provider each link belongs to.
    if (context) node.append(el("span", " " + context, "visually-hidden"));
    if (note) node.append(el("span", " " + note));
    node.href = href;
    // Only websites open in a new tab; tel: and mailto: hand off to the phone or mail app.
    if (/^https?:/i.test(href)) { node.target = "_blank"; node.rel = "noopener noreferrer"; }
    return node;
  }
  function resource(item) {
    const row = el("div", null, "resource-option");
    row.append(el("h4", item.name), el("p", item.kind, "muted hint"), el("p", item.reason));
    for (const text of [item.organization, item.address, item.location_basis]) {
      if (text) row.append(el("p", text, "hint"));
    }
    const contacts = el("div", null, "resource-links");
    if (item.url) contacts.append(link("Explore options", item.url, item.name ? "at " + item.name : "", "(opens new tab)"));
    if (item.phone) {
      const phone = String(item.phone);
      if (/^[+()\d\s.\-]+$/.test(phone)) contacts.append(link("Call " + formatPhone(phone), "tel:" + phone.replace(/[^+\d]/g, ""), item.name ? "at " + item.name : ""));
      else contacts.append(el("span", "Phone: " + phone));
    }
    if (item.email) {
      const email = String(item.email);
      if (/^[^\s@;]+@[^\s@;]+\.[^\s@;]+$/.test(email)) contacts.append(link("Email " + email, "mailto:" + email));
      else contacts.append(el("span", "Email: " + email));
    }
    if (!item.phone && !item.email) row.append(el("p", "Phone and email are not listed here; use the website to find contact details.", "muted hint"));
    row.append(contacts, el("p", item.source, "muted hint"));
    return row;
  }
  async function load(focus = null) {
    if (!form.reportValidity()) return;
    const version = ++request;
    submit.disabled = true; message.textContent = "Finding qualification gaps and options…";
    content.replaceChildren();
    try {
      const response = await api("/api/recommendations", {profile: profilePayload(),
        zip_code: zip.value.trim(), soc_code: result.soc_code, listing,
        ...(focus ? {focus_label: focus} : {})});
      if (version !== request || !section.isConnected) return;
      if (!response.education) throw new Error("Restart the local Career Match server to load the university program database.");
      $("zip-code").value = zip.value.trim(); saveActiveProfile();
      message.textContent = response.gaps.length
        ? `Options for ${response.title} · ZIP ${response.zip_code}`
        : "No qualification gaps were identified in the available evidence. These are general career exploration options.";
      if (response.gaps.length) {
        const gapLabel = el("label", "Qualification to explore");
        const select = el("select"); select.id = id + "-focus"; gapLabel.htmlFor = select.id;
        for (const gap of response.gaps) {
          const option = el("option", gap.label + " · " + (gap.status === "unknown" ? "Unassessed" : gap.status === "partially_met" ? "Partial" : "Reported gap"));
          option.value = gap.label; select.append(option);
        }
        select.value = response.focus;
        select.addEventListener("change", () => load(select.value));
        content.append(gapLabel, select);
        content.append(el("p", "Programs below follow the job’s subject and degree requirements. Your selected qualification guides the additional career searches.", "muted hint"));
      }
      content.append(el("h3", "University and college programs"), el("p", response.education.basis, "muted hint"));
      if (response.education.location_note) content.append(el("p", response.education.location_note, "muted hint"));
      const showProgramGroups = ["available", "no_programs"].includes(response.education.status);
      for (const [heading, items, empty] of (showProgramGroups ? [
        ["Nearby campus programs · up to 2", response.in_person, "No campus programs meet the subject, award level, and location filters. Unrelated programs are excluded."],
        ["Online programs · up to 3", response.online, "No fully distance-deliverable programs meet these subject and award-level filters."]
      ] : [])) {
        content.append(el("h3", heading));
        for (const item of items) content.append(resource(item));
        if (!items.length) content.append(el("p", empty, "muted hint"));
      }
      if (response.explore_more.length) {
        const more = el("details"); more.append(el("summary", "Explore more programs in this job’s subjects"));
        for (const item of response.explore_more) more.append(resource(item));
        content.append(more);
      }
      const support = el("details"); support.append(el("summary", "Career contacts and additional searches"));
      support.append(el("p", "These contacts and search tools can help with your selected qualification. Search results need review; they are separate from the subject-matched program recommendations above.", "muted hint"));
      for (const item of response.support_resources) support.append(resource(item));
      content.append(support, el("p", response.education.note, "muted hint"), el("p", response.note, "muted hint"));
    } catch (error) {
      if (version === request) message.textContent = error.message + " Try Find options again.";
    } finally { if (version === request) submit.disabled = false; }
  }
  form.addEventListener("submit", (event) => { event.preventDefault(); load(); });
  section.addEventListener("toggle", () => {
    if (section.open) {
      zip.value = $("zip-code").value;
      if (zip.value.trim()) load();
    } else { ++request; submit.disabled = false; }
  });
  return section;
}

// Plain-language comparison of the user's years with the career's typical experience.
function experienceNote(experience) {
  if (!experience || experience.typical_years == null) return "";
  const typical = experience.typical_years >= 1 ? yearsLabel(experience.typical_years)
    : experience.typical_years > 0 ? "less than a year" : "no prior experience";
  const basis = experience.typical_years_basis === "job_zone_median"
    ? "for its preparation level (O*NET Job Zone)" : "of related work (O*NET)";
  const level = {executive: "executive", manager: "manager", lead: "team lead"}[experience.responsibility_level];
  if (experience.status === "unassessed") {
    return `This career typically asks for ${experience.typical_years > 0 ? "at least " : ""}${typical} ${basis}. ` +
      "Add years to each job in your profile to include experience in the match score.";
  }
  const have = experience.qualifying_basis === "user_report_for_target"
    ? `you reported ${yearsLabel(experience.qualifying_years)} for this career`
    : `you have ${yearsLabel(experience.qualifying_years)} that count` +
      (level ? ` (years below ${level} level count half)` : "");
  const effect = experience.status === "met" ? "Experience is not reducing this score."
    : `Match score reduced by ${pct((1 - experience.multiplier) * 100)} for the experience gap.`;
  return `Typically needs ${experience.typical_years > 0 ? "at least " : ""}${typical} ${basis}; ${have}. ${effect}`;
}

function careerCard(result) {
  const card = el("article", null, "result");
  card.append(el("h3", result.title));
  const measures = el("div", null, "metrics");
  measures.append(metric(pct(result.score), "Match score"),
    metric(pct(result.coverage_pct), "Skill coverage"),
    metric(pct(result.relevance_score), "Profile relevance"));
  card.append(measures, scoreBar(result.score, "Match score"));
  const experience = experienceNote(result.experience);
  if (experience && result.experience.status === "below_typical") card.append(el("p", experience, "hint"));
  const details = el("details");
  const share = Math.round((result.coverage_share ?? 0) * 100);
  details.append(el("summary", "Score breakdown"), el("p", result.description),
    el("p", `Match score combines profile relevance (${100 - share}%) with skill coverage (${share}%). ` +
      "Skill coverage is the share of this job's important skills, knowledge, and activities that you hold. " +
      `Evidence coverage, including skills marked not held: ${pct(result.assessment.assessed_importance_coverage_pct)}.`, "muted"));
  if (experience) details.append(el("p", experience, "muted"));
  const groups = el("div", null, "pills");
  for (const [name, group] of Object.entries(result.groups)) {
    groups.append(el("span", names(name) + " · " + group.points.toFixed(1) + " points", "pill"));
  }
  details.append(groups);
  const selected = result.features.filter((feature) => feature.group && result.groups[feature.group]);
  if (selected.length) {
    details.append(el("h3", "Relevance by selection"));
    for (const feature of selected) {
      const row = el("div", null, "check");
      const value = feature.status === "unknown" ? "Not assessed"
        : feature.status === "not_held" ? "Not held"
        : feature.source_reference ? pct(feature.contribution * 100) : "No catalog link";
      row.append(el("span", feature.label), el("strong", value));
      details.append(row);
    }
  }
  for (const [title, items] of [
    ["Reported gaps", result.assessment.confirmed_or_reported_gaps],
    ["Important skills to assess", result.assessment.important_unassessed_features]
  ]) {
    details.append(el("h3", title));
    const list = el("ul");
    for (const item of items.slice(0, 8)) list.append(el("li", item.label));
    details.append(items.length ? list : el("p", "None to show.", "muted"));
  }
  card.append(details);
  const saveMatch = button(savedMatches.has(result.soc_code) ? "Saved match" : "Save match", () => {
    savedMatches.set(result.soc_code, {soc_code: result.soc_code, title: result.title});
    saveMatch.textContent = "Saved match";
    renderSavedMatches();
    saveActiveProfile();
  });
  card.append(saveMatch);
  if (mode === "discover") card.append(button("Add to comparison", () => addTarget(result)));
  card.append(missingJobSkills(result));
  card.append(qualificationResources(result));
  return card;
}

function postingCard(result) {
  const card = el("article", null, "result");
  card.append(el("h3", result.title));
  const measures = el("div", null, "metrics");
  measures.append(metric(pct(result.score), "Fit on assessed criteria"),
    metric(pct(result.assessed_weight_pct), "Rubric assessed"),
    metric(statuses[result.qualification_status] || "None listed", "Mandatory requirements"));
  card.append(measures, checklist("Mandatory checklist", result.hard_requirements));
  card.append(el("h3", "Graded criteria"));
  for (const criterion of result.graded_criteria) {
    const row = el("div", null, "check");
    row.append(el("span", criterion.listing_text + " · weight " + criterion.weight),
      el("strong", criterion.fit_pct == null ? "Unknown" : pct(criterion.fit_pct), criterion.status));
    card.append(row);
  }
  card.append(qualificationResources(result, structuredClone(posting)));
  return card;
}

async function run(offset = 0) {
  if (!manual && role?.id === "custom" &&
      ![...combinedCareerSkills().values()].some((item) => ["self_reported", "verified"].includes(item.status))) {
    status("Add a skill you used in your custom role before running a match.", true);
    $("evidence-step").scrollIntoView({block: "nearest"});
    return;
  }
  const version = ++resultsVersion;
  jobSkillPanels.clear();
  const activeMode = mode;
  $("results").replaceChildren();
  status(mode === "insights" ? "Scoring every career for your profile…" : "Calculating…");
  const payload = {profile: profilePayload(), offset};
  if (mode === "compare") payload.targets = [...targets.keys()];
  if (mode === "posting") payload.listing = posting;
  try {
    const result = await api("/api/" + mode, payload);
    if (version !== resultsVersion) return;
    if (activeMode === "insights") {
      if (!result.careers_scored) {
        status("No careers scored yet. Add a skill, knowledge area, or work activity.");
        return;
      }
      status();
      $("results").append(insightsView(result));
      return;
    }
    if (activeMode === "posting") {
      status();
      $("results").append(postingCard(result));
      return;
    }
    const careers = activeMode === "discover" ? result.results : result;
    if (!careers.length) {
      status("No matches yet. Try adding a skill, knowledge area, or work activity.");
      return;
    }
    status(activeMode === "discover" ? `Showing ${offset + 1}–${offset + careers.length} of ${result.total} careers` : "");
    $("results").append(...careers.map(careerCard));
    if (activeMode === "discover") {
      const paging = el("div", null, "actions");
      if (offset) paging.append(button("Previous results", () => run(Math.max(0, offset - 12))));
      if (result.has_more) paging.append(button("Next results", () => run(offset + 12)));
      $("results").append(paging);
    }
  } catch (error) {
    if (version === resultsVersion) status(error.message, true);
  }
}

function addTarget(job) {
  if (targets.size >= 4 && !targets.has(job.soc_code)) {
    status("Choose up to four careers at a time.", true);
    return;
  }
  targets.set(job.soc_code, job);
  showMode("compare");
}

function postingControls(area) {
  area.append(el("h2", posting.title));
  area.append(el("p", posting.source_reference, "muted"));
  const actions = el("div", null, "actions");
  actions.append(button("Load sample answers", () => {
    posting = structuredClone(setup.posting);
    loadProfile(setup.posting_profile);
    showMode("posting");
    run();
  }), button("Check fit", () => run(), ""));
  area.append(actions);
  const inputs = el("details");
  inputs.open = true;
  inputs.append(el("summary", "Your answers for this posting"));
  if (posting.hard_requirements?.some((item) => item.kind === "related_experience_years")) {
    const years = el("input");
    years.id = "required-related-years";
    years.type = "number";
    years.min = "0";
    years.step = "any";
    years.value = experienceYears[posting.soc_code] ?? "";
    years.addEventListener("input", () => {
      if (years.value === "") delete experienceYears[posting.soc_code];
      else experienceYears[posting.soc_code] = Number(years.value);
      invalidate();
    });
    const label = el("label", "Related years for the mandatory experience check");
    label.htmlFor = years.id;
    inputs.append(label, years);
  }
  const answers = listingAnswers[posting.listing_id] ??= {};
  for (const criterion of posting.graded_criteria) {
    const row = el("div", null, "criterion");
    row.append(el("strong", criterion.listing_text));
    if (criterion.kind === "proficiency") {
      row.append(el("p", "Set the proficiency level on the matching skill in Your profile.", "muted"));
    } else {
      const field = criterion.kind === "rubric" ? el("select") : el("input");
      field.setAttribute("aria-label", criterion.listing_text);
      if (criterion.kind === "rubric") {
        selectOptions(field, [["", "Not assessed"], ...criterion.anchors.map((label, i) => [i, label])]);
      } else {
        field.type = "number";
        field.min = "0";
        field.step = "any";
        field.placeholder = "Related years";
      }
      field.value = answers[criterion.criterion_id] ?? "";
      field.addEventListener("input", () => {
        if (field.value === "") delete answers[criterion.criterion_id];
        else answers[criterion.criterion_id] = Number(field.value);
        invalidate();
      });
      row.append(field);
    }
    inputs.append(row);
  }
  area.append(inputs);
  const editor = el("details");
  editor.append(el("summary", "Edit structured posting"));
  const input = el("textarea");
  input.setAttribute("aria-label", "Structured posting JSON");
  input.value = JSON.stringify(posting, null, 2);
  editor.append(input, button("Apply posting", async () => {
    const version = ++resultsVersion;
    try {
      const draft = JSON.parse(input.value);
      // Ask the scorer to validate the draft before replacing the visible posting.
      const profile = profilePayload();
      profile.listing_assessments = {};
      await api("/api/posting", {profile, listing: draft});
      if (version !== resultsVersion || mode !== "posting") return;
      posting = {...draft, graded_criteria: draft.graded_criteria || []};
      delete listingAnswers[posting.listing_id];
      showMode("posting");
    } catch (error) {
      if (version === resultsVersion) status(error.message, true);
    }
  }));
  area.append(editor);
}

function showMode(next) {
  mode = next;
  jobSkillPanels.clear();
  resultsVersion++;
  status();
  $("results").replaceChildren();
  for (const tab of document.querySelectorAll("[data-mode]")) {
    tab.setAttribute("aria-pressed", String(tab.dataset.mode === mode));
  }
  const area = $("mode-controls");
  area.replaceChildren();
  if (mode === "discover") {
    area.append(el("h2", "Find related careers"),
      el("p", "See where your selected skills and interests are used. Open a result to inspect the score.", "muted"),
      button("Find matches", () => run(), ""));
    $("results").append(el("div", "Your career matches will appear here.", "empty"));
  } else if (mode === "compare") {
    area.append(el("h2", "Compare up to four careers"),
      el("p", "Search by occupation title or code to check your profile against a target.", "muted"));
    const search = el("div");
    area.append(search);
    picker(search, {
      label: "Search occupations", path: "/api/jobs",
      describe: (job) => job.title + " · " + job.soc_code, choose: addTarget
    });
    const chosen = el("div", null, "actions");
    for (const job of targets.values()) {
      chosen.append(button(job.title + " ×", () => { targets.delete(job.soc_code); showMode(mode); }));
    }
    area.append(chosen);
    const compare = button("Compare selected careers", () => run(), "");
    compare.disabled = !targets.size;
    area.append(compare);
  } else if (mode === "insights") {
    area.append(el("h2", "Career insights"),
      el("p", "Statistics across every career your profile scores on: where you fit, how ready you are, your strongest skills, and the skills that would close the most gaps.", "muted"),
      button("Show my insights", () => run(), ""));
    $("results").append(el("div", "Your career statistics will appear here.", "empty"));
  } else {
    postingControls(area);
  }
  saveActiveProfile();
}

function militaryStatus(message = "", error = false) {
  const node = $("military-status");
  node.textContent = message;
  node.hidden = !message;
  node.classList.toggle("error", error);
}

function profileReadyToSearch() {
  const hasTitle = Boolean($("name").value.trim() && $("branch").value &&
    role && (role.id !== "custom" || $("custom-title").value.trim()));
  const hasCareerSkills = roleSelections.size > 0 && [...combinedCareerSkills().values()]
    .some((item) => ["self_reported", "verified"].includes(item.status));
  return (((manual || hasTitle) && skillsReady) || hasCareerSkills);
}

function updateSteps() {
  $("remove-military-code").hidden = !militaryCode;
  renderCareerHistory();
  const hasName = Boolean($("name").value.trim());
  const hasBranch = hasName && Boolean($("branch").value);
  const hasTitle = hasBranch && Boolean(role && (role.id !== "custom" || $("custom-title").value.trim()));
  const customRole = hasBranch && role?.id === "custom";
  const evidenceHost = $(customRole ? "custom-role-skills-host" : "standard-evidence-host");
  if ($("evidence-step").parentElement !== evidenceHost) evidenceHost.append($("evidence-step"));
  $("custom-skill-sections").hidden = !role;
  $("general-skill-picker").hidden = Boolean(role);
  $("evidence-title").textContent = customRole
    ? ($("custom-title").value.trim() ? "Skills gained as " + $("custom-title").value.trim() : "Skills gained in this job")
    : "Skills used in matching";
  $("branch-step").hidden = !hasName;
  $("mos-step").hidden = !hasTitle;
  $("rank-step").hidden = !hasTitle;
  $("title-step").hidden = !hasBranch;
  $("custom-step").hidden = !customRole;
  const hasProfile = manual || hasTitle || customRole;
  $("scope-step").hidden = !hasTitle && !customRole;
  $("years-step").hidden = !hasTitle && !customRole;
  $("evidence-step").hidden = !hasProfile || !skillsReady;
  $("matching").hidden = !searchStarted || !profileReadyToSearch();
  $("role-instruction").textContent = role
    ? "Choosing an MOS attaches the skills linked to that job code, and your responsibility in the role adds the skills of your skill level. Adding your rank can add rank-specific duties. Review them, remove any you haven’t used, or add others with the search below each category."
      : "Add civilian work or general experience skills here. For military skills, record the military job title and MOS first.";
  renderMilitaryCredentials();
  $("military-next-actions").hidden = !role;
  if (!manual && role) $("evidence-title").textContent = "Skills earned in this military job / MOS";
}

function resetRole() {
  automaticSkillVersion++;
  for (const section of customSkillSections.values()) section.close();
  roleSkillVersion++;
  militaryVersion++;
  suggestionVersion++;
  skillsReady = false;
  role = null;
  selections = manualSelections;
  $("role-selection").hidden = true;
  $("custom-title").value = "";
  $("military-qualification-name").value = "";
  $("role-scope").value = "";
  $("role-years").value = "";
  $("scope-description").hidden = true;
  $("military-results").replaceChildren();
  $("suggestion-step").hidden = true;
  $("role-skills-step").hidden = true;
  $("role-skill-candidates").replaceChildren();
  earnedStatus();
  militaryStatus();
}

function resetCode() {
  resetRole();
  militaryCode = null;
  militaryTitles = [];
  $("military-selection").hidden = true;
  $("grade").replaceChildren();
  scopeOptions();
}

function enterManual() {
  manual = true;
  resetCode();
  $("branch").value = "";
  $("course-branch").value = "";
  $("course-branch").dispatchEvent(new Event("change"));
  selections = manualSelections;
  skillsReady = true;
  $("manual").hidden = true;
  renderProfile();
  renderCourses();
  updateSteps();
}

function degreeNeedsField() {
  return !["", "none", "high_school"].includes($("degree").value);
}

function updateDegreeField() {
  $("degree-field-step").hidden = !degreeNeedsField();
  earnedStatus();
}

function rankOptions(category) {
  const groups = {enlisted: ["E", 9], officer: ["O", 10], warrant_officer: ["W", 5]};
  const families = groups[category] ? [groups[category]] : Object.values(groups);
  return [["", "Choose rank / pay grade"], ...families.flatMap(([family, count]) =>
    Array.from({length: count}, (_, i) => [family + (i + 1), family + (i + 1)])),
    ["unknown", "Rank not recorded"]];
}

async function loadMilitary() {
  if (!militaryCode) return;
  const version = ++militaryVersion;
  const params = new URLSearchParams({id: militaryCode.military_code_id});
  const grade = $("grade").value;
  if (grade && grade !== "unknown") params.set("grade", grade);
  militaryStatus("Loading job titles…");
  try {
    const result = await api("/api/military/profile?" + params);
    if (version !== militaryVersion) return;
    militaryStatus();
    militaryTitles = result.titles;
    updateSteps();
  } catch (error) {
    if (version === militaryVersion) militaryStatus(error.message, true);
  }
}

function skillSearchParams() {
  const params = {
    family: $("category").value || "all",
    selected: [...combinedCareerSkills().values()].filter((item) => ["self_reported", "verified"].includes(item.status))
      .slice(-24).map((item) => item.feature_id).join(","),
  };
  if (!manual && militaryCode) {
    params.mos = militaryCode.military_code_id;
    if ($("grade").value && $("grade").value !== "unknown") params.grade = $("grade").value;
    if (role && role.id !== "custom") params.role = role.id;
    if (role?.entry.scope) params.responsibility = role.entry.scope;
  }
  return params;
}

let automaticSkillVersion = 0;
// Attach the job code's linked skills as soon as an MOS is chosen. Rank is optional;
// choosing one later adds any rank-specific duties. Skills the user removed stay removed.
async function attachAutomaticSkills() {
  const version = ++automaticSkillVersion;
  const entry = role?.entry;
  const grade = $("grade").value === "unknown" ? "" : $("grade").value;
  if (manual || !entry || !militaryCode) return;
  const scope = entry.scope || "";
  const context = JSON.stringify([militaryCode.military_code_id, grade, role.id, scope]);
  // Skills the person removed stay removed (dismissedSkills), so returning to an
  // earlier responsibility can safely re-attach that level's skills.
  if (entry.automaticSkillContexts?.at(-1) === context) return;
  militaryStatus("Attaching skills for this job code…");
  const params = new URLSearchParams({mos: militaryCode.military_code_id});
  if (grade) params.set("grade", grade);
  if (role.id !== "custom") params.set("role", role.id);
  if (scope) params.set("responsibility", scope);
  try {
    const result = await api("/api/skills/automatic?" + params);
    if (version !== automaticSkillVersion || role?.entry !== entry) return;
    entry.dismissedSkills ??= new Set();
    let added = 0;
    // Skills a skill level added follow the responsibility: lowering it removes them.
    const current = new Set(result.options.map((item) => item.id));
    for (const [id, item] of entry.selections) {
      if (item.automatic && item.skillLevel && !current.has(id)) entry.selections.delete(id);
    }
    for (const item of result.options) {
      const held = entry.selections.get(item.id);
      if (held?.automatic) Object.assign(held, {skillLevel: item.skill_level || "", reason: item.reason});
      if (held || entry.dismissedSkills.has(item.id) || !canAddSelection(item.id)) continue;
      entry.selections.set(item.id, {feature_id: item.id, label: item.label,
        category_id: item.category_id, family: item.family, status: "self_reported",
        level: null, direct: true, courses: new Set(), automatic: true, reason: item.reason,
        skillLevel: item.skill_level || ""});
      added++;
    }
    entry.automaticSkillContexts = [...entry.automaticSkillContexts || [], context];
    refreshSkills();
    const donor = result.donor ? ` from ${result.donor.branch} ${result.donor.code}, which has the same title` : "";
    const levels = (result.skill_levels || []).filter((level) => level.included).map((level) => level.label);
    const levelNote = levels.length ? ` Includes skill-level requirements through ${levels.at(-1)}.`
      : result.skill_levels?.length && !scope ? " Choose your responsibility in this role to add the skills of your skill level." : "";
    militaryStatus(result.source === "none"
      ? "No skills are linked to this job code yet. Add the skills you used with the search under each category below."
      : `${added} skill${added === 1 ? "" : "s"} attached${donor}. They appear under each category below; remove any you didn’t use.${levelNote}`);
    saveActiveProfile();
  } catch (error) {
    if (version !== automaticSkillVersion || role?.entry !== entry) return;
    militaryStatus("Skills could not be attached. Choose the MOS again to retry, or add skills below. " + error.message, true);
  }
}

async function refreshSuggestions() {
  const version = ++suggestionVersion;
  if ($("evidence-step").hidden) return;
  const params = new URLSearchParams({...skillSearchParams(), family: "all", suggest: "1",
    exclude: [...combinedCareerSkills().keys()].join(",")});
  try {
    const result = await api("/api/skills?" + params);
    if (version !== suggestionVersion) return;
    renderSuggestions(result.options.filter((item) => !combinedCareerSkills().has(item.id)));
  } catch {
    if (version === suggestionVersion) $("suggestion-step").hidden = true;
  }
}

function renderSuggestions(candidates) {
  const area = $("military-results");
  area.replaceChildren();
  $("suggestion-step").hidden = !candidates.length;
  const list = el("div", null, "candidates");
  for (const item of candidates) {
    const row = el("div", null, "check");
    const label = el("div");
    label.append(el("strong", item.label), el("p", item.reason, "muted hint"));
    if (item.source_url && /^https?:\/\//i.test(item.source_url)) {
      const source = el("a", "Source", "hint");
      source.href = item.source_url;
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      label.append(source);
    }
    const add = button("Add", () => addSelection(item));
    add.setAttribute("aria-label", "Add suggested skill " + item.label);
    row.append(label, add);
    list.append(row);
  }
  area.append(list);
}

function chooseRole(title) {
  resetRole();
  manual = false;
  if (title.occupation) {
    militaryCode = title.occupation;
    $("military-selection").textContent = codeLabel(militaryCode);
    $("military-selection").hidden = false;
    scopeOptions();
    selectOptions($("grade"), rankOptions(militaryCode.personnel_category));
    $("grade").value = "";
  } else if (!militaryCode) selectOptions($("grade"), rankOptions());
  const key = crypto.randomUUID();
  roleSelections.set(key, {selections: new Map(), scope: "", years: null, title: "", roleId: title.id,
    credentials: new Map(), qualifications: new Map(), courseIds: new Set(),
    label: title.label, code: militaryCode, grade: $("grade").value,
    branch: $("branch").value, titles: militaryTitles});
  role = {...title, entry: roleSelections.get(key)};
  selections = role.entry.selections;
  skillsReady = true;
  $("custom-title").value = role.entry.title;
  $("role-scope").value = role.entry.scope;
  $("role-years").value = role.entry.years ?? "";
  updateScope();
  $("role-selection").textContent = title.label;
  $("role-selection").hidden = title.id === "custom";
  renderProfile();
  renderCourses();
  renderRoleSkills();
  updateSteps();
  invalidate();
  if (title.id === "custom") $("custom-title").focus();
  else if (militaryCode) loadRoleSkills();
  attachAutomaticSkills();
  refreshSuggestions();
}

async function loadRoleSkills() {
  if (!militaryCode || !role || role.id === "custom") return;
  const version = ++roleSkillVersion;
  const params = new URLSearchParams({id: militaryCode.military_code_id, role: role.id});
  if ($("grade").value && $("grade").value !== "unknown") params.set("grade", $("grade").value);
  if (role.entry.scope) params.set("responsibility", role.entry.scope);
  role.entry.skillLoading = true;
  role.entry.skillError = "";
  renderRoleSkills();
  try {
    const result = await api("/api/military/profile?" + params);
    if (version !== roleSkillVersion) return;
    role.entry.sourceSkills = result.role_skills;
  } catch (error) {
    if (version !== roleSkillVersion) return;
    role.entry.skillError = error.message;
  }
  if (version !== roleSkillVersion) return;
  role.entry.skillLoading = false;
  renderRoleSkills();
}

function setRoleMilitaryCode(row) {
  const previous = militaryCode?.military_code_id;
  militaryVersion++;
  roleSkillVersion++;
  militaryCode = row;
  const grade = $("grade").value;
  selectOptions($("grade"), rankOptions(row.personnel_category));
  // Keep a compatible grade; otherwise ask the user to select one for this assignment.
  $("grade").value = rankOptions(row.personnel_category).some(([value]) => value === grade) ? grade : "";
  if (role) {
    if (previous !== row.military_code_id && role.id !== "custom") {
      // Preserve the held title and confirmed skills when changing the assignment MOS.
      role.entry.title = role.entry.title || role.label;
      role.id = "custom";
      role.entry.roleId = "custom";
      role.entry.sourceSkills = [];
      $("custom-title").value = role.entry.title;
      $("role-selection").hidden = true;
    }
    Object.assign(role.entry, {code: row, grade: $("grade").value});
  }
  $("military-selection").textContent = codeLabel(row);
  $("military-selection").hidden = false;
  scopeOptions();
  if (role) role.entry.scope = $("role-scope").value;
  updateSteps(); invalidate(); loadMilitary();
  if (role && role.id !== "custom") loadRoleSkills();
  attachAutomaticSkills();
  refreshSuggestions();
}

function setRoleGrade() {
  if (role) role.entry.grade = $("grade").value;
  updateSteps(); invalidate();
  if (role && role.id !== "custom") loadRoleSkills();
  attachAutomaticSkills();
  refreshSuggestions();
}

function removeRoleMilitaryCode() {
  automaticSkillVersion++;
  militaryVersion++;
  roleSkillVersion++;
  suggestionVersion++;
  militaryCode = null;
  militaryTitles = [];
  $("military-selection").textContent = "";
  $("military-selection").hidden = true;
  scopeOptions();
  const grade = $("grade").value;
  selectOptions($("grade"), rankOptions());
  $("grade").value = grade;
  if (role) {
    if (role.id !== "custom") {
      role.entry.title = role.entry.title || role.label;
      role.id = "custom";
      role.entry.roleId = "custom";
      $("custom-title").value = role.entry.title;
      $("role-selection").hidden = true;
    }
    Object.assign(role.entry, {code: null, titles: [], sourceSkills: [], skillLoading: false, skillError: ""});
  }
  updateSteps(); renderProfile(); renderRoleSkills();
  invalidate(); refreshSuggestions(); saveActiveProfile();
  militaryStatus("MOS removed. Choose another MOS for this job whenever you’re ready.");
}

function renderRoleSkills() {
  const section = $("role-skills-step");
  const area = $("role-skill-candidates");
  area.replaceChildren();
  section.hidden = !role || role.id === "custom";
  if (section.hidden) return;
  if (role.entry.skillLoading) {
    area.append(el("p", "Loading skills from this job title's descriptions…", "muted hint"));
    return;
  }
  if (role.entry.skillError) {
    area.append(el("p", role.entry.skillError, "error"), button("Retry job skills", loadRoleSkills));
    return;
  }
  const skills = role.entry.sourceSkills || [];
  if (!skills.length) {
    area.append(el("p", "No supported skill mappings are available for this title yet. Use the category and search below to add skills you used.", "muted hint"));
    return;
  }
  area.append(el("p", `${skills.length} linked skills · confirm each skill you have`, "muted hint"));
  const list = el("div", null, "candidates");
  for (const skill of skills) {
    const row = el("div", null, "check");
    const text = el("div");
    text.append(el("strong", skill.label));
    const evidence = el("details");
    evidence.append(el("summary", "Description evidence"));
    for (const item of skill.evidence) {
      evidence.append(el("p", item.evidence_text, "muted hint"));
      const link = el("a", item.scope_label || "Official description", "hint");
      link.href = item.source_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      evidence.append(link);
    }
    text.append(evidence);
    const held = ["self_reported", "verified"].includes(selections.get(skill.feature_id)?.status);
    const direct = selections.get(skill.feature_id)?.direct;
    const add = button(held && direct ? "Added" : held ? "Also used in this job" : "Add skill", () => {
      const existing = selections.get(skill.feature_id);
      if (existing && existing.status !== "verified") existing.status = "self_reported";
      addSelection(skill);
    });
    add.disabled = held && direct;
    add.setAttribute("aria-label", (held && direct ? "Added " : "Add job skill ") + skill.label);
    row.append(text, add);
    list.append(row);
  }
  area.append(list);
}

function updateScope(event) {
  const value = $("role-scope").value;
  if (role) role.entry.scope = value;
  const hint = responsibility.find(([id]) => id === value)?.[2] || "";
  $("scope-description").textContent = hint ? hint + (militaryCode && !manual
    ? " Sets which skill level of your MOS adds its skills." : "") : "";
  $("scope-description").hidden = !hint;
  renderCareerHistory();
  if (value) wizardStatus();
  if (!event || !role || manual) return;
  // A new responsibility changes the skill level, so its skills are re-attached.
  if (role.id !== "custom") loadRoleSkills();
  attachAutomaticSkills();
  refreshSuggestions();
}

const wizardPages = () => [...document.querySelectorAll(".wizard-page")];

// A page is skipped when nothing on it applies, such as military training in a civilian-only profile.
function wizardPageAvailable(page) {
  if (page.dataset.page === "skills") return !$("evidence-step").hidden;
  if (page.dataset.page === "training") return !$("military-credentials-step").hidden || !$("career-history").hidden;
  return true;
}

function wizardStatus(message = "") {
  $("wizard-status").textContent = message;
  $("wizard-status").hidden = !message;
}

function wizardValidate(page) {
  if (page.dataset.page === "about" && !$("name").value.trim()) {
    $("name").focus();
    return "Enter your name to continue.";
  }
  if (page.dataset.page === "job" && !manual && militaryCode && role && !$("role-scope").value) {
    $("role-scope").focus();
    return "Choose your responsibility in this role. It sets which skill level of your MOS adds its skills.";
  }
  if (page.dataset.page === "job" && !manual && !roleSelections.size &&
      !(role && $("branch").value && (role.id !== "custom" || $("custom-title").value.trim()))) {
    return $("branch").value
      ? "Choose or type the job title you held, or use civilian skills only."
      : "Choose your branch, or use civilian skills only.";
  }
  return "";
}

function renderWizard(focus = false) {
  const pages = wizardPages();
  wizardIndex = Math.max(0, Math.min(wizardIndex, pages.length - 1));
  // Civilian-only profiles have no military training step; other steps stay listed so the count is stable.
  const visible = pages.filter((page) => page === pages[wizardIndex] ||
    !(manual && page.dataset.page === "training" && $("career-history").hidden));
  pages.forEach((page, index) => { page.hidden = index !== wizardIndex; });
  const current = pages[wizardIndex];
  const progress = $("wizard-progress");
  progress.replaceChildren(...visible.map((page) => {
    const item = el("li", page.dataset.title);
    if (page === current) item.setAttribute("aria-current", "step");
    else if (pages.indexOf(page) < wizardIndex) item.className = "done";
    return item;
  }));
  const position = visible.indexOf(current) + 1;
  progress.setAttribute("aria-label", `Profile steps, step ${position} of ${visible.length}`);
  $("wizard-back").disabled = wizardIndex === 0;
  $("wizard-next").hidden = wizardIndex === pages.length - 1;
  if (current.dataset.page === "review") renderReview();
  if (focus) {
    $("career-workspace").scrollIntoView({block: "start"});
    const target = current.querySelector("h3");
    target.tabIndex = -1;
    target.focus({preventScroll: true});
  }
}

function goToWizardPage(name) {
  wizardIndex = Math.max(0, wizardPages().findIndex((page) => page.dataset.page === name));
  wizardStatus();
  renderWizard(true);
}

function stepWizard(direction) {
  const pages = wizardPages();
  if (direction > 0) {
    const problem = wizardValidate(pages[wizardIndex]);
    wizardStatus(problem);
    if (problem) return;
  } else wizardStatus();
  updateSteps();
  let next = wizardIndex + direction;
  while (next > 0 && next < pages.length - 1 && !wizardPageAvailable(pages[next])) next += direction;
  wizardIndex = next;
  renderWizard(true);
}

function renderReview() {
  const summary = $("review-summary");
  summary.replaceChildren();
  const row = (term, value) => summary.append(el("dt", term), el("dd", value));
  row("Name", $("name").value.trim() || "Not entered");
  if ($("zip-code").value.trim()) row("ZIP code", $("zip-code").value.trim());
  const jobs = [...roleSelections].map(([key, entry]) => {
    const info = roleMetadata(entry, key);
    return [entry.title || info.label || "Untitled job", info.code?.code, yearsLabel(entry.years)].filter(Boolean).join(" · ");
  });
  row("Military jobs", jobs.length ? jobs.join("; ") : manual ? "Civilian skills only" : "None recorded");
  const years = [...roleSelections.values()].map((entry) => entry.years).filter((value) => value != null);
  if (roleSelections.size) row("Years of experience", years.length
    ? yearsLabel(years.reduce((sum, value) => sum + value, 0)) + (years.length < roleSelections.size ? " · some jobs have no years entered" : "")
    : "Not entered · career matches will not consider experience");
  const combined = [...combinedCareerSkills().values()];
  const held = combined.filter((item) => ["self_reported", "verified"].includes(item.status));
  row("Skills and certificates", `${held.length} held` + (combined.length > held.length ? ` · ${combined.length - held.length} not held or not assessed` : ""));
  const degree = $("degree").selectedOptions[0];
  row("Highest degree", [degree?.value ? degree.text : "Not assessed",
    degreeNeedsField() ? $("degree-field").value.trim() : ""].filter(Boolean).join(" · "));
  row("General certifications", credentials.size ? [...credentials.values()].map((item) => item.label).join("; ") : "None");
}

function searchStatus(message = "") {
  $("search-status").textContent = message;
  $("search-status").hidden = !message;
}

function startSearch() {
  searchStarted = true;
  updateSteps();
  showMode("discover");
  run();
  $("matching").scrollIntoView({block: "start"});
}

function requestSearch() {
  if (!profileReadyToSearch()) {
    searchStatus("Add at least one skill or credential before searching. Use Back to add skills.");
    return;
  }
  searchStatus();
  const saved = profileStore.profiles.find((item) => item.id === profileStore.active);
  $("save-dialog-title").textContent = saved ? "Update your saved profile before searching?" : "Save this profile before searching?";
  $("save-dialog-text").textContent = saved
    ? `This updates “${saved.name}” in this browser with your latest changes.`
    : "Saving keeps your profile and any matches you save in this browser, so you can come back to it later.";
  $("save-dialog-name").value = $("name").value.trim();
  $("save-dialog-error").hidden = true;
  $("save-dialog").showModal();
}

function initializeWizard() {
  $("wizard-back").addEventListener("click", () => stepWizard(-1));
  $("wizard-next").addEventListener("click", () => stepWizard(1));
  $("search-matches").addEventListener("click", requestSearch);
  $("add-career-role").addEventListener("click", () => goToWizardPage("job"));
  $("add-next-career-role").addEventListener("click", () => goToWizardPage("job"));
  $("name").addEventListener("input", () => wizardStatus());
  const dialog = $("save-dialog");
  $("save-dialog-save").addEventListener("click", (event) => {
    const name = $("save-dialog-name").value.trim();
    if (!name) {
      event.preventDefault();
      $("save-dialog-error").textContent = "Enter a name for this profile, or search without saving.";
      $("save-dialog-error").hidden = false;
      $("save-dialog-name").focus();
    }
  });
  dialog.addEventListener("close", () => {
    if (dialog.returnValue === "save") {
      $("name").value = $("save-dialog-name").value.trim();
      storageRecoveryNeeded = false;
      saveActiveProfile(true);
      startSearch();
    } else if (dialog.returnValue === "skip") startSearch();
    dialog.returnValue = "";
  });
  renderWizard();
}

function renderRebuild(status) {
  const track = $("rebuild-track");
  const known = Boolean(status?.step && status?.total);
  track.classList.toggle("indeterminate", !known);
  if (known) {
    const percent = Math.round((status.step - 1) / status.total * 100);
    $("rebuild-bar").style.width = Math.max(percent, 3) + "%";
    track.setAttribute("aria-valuenow", percent);
  } else {
    $("rebuild-bar").style.width = "";
    track.removeAttribute("aria-valuenow");
  }
  const parts = [];
  if (!status) parts.push("Waiting for the app server…");
  else {
    if (known) parts.push(`Step ${status.step} of ${status.total}: ${status.label}`);
    else parts.push(status.label || "Working");
    if (status.started_at) {
      const minutes = Math.floor((Date.now() - Date.parse(status.started_at)) / 60000);
      parts.push(minutes < 1 ? "started just now" : `started ${minutes} min ago`);
    }
  }
  $("rebuild-detail").textContent = parts.join(" · ");
}

// While the database is rebuilt the app cannot load, so show progress and reload when it is ready.
async function watchRebuild() {
  document.body.classList.add("rebuilding");
  $("rebuild-panel").hidden = false;
  wizardStatus();
  for (;;) {
    const status = await api("/api/status").catch(() => null);
    if (status && !status.rebuilding) {
      location.reload();
      return;
    }
    renderRebuild(status);
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
}

// Career insights: statistics across every scored career, from /api/insights.
const readinessTiers = [
  ["ready", "Ready with your education", "tier-ready"],
  ["one_step", "One education step away", "tier-step"],
  ["more_preparation", "Needs more preparation", "tier-more"],
];

function barList(title, intro, rows, max, describe) {
  const section = el("section", null, "insight-section");
  section.append(el("h3", title));
  if (intro) section.append(el("p", intro, "muted hint"));
  if (!rows.length) section.append(el("p", "Nothing to show yet.", "muted"));
  const list = el("ul", null, "hbars");
  for (const row of rows) {
    const {label, value, display, detail} = describe(row);
    const item = el("li", null, "hbar");
    item.title = [label, display, detail].filter(Boolean).join(" · ");
    const text = el("div", null, "hbar-text");
    text.append(el("span", label, "hbar-label"), el("strong", display, "hbar-value"));
    const track = el("div", null, "hbar-track");
    const fill = el("div", null, "hbar-fill");
    fill.style.width = `${max ? Math.max(2, 100 * value / max) : 0}%`;
    track.append(fill);
    item.append(text, track);
    if (detail) item.append(el("span", detail, "muted hint hbar-detail"));
    list.append(item);
  }
  section.append(list);
  return section;
}

function readinessSection(result) {
  const section = el("section", null, "insight-section");
  section.append(el("h3", "How ready are you for your top matches?"));
  if (!result.education) {
    section.append(el("p", "Add your highest degree on the Education step to compare your education with what these careers typically need.", "muted"),
      button("Go to Education", () => goToWizardPage("education")));
    return section;
  }
  const counts = readinessTiers.map(([key]) => result.readiness[key]?.length || 0);
  const total = counts.reduce((sum, value) => sum + value, 0);
  section.append(el("p", `Your top ${result.top_n} matches, grouped by the education their O*NET Job Zone typically calls for.`, "muted hint"));
  const stack = el("div", null, "stack");
  stack.setAttribute("role", "img");
  stack.setAttribute("aria-label", readinessTiers.map(([, label], i) => `${label}: ${counts[i]}`).join(", "));
  readinessTiers.forEach(([, label, style], i) => {
    if (!counts[i]) return;
    const part = el("div", String(counts[i]), "stack-part " + style);
    part.style.flexGrow = String(counts[i]);
    part.title = `${label}: ${counts[i]} of ${total}`;
    stack.append(part);
  });
  const legend = el("ul", null, "legend");
  readinessTiers.forEach(([, label, style], i) => {
    const key = el("li");
    key.append(el("span", null, "swatch " + style), el("span", `${label} (${counts[i]})`));
    legend.append(key);
  });
  section.append(stack, legend);
  const columns = el("div", null, "tier-columns");
  for (const [key, label] of readinessTiers) {
    const column = el("div", null, "tier-column");
    column.append(el("h4", "Best " + label.charAt(0).toLowerCase() + label.slice(1)));
    const careers = result.best_by_readiness[key] || [];
    if (!careers.length) column.append(el("p", "None in your scored careers.", "muted hint"));
    for (const career of careers.slice(0, 3)) {
      const row = el("div", null, "tier-career");
      row.append(el("span", career.title), el("strong", pct(career.score)));
      const add = button("Compare", () => addTarget({soc_code: career.soc_code, title: career.title}), "text-button");
      add.setAttribute("aria-label", "Compare " + career.title);
      row.append(add);
      column.append(row);
    }
    columns.append(column);
  }
  section.append(columns);
  return section;
}

function insightsView(result) {
  const view = el("div", null, "insights");
  const best = result.best_match;
  const ready = result.readiness?.ready?.length;
  const tiles = el("div", null, "metrics insight-tiles");
  tiles.append(
    metric(best ? pct(best.score) : "—", best ? "Best match · " + best.title : "Best match"),
    metric(pct(result.top10_average_coverage_pct), "Average skill coverage, top 10"),
    metric(`${result.careers_scored.toLocaleString()} / ${result.careers_total.toLocaleString()}`, "Careers your profile scores on"),
    metric(String(result.held_count), "Skills and credentials held"),
    metric(result.education ? `${ready} / ${result.top_n}` : "—", "Top matches ready with your education"));
  view.append(tiles);
  const grid = el("div", null, "insight-grid");
  const fieldMax = Math.max(0, ...result.career_fields.map((row) => row.count));
  grid.append(barList("Where your top matches are", `Career fields of your top ${result.top_n} matches.`,
    result.career_fields, fieldMax, (row) => ({label: row.label, value: row.count,
      display: String(row.count), detail: "Best: " + row.best_title + " · " + pct(row.best_score)})));
  const areaMax = Math.max(0, ...result.composition.map((row) => row.count));
  grid.append(barList("Your profile at a glance", "Held items by type, across all jobs.",
    result.composition, areaMax, (row) => ({label: row.area, value: row.count, display: String(row.count)})));
  view.append(grid, readinessSection(result));
  const grid2 = el("div", null, "insight-grid");
  const strengthMax = Math.max(0, ...result.strengths.map((row) => row.coverage_points));
  grid2.append(barList("Your strongest transferable skills",
    "Held skills that add the most coverage across your top matches.", result.strengths, strengthMax,
    (row) => ({label: row.label, value: row.coverage_points, display: "+" + row.coverage_points.toFixed(1) + " pts",
      detail: `Important in ${row.important_in} of ${result.top_n} top matches`})));
  const gapMax = Math.max(0, ...result.skills_to_build.map((row) => row.coverage_points));
  const gaps = barList("Skills to build next",
    "Missing skills and knowledge that would raise your coverage the most across your top matches.",
    result.skills_to_build, gapMax, (row) => ({label: row.label, value: row.coverage_points,
      display: "+" + row.coverage_points.toFixed(1) + " pts", detail: `Important in ${row.important_in} of ${result.top_n} top matches`}));
  gaps.classList.add("insight-gaps");
  grid2.append(gaps);
  view.append(grid2, el("p", result.interpretation, "muted hint"));
  return view;
}

let demoProfiles = [];

// Demo profiles open as their own saved profile, so the active profile is never overwritten.
function loadDemoProfile(demo) {
  saveActiveProfile();
  let profile = profileStore.profiles.find((item) => item.demo === demo.demo);
  if (!profile) {
    profile = {id: crypto.randomUUID(), name: demo.name, demo: demo.demo};
    profileStore.profiles.push(profile);
  }
  Object.assign(profile, {name: demo.name, state: demo.state, updated: new Date().toISOString()});
  profileStore.active = profile.id;
  restoreState(demo.state);
  renderProfileMenu();
  storageRecoveryNeeded = false;
  persistProfiles();
  profileStatus(`Opened demo profile ${demo.name}. It is saved in this browser like any other profile.`);
  searchStarted = true;
  updateSteps();
  wizardIndex = wizardPages().length - 1;
  renderWizard();
  showMode("insights");
  run();
  $("matching").scrollIntoView({block: "start"});
}

async function initializeDemoProfiles() {
  const host = $("demo-profiles");
  try {
    demoProfiles = (await api("/api/demo-profiles")).profiles;
  } catch { demoProfiles = []; }
  host.replaceChildren();
  if (!demoProfiles.length) {
    host.append(button("Load sample profile", loadSampleProfile));
    return;
  }
  host.append(el("span", "Try a demo profile:", "demo-label"));
  for (const demo of demoProfiles) {
    const load = button(demo.name.replace(/\s*\(demo\)$/i, ""), () => loadDemoProfile(demo));
    load.title = demo.summary;
    load.setAttribute("aria-label", `Load demo profile ${demo.name}: ${demo.summary}`);
    const wrap = el("div", null, "demo-option");
    wrap.append(load, el("span", demo.summary, "muted hint"));
    host.append(wrap);
  }
}

function loadSampleProfile() {
  loadProfile(setup.sample);
  searchStarted = true;
  updateSteps();
  wizardIndex = wizardPages().length - 1;
  renderWizard();
  showMode("discover");
  run();
  if (matchMedia("(max-width: 760px)").matches) {
    $("mode-controls").scrollIntoView({block: "start"});
  }
}

async function start() {
  $("zip-code").addEventListener("input", saveActiveProfile);
  const openProfile = (event) => {
    event.preventDefault();
    $("career-workspace").scrollIntoView({block: "start"});
    $("name").focus({preventScroll: true});
  };
  $("start-profile").addEventListener("click", openProfile);
  $("nav-profile").addEventListener("click", openProfile);
  $("nav-saved").addEventListener("click", (event) => {
    event.preventDefault();
    $("saved-profiles-menu").open = true;
    $("saved-profiles-menu").scrollIntoView({block: "start"});
    $("saved-profile").focus({preventScroll: true});
  });
  try {
    const status = await api("/api/status").catch(() => null);
    if (status?.rebuilding) {
      watchRebuild();
      return;
    }
    setup = await api("/api/setup");
    posting = structuredClone(setup.posting);
    for (const anchor of setup.anchors) {
      if (!anchors.has(anchor.feature_id)) anchors.set(anchor.feature_id, []);
      const examples = anchors.get(anchor.feature_id);
      if (!examples.some((example) => example.value === anchor.value)) examples.push(anchor);
    }
    selectOptions($("category"), Object.entries(setup.skill_families));
    initializeCustomSkillSections();
    const degreeLabels = {
      none: "No degree", high_school: "High school diploma or equivalent",
      associates: "Associate’s degree", bachelors: "Bachelor’s degree",
      masters: "Master’s degree", doctorate: "Doctorate"
    };
    selectOptions($("degree"), [["", "Not assessed"], ...setup.degrees.map((value) => [value, degreeLabels[value] || names(value)])]);
    selectOptions($("branch"), [["", "Choose branch"], ...setup.branches.map((branch) => [branch, branch])]);
    selectOptions($("course-branch"), [["", "All branches"],
      ...[...new Set([...setup.branches, "Joint"])].sort().map((branch) => [branch, branch])]);
    scopeOptions();
    const closeFeature = picker($("feature-picker"), {
      label: "Search all skills", path: "/api/skills",
      params: skillSearchParams, describe: (option) => option.label,
      choose: (option) => addSelection(option)
    });
    picker($("certificate-picker"), {
      label: "Search general civilian certifications (e.g. CompTIA)", path: "/api/options",
      params: () => ({category: "certifications"}),
      describe: (option) => option.label, choose: (option) => addCredential(option)
    });
    picker($("military-certificate-picker"), {
      label: "Search catalog certificates earned in this military job", path: "/api/options",
      params: () => ({category: "certifications"}),
      describe: (option) => option.label, choose: (option) => addCredential(option, true)
    });
    $("add-military-qualification").addEventListener("click", addMilitaryQualification);
    const closeCourse = picker($("course-picker"), {
      label: "Search schools and courses completed", path: "/api/courses",
      params: () => ({branch: $("course-branch").value}),
      describe: (course) => [course.title, course.branch, course.school].join(" · "),
      choose: addCourse
    });
    $("course-branch").addEventListener("change", closeCourse);
    const closeMilitary = picker($("military-picker"), {
      label: "Search military code or title", path: "/api/military",
      params: () => ({branch: $("branch").value}),
      describe: codeLabel,
      choose: setRoleMilitaryCode
    });
    $("remove-military-code").addEventListener("click", () => {
      closeMilitary();
      removeRoleMilitaryCode();
    });
    const closeTitle = picker($("title-picker"), {
      label: "Type or search job title held", search: searchJobTitles,
      params: () => ({branch: $("branch").value}),
      describe: (item) => item.label,
      choose: chooseRole,
      acceptText: useTypedJobTitle,
    });
    $("category").addEventListener("change", closeFeature);
    $("name").addEventListener("input", () => {
      updateSteps();
    });
    $("branch").addEventListener("change", () => {
      $("course-branch").value = $("branch").value;
      closeCourse();
      closeMilitary();
      closeTitle();
      resetCode();
      updateSteps();
      invalidate();
    });
    $("grade").addEventListener("change", () => {
      setRoleGrade();
    });
    $("custom-role").addEventListener("click", () => chooseRole({id: "custom", label: ""}));
    $("add-career-role").addEventListener("click", addCareerRole);
    $("add-next-career-role").addEventListener("click", addCareerRole);
    $("custom-title").addEventListener("input", () => {
      role.entry.title = $("custom-title").value;
      updateSteps();
      invalidate();
    });
    $("role-scope").addEventListener("change", updateScope);
    $("role-years").addEventListener("input", setRoleYears);
    $("manual").addEventListener("click", () => { enterManual(); showMode("discover"); });
    $("degree").addEventListener("change", () => { updateDegreeField(); invalidate(); });
    $("degree-field").addEventListener("input", () => { earnedStatus(); invalidate(); });
    $("clear").addEventListener("click", () => {
      startNewEntry();
      searchStarted = false;
      updateSteps();
      goToWizardPage("about");
    });
    for (const tab of document.querySelectorAll("[data-mode]")) {
      tab.addEventListener("click", () => showMode(tab.dataset.mode));
    }
    renderProfile();
    updateSteps();
    showMode("discover");
    initializeProfiles();
    initializeWizard();
    initializeDemoProfiles();
  } catch (error) {
    if (error.status === 503) {
      watchRebuild();
      return;
    }
    militaryStatus(error.message, true);
    // The wizard cannot run without setup data, so say why on the page that is showing.
    const message = error.status ? error.message : "The app could not reach its server.";
    wizardStatus(message + " Reload the page to try again.");
    $("wizard-next").disabled = true;
  }
}

start();
