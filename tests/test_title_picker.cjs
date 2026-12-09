// Run with: node tests/test_title_picker.cjs
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(path.join(__dirname, '../app/app.js'), 'utf8').replace(/start\(\);\s*$/, '');
function node(tag) {
  return {tag, children: [], events: {}, value: '', hidden: false, isConnected: true,
    setAttribute(key,value){this[key]=value;},
    append(...children){this.children.push(...children);},
    replaceChildren(...children){this.children=children;},
    addEventListener(event,callback){this.events[event]=callback;},
    contains(child){return this===child || this.children.some(c=>c.contains?.(child));},
    focus(){}, querySelector(tag){for(const child of this.children){if(child.tag===tag)return child;const found=child.querySelector?.(tag);if(found)return found;}},
  };
}
let timer;
const context = {assert, console, URLSearchParams, document:{createElement:node},
  setTimeout(callback){timer=callback;return 1;}, clearTimeout(){timer=undefined;},
  async flushTimer(){if(timer)await timer();}};
(async()=>{
  await vm.runInNewContext(source + `
  (async()=>{
    const calls=[];
    api=async(path)=>{
      calls.push(path);
      if(path.startsWith('/api/military/titles?')) { const error=new Error('Page not found.');error.status=404;throw error; }
      return {options:[{military_code_id:'A:enlisted:00G',code:'00G',title:'Operations',branch:'Army'}],has_more:false};
    };
    const fallback=await searchJobTitles(new URLSearchParams({branch:'Army',q:'Operations'}));
    assert.equal(calls.length,2);
    assert.equal(fallback.options[0].id,'mos');
    assert.equal(fallback.options[0].occupation.code,'00G');
    assert.equal(fallback.options[0].label,'Operations');
    api=async()=>{const error=new Error('Server error');error.status=500;throw error;};
    await assert.rejects(searchJobTitles(new URLSearchParams()),/Server error/);
    const host=document.createElement('div');
    let typed, selected;
    picker(host,{label:'Job title',params:()=>({branch:'Army'}),
      search:async()=>fallback, describe:item=>item.label, choose:item=>{selected=item;},
      acceptText:value=>{typed=value;}});
    const wrap=host.children[0];
    const [label,input,menu,announcer,actions]=wrap.children;
    assert.equal(label.tag,'label');
    assert.equal(label.htmlFor,input.id,'the visible label names the search field');
    assert.equal(input['aria-controls'],menu.id);
    const next=actions.children[0];
    assert.equal(next.disabled,true);
    input.value='Operations Sergeant';input.events.input();
    assert.equal(next.disabled,false,'Next appears enabled as soon as text is entered');
    await flushTimer();
    assert.equal(menu.hidden,false,'suggestions open while searching');
    assert.equal(menu.children[0].textContent,'Operations');
    assert.match(announcer.textContent,/^1 suggestion\./,'the result count is announced');
    menu.children[0].events.click();
    assert.equal(selected.occupation.code,'00G');
    assert.equal(menu.hidden,true);
    input.value='  My own job title  ';input.events.input();
    next.events.click();
    assert.equal(typed,'My own job title','Next uses entered text without requiring a catalog selection');
    assert.equal(input.value,'');
    assert.equal(next.disabled,true);
    const offlineHost=document.createElement('div');
    picker(offlineHost,{label:'Job title',search:async()=>{throw new Error('Page not found.');},
      describe:item=>item.label,choose:()=>{},acceptText:value=>{typed=value;}});
    const [,offlineInput,offlineMenu,,offlineActions]=offlineHost.children[0].children;
    offlineInput.value='Signal planner';offlineInput.events.input();
    await flushTimer();
    assert.match(offlineMenu.children[0].textContent,/choose Next/);
    assert.equal(offlineActions.children[0].disabled,false);
    offlineActions.children[0].events.click();
    assert.equal(typed,'Signal planner','search errors do not block typed titles');
    console.log('Title search fallback, automatic menu opening, and Next button checks passed');
  })();`, context);
})().catch(error=>{console.error(error);process.exitCode=1;});
