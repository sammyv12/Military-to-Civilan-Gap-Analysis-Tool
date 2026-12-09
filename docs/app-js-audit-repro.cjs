// Audit-only reproductions. Assertions document current defects, not desired behavior.
// Run: node docs/app-js-audit-repro.cjs
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(path.join(__dirname, '../app/app.js'), 'utf8').replace(/start\(\);\s*$/, '');
function node() {
  return {value:'', hidden:false, children:[], events:{}, textContent:'',classList:{toggle(){}},
    replaceChildren(...children){this.children=children;}, append(...children){this.children.push(...children);},
    setAttribute(){}, addEventListener(name,callback){this.events[name]=callback;},focus(){},scrollIntoView(){}};
}
function session(shared) {
  const fields = new Map();
  const context = vm.createContext({assert,console,structuredClone,crypto:require('node:crypto').webcrypto,
    document:{createElement:node,querySelectorAll:()=>[],addEventListener(){},getElementById(id){
      if(!fields.has(id))fields.set(id,node());return fields.get(id);}},
    localStorage:{getItem:key=>shared[key]||null,setItem:(key,value)=>{shared[key]=value;}}});
  vm.runInContext(source + `
    selectOptions=()=>{};
    renderProfile=renderCourses=renderRoleSkills=refreshSuggestions=renderCareerHistory=
      renderMilitaryCredentials=renderCredentials=updateSteps=militaryStatus=earnedStatus=()=>{};
    enterManual=()=>{manual=true;role=null;selections=manualSelections;};
    posting={listing_id:'audit',graded_criteria:[]};
    $('name').value='Audit example';
    profilesReady=true;
    manual=true;
    const fixtureSkill={feature_id:'skill',label:'Skill',status:'self_reported',level:2,courses:new Set(),direct:true};
    manualSelections.set('skill',fixtureSkill);
    profileStore={version:1,active:'one',profiles:[{id:'one',name:'Audit example',state:captureState()}]};
  `,context);
  return code=>vm.runInContext(code,context);
}
const shared={};
const run=session(shared);
run(`
  roleSelections.set('job',{selections:new Map(),credentials:new Map(),qualifications:new Map(),courseIds:new Set(),title:'Original job'});
  saveActiveProfile();
  loadProfile({selections:[]});
  // Actual showMode calls saveActiveProfile, as does the delegated sample click.
  saveActiveProfile();
  assert.equal(decodeState(profileStore.profiles[0].state).roleSelections.size,0);
  console.log('CONFIRMED: loading a sample replaces the active saved career');

  assert.throws(()=>validateBackup({version:1,active:null,profiles:[]}));
  console.log('CONFIRMED: valid last-profile deletion state is rejected on load');

  const invalid=decodeState(captureState());
  invalid.credentials.set('broken',null);
  const invalidBackup={version:1,active:'broken',profiles:[{id:'broken',name:'Broken',state:encodeState(invalid)}]};
  validateBackup(invalidBackup);
  assert.throws(()=>renderCredentialList(document.createElement('div'),validateState(invalidBackup.profiles[0].state).credentials));
  console.log('CONFIRMED: backup validation accepts a null credential that crashes its renderer');

  profileStore={version:1,active:null,profiles:[]};
  manualSelections.set('unsaved',fixtureSkill);
  saveActiveProfile();
  assert.equal(profileStore.profiles.length,0);
  assert.throws(()=>validateBackup(JSON.parse(JSON.stringify(profileStore))));
  console.log('CONFIRMED: exporting a never-saved draft produces an empty, rejected backup');

  manualSelections.clear();
  manualSelections.set('skill',{...fixtureSkill,status:'not_held'});
  addSelection({id:'skill',label:'Skill',status:'self_reported'});
  assert.equal(manualSelections.get('skill').status,'not_held');
  console.log('CONFIRMED: re-adding a not-held skill leaves its status not_held');
`);
// Two tabs share storage but keep independent snapshots of the profile collection.
const first=session(shared),second=session(shared);
first(`profileStore.profiles.push({id:'from-first',name:'First tab',state:captureState()});saveActiveProfile();`);
second(`saveActiveProfile();`);
assert.equal(JSON.parse(shared['career-match.profiles.v1']).profiles.some(p=>p.id==='from-first'),false);
console.log('CONFIRMED: saving a stale second tab removes a profile created in the first tab');
