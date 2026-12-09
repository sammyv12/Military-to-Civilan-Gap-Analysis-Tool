// Run with: node tests/test_demo_profiles.cjs
// Demo profiles restore through the app's own codec, and the insights view renders.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(path.join(__dirname, '../app/app.js'), 'utf8').replace(/start\(\);\s*$/, '');
const demos = JSON.parse(fs.readFileSync(path.join(__dirname, '../examples/demo_profiles.json'), 'utf8'));
function node(tag = 'div') {
  return {tag, value: '', hidden: false, textContent: '', title: '', children: [], style: {}, dataset: {},
    options: [], selectedOptions: [], classList: {toggle() {}, add() {}},
    replaceChildren(...children) { this.children = children; }, querySelector() { return node(); },
    querySelectorAll() { return []; }, dispatchEvent() {}, setAttribute() {}, addEventListener() {},
    focus() {}, scrollIntoView() {}, append(...children) { this.children.push(...children); }};
}
const nodes = new Map();
const storage = {};
const text = (item) => typeof item === 'string' ? item : [item.textContent, ...(item.children || []).map(text)].join(' ');
vm.runInNewContext(source + `
for (const demo of demos.profiles) {
  const state = validateState(demo.state);
  assert.ok(state.roleSelections.has(state.role.key), demo.name + ' has its active job');
  for (const entry of state.roleSelections.values()) {
    assert.ok(entry.selections.size > 5, demo.name + ' has attached skills');
    assert.ok(entry.dismissedSkills instanceof Set);
  }
}
assert.equal(demos.profiles.length, 6, 'three demos and a variant of each');
const variants = demos.profiles.filter((item) => / Variant /.test(item.name));
assert.equal(variants.length, 3);
for (const demo of variants) {
  const state = validateState(demo.state);
  const entry = state.roleSelections.get(state.role.key);
  assert.ok(entry.dismissedSkills.size > 0, demo.name + ' keeps its removed suggestions');
  for (const id of entry.dismissedSkills) assert.ok(!entry.selections.has(id), demo.name + ' does not hold ' + id);
}
validateBackup(demos);
const result = {careers_scored: 900, careers_total: 1016, top_n: 25, held_count: 21,
  best_match: {soc_code: '29-1141.01', title: 'Acute Care Nurses', score: 49.1, coverage_pct: 20.6},
  top10_average_coverage_pct: 19.8, education: 'high_school',
  composition: [{area: 'Skills', count: 7}, {area: 'Certifications', count: 2}],
  career_fields: [{code: '29', label: 'Healthcare practitioners and technical', count: 21, best_score: 49.1, best_title: 'Acute Care Nurses'}],
  readiness: {ready: [{}, {}], one_step: [{}], more_preparation: new Array(22).fill({}), unassessed: [], unknown: []},
  best_by_readiness: {ready: [{soc_code: '29-1126.00', title: 'Respiratory Therapists', score: 45.5, job_zone: 3}]},
  strengths: [{feature_id: 'a', label: 'Assisting and Caring for Others', important_in: 25, coverage_points: 1.66}],
  skills_to_build: [{feature_id: 'b', label: 'Psychology', important_in: 21, coverage_points: 1.43}],
  interpretation: 'note'};
const rendered = text(insightsView(result));
for (const expected of ['49.1%', 'Acute Care Nurses', 'Healthcare practitioners', 'Respiratory Therapists',
  'Psychology', '+1.4 pts', '2 / 25', 'Ready with your education (2)']) {
  assert.ok(rendered.includes(expected), 'insights view shows ' + expected);
}
const noDegree = text(insightsView({...result, education: null}));
assert.ok(noDegree.includes('Add your highest degree'), 'readiness asks for education when missing');

// One click opens a demo as its own saved profile and never overwrites the active one.
setup = {posting: JSON.parse(demos.profiles[0].state).posting};
posting = setup.posting; profilesReady = true;
renderWizard = refreshSuggestions = loadRoleSkills = () => {};
profileStore = {version: 1, active: 'mine', profiles: [{id: 'mine', name: 'Mine', state: captureState()}]};
loadDemoProfile(demos.profiles[2]);
assert.equal(profileStore.profiles.length, 2, 'the demo is added beside the existing profile');
assert.notEqual(profileStore.active, 'mine');
assert.equal(roleSelections.size, 2, 'both jobs restored');
assert.equal(mode, 'insights');
assert.ok(profilePayload().selections.length > 30);
// The stub select has no options, so only the inactive job keeps its responsibility here.
assert.deepEqual(profilePayload().work_experience.map((job) => job.years), [4, 5], 'each job sends its years');
assert.equal(profilePayload().work_experience[0].responsibility, 'junior');
assert.equal($('role-years').value, 5, 'the active job shows its years');
const ceo = {typical_years: 10, typical_years_basis: 'onet_related_work_experience', responsibility_level: 'executive',
  qualifying_years: 4.5, qualifying_basis: 'work_history', status: 'below_typical', multiplier: 0.725};
const note = experienceNote(ceo);
for (const expected of ['at least 10 years', '4.5 years that count', 'below executive level count half', '27.5%']) {
  assert.ok(note.includes(expected), 'experience note shows ' + expected);
}
assert.ok(experienceNote({...ceo, status: 'unassessed', qualifying_years: null}).includes('Add years'));
assert.equal(experienceNote({status: 'unassessed', typical_years: null}), '');
loadDemoProfile(demos.profiles[0]);
loadDemoProfile(demos.profiles[2]);
assert.equal(profileStore.profiles.length, 3, 'reloading a demo reuses its saved copy');
assert.equal(JSON.parse(localStorage.getItem(PROFILE_KEY)).profiles.length, 3);
console.log('Demo profile restore, one-click load and insights view checks passed');
`, {document: {createElement: node, getElementById(id) { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id); },
  querySelectorAll() { return []; }}, demos, assert, console, text, structuredClone, crypto, queueMicrotask, setTimeout,
  URLSearchParams, Event: function () {}, Option: function (label, value) { return {label, value}; },
  matchMedia: () => ({matches: false}), localStorage: {setItem(key, value) { storage[key] = value; }, getItem(key) { return storage[key] ?? null; }},
  fetch: async () => ({ok: true, json: async () => ({careers_scored: 0, options: [], results: []})})});
