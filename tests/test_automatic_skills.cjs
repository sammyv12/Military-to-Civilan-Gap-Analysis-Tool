// Run with: node tests/test_automatic_skills.cjs
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(require('node:path').join(__dirname, '../app/app.js'), 'utf8').replace(/start\(\);\s*$/, '');
const fields = new Map();
const document = {getElementById(id) {
  if (!fields.has(id)) fields.set(id, {value:'', hidden:false, textContent:'', classList:{toggle(){}}});
  return fields.get(id);
}};
vm.runInNewContext(source + `
(async () => {
  renderProfile = renderCourses = renderRoleSkills = renderMilitaryCredentials =
    renderCareerHistory = refreshSuggestions = invalidate = saveActiveProfile = () => {};
  customSkillSections.set('leadership', {});
  const options = ['leadership','technical','communication','problem_solving','activities','knowledge','tools']
    .flatMap(family => Array.from({length:3}, (_,i) => ({id:family+i,label:family+i,family,category_id:'software',relevance:8})));
  let calls=0;
  api = async () => { calls++; return {options, source:'description'}; };
  manual=false;
  role={id:'custom',entry:{selections:new Map()}};
  selections=role.entry.selections;
  await attachAutomaticSkills();
  assert.equal(calls,0,'blank assignment stays empty');
  militaryCode={military_code_id:'A:enlisted:25B'};
  await attachAutomaticSkills();
  assert.equal(calls,1,'choosing an MOS attaches skills without a rank');
  assert.equal(selections.size,21,'every returned skill is attached');
  $('grade').value='unknown';
  await attachAutomaticSkills();
  assert.equal(calls,1,'an unrecorded rank is the same as no rank');
  selections.delete('leadership0');
  role.entry.dismissedSkills=new Set(['leadership0']);
  $('grade').value='E5';
  await attachAutomaticSkills();
  assert.equal(calls,2,'a recorded rank fetches rank-specific skills');
  assert.equal(selections.size,20,'removed skills stay removed when the rank changes');
  await attachAutomaticSkills();
  assert.equal(calls,2,'the same MOS and rank is fetched once');
  const saved=decodeState(encodeState(role.entry));
  assert.equal(saved.automaticSkillContexts.length,2,'attachment history survives saving');
  assert.equal(saved.dismissedSkills.has('leadership0'),true,'removed skills survive saving');
  assert.equal(saved.selections.has('leadership0'),false);
  $('grade').value='E6';
  await attachAutomaticSkills();
  assert.equal(selections.size,20,'changing rank does not duplicate or restore skills');
  $('grade').value='E7';
  let resolve;
  api=()=>new Promise(done=>{resolve=done;});
  const pending=attachAutomaticSkills();
  role={id:'custom',entry:{selections:new Map()}};
  selections=role.entry.selections;
  resolve({options, source:'description'});
  await pending;
  assert.equal(selections.size,0,'late responses cannot populate another job');
  militaryCode=null;
  $('grade').value='E5';
  await attachAutomaticSkills();
  assert.equal(selections.size,0,'rank alone does not attach skills');
  console.log('MOS-only attachment, all skills, removal memory, persistence, deduplication, and stale-response checks passed');
})()
`, {document,assert,console,URLSearchParams}).catch(error => {console.error(error);process.exitCode=1;});
