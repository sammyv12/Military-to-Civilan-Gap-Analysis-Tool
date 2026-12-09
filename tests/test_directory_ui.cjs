const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
function element(tag='input') {
  return {tag,value:'',children:[],events:{},attributes:{},
    addEventListener(name,handler){this.events[name]=handler;},
    append(...children){this.children.push(...children);},
    replaceChildren(...children){this.children=children;},
    setAttribute(name,value){this.attributes[name]=value;},reportValidity(){return true;},reset(){},focus(){}};
}
const fields=new Map();
const document={createElement:element,getElementById(id){if(!fields.has(id)) fields.set(id,element());return fields.get(id);}};
const calls=[];
let fail=false;
const history={replaceState(_a,_b,url){history.url=url;}};
const context=vm.createContext({document,URLSearchParams,location:{search:'?soc=15-1252.00&zip=00501&page=2'},history,
  fetch:async(url)=>{
    calls.push(new URL(url,'http://localhost').searchParams);
    if(fail) throw new Error('Service unavailable');
    const page=Number(calls.at(-1).get('page'));
    return {ok:true,json:async()=>({total:25,page,pages:3,has_previous:page>1,has_next:page<3,occupation:'Software Developers',
      options:Array.from({length:page===3?5:10},(_,i)=>({id:String((page-1)*10+i),title:'Computer Science',school:'Example School',award_title:'Bachelor’s',online_status:'all',url:'https://example.edu'}))})};
  }});
const source=fs.readFileSync(require('node:path').join(__dirname,'../app/directory.js'),'utf8')
  .replace(/search\(initial\.get\("page"\) \|\| 1\);\s*$/, 'globalThis.initialSearch=search(initial.get("page") || 1);');
(async()=>{
  vm.runInContext(source,context);
  await context.initialSearch;
  assert.equal(fields.get('zip').value,'00501');
  assert.equal(fields.get('limit-job').checked,true);
  assert.equal(calls.at(-1).get('page'),'2');
  assert.equal(fields.get('directory-results').children.length,10);
  assert.ok(history.url.includes('page=2'));
  fields.get('school').value='Unsubmitted change';
  await fields.get('directory-pagination').children[1].events.click();
  assert.equal(calls.at(-1).get('page'),'3');
  assert.equal(calls.at(-1).get('school'),null,'pagination retains applied filters');
  assert.equal(fields.get('directory-results').children.length,5);
  assert.equal(fields.get('directory-pagination').children[1].disabled,true);
  await vm.runInContext('search(1)',context);
  assert.equal(calls.at(-1).get('school'),'Unsubmitted change');
  assert.equal(calls.at(-1).get('page'),'1');
  fields.get('limit-job').checked=false;
  fields.get('zip').value='';
  await vm.runInContext('search(1)',context);
  assert.equal(calls.at(-1).get('soc'),null);
  assert.equal(calls.at(-1).get('zip'),null);
  fail=true;
  await vm.runInContext('search(1)',context);
  assert.ok(fields.get('directory-status').textContent.includes('could not be reached'));
  assert.equal(fields.get('directory-results').attributes['aria-busy'],'false');
  console.log('Directory filters, 10-result pages, stable paging, full-catalog scope, and error recovery passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
