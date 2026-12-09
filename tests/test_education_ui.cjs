// Exercise the real renderer and async handlers with API data, without a browser.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(path.join(__dirname, '../app/app.js'), 'utf8').replace(/start\(\);\s*$/, '');
const fields = new Map();
function node(tag) {
  return {tag, value:'', textContent:'', children:[], events:{}, isConnected:true,
    addEventListener(name, handler){this.events[name]=handler;}, setAttribute(){},
    append(...children){this.children.push(...children);},
    replaceChildren(...children){this.children=children;}, reportValidity(){return true;}};
}
const document = {createElement:node, getElementById(id){
  if (!fields.has(id)) fields.set(id,node('input'));
  return fields.get(id);
}};
function descendants(root) {return [root,...root.children.flatMap(descendants)];}
const result = vm.runInNewContext(source + `
(async () => {
  saveActiveProfile = () => {};
  profilePayload = () => ({education:{level:'high_school'}});
  $('zip-code').value = '00501';
  let payload;
  const item = (name) => ({name,kind:'Bachelor’s degree',reason:'Exact job-linked CIP subject',
    url:'https://example.edu/admissions',phone:'5555550100',source:'IPEDS fixture'});
  const response = {title:'Software Developer',zip_code:'00501',focus:'Programming',
    gaps:[{label:'Programming',status:'unknown'}],
    in_person:[item('Campus A'),item('Campus B')],
    online:[item('Online A'),item('Online B'),item('Online C')],
    explore_more:[item('Additional school')],support_resources:[item('Career contact')],
    education:{status:'available',basis:'Posting requires bachelors in Computer Science.',note:'Source snapshot'},note:'Confirm with schools'};
  api = async (url, body) => {assert.equal(url,'/api/recommendations');payload=body;return response;};
  const panel = qualificationResources({soc_code:'15-1252.00'});
  const directoryLink=panel.children.find(child=>child.tag==='a');
  assert.equal(directoryLink.textContent,'Explore more options (opens new tab)');
  assert.ok(directoryLink.href.includes('soc=15-1252.00') && directoryLink.href.includes('zip=00501'));
  assert.equal(directoryLink.target,'_blank');
  const form = panel.children.find(child=>child.tag==='form');
  await form.events.submit({preventDefault(){}});
  assert.equal(payload.zip_code,'00501');
  assert.equal(payload.soc_code,'15-1252.00');
  const headings = descendants(panel).filter(n=>n.tag==='h4').map(n=>n.textContent);
  assert.equal(headings.length,7,'five initial schools, one more school, and one separate contact');
  assert.ok(descendants(panel).some(n=>n.tag==='summary' && n.textContent.includes('Explore more programs')));
  assert.ok(descendants(panel).some(n=>n.tag==='summary' && n.textContent==='Career contacts and additional searches'));
  const anchors = descendants(panel).filter(n=>n.tag==='a');
  assert.ok(anchors.filter(n=>/^https?:/.test(n.href)).every(n=>n.target==='_blank' && n.rel==='noopener noreferrer'));
  assert.ok(anchors.filter(n=>/^(tel|mailto):/.test(n.href)).every(n=>!n.target),'phone and email links stay in the current tab');
  assert.equal(form.children.find(n=>n.tag==='button').disabled,false);
  response.education.status='already_reported';
  response.education.basis='Degree in a matching subject already reported.';
  response.in_person=[];response.online=[];response.explore_more=[];
  await form.events.submit({preventDefault(){}});
  assert.ok(descendants(panel).some(n=>n.textContent==='Degree in a matching subject already reported.'));
  assert.ok(!descendants(panel).some(n=>n.textContent.startsWith('No campus programs meet')),
    'an already held degree is not displayed as missing search results');
  api = async () => {throw new Error('Catalog unavailable');};
  await form.events.submit({preventDefault(){}});
  assert.ok(descendants(panel).some(n=>n.textContent.includes('Catalog unavailable')));
  assert.equal(form.children.find(n=>n.tag==='button').disabled,false,'error allows retry');
  console.log('Program rendering, separate support contacts, leading-zero ZIP, held-degree state, and retry passed');
})()
`, {document, assert, descendants, console, structuredClone});
Promise.resolve(result).catch(error=>{console.error(error);process.exitCode=1;});
