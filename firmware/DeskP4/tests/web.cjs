// Browser-independent interaction and wire protocol checks. Run with Node 20+.
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2]||'DeskP4.html','utf8');
const src=html.split('<script>')[1].split('</script>')[0].replace(/\}\)\(\);\s*$/,';result({graph,simAct,action,render,onLine,setLink:x=>link=x,setId:x=>id=x,get:()=>[id,rev],getBytes:()=>buf.data});})();');
const make=(dataset={})=>({dataset,style:{},children:[],classList:{add(){},remove(){},toggle(){}},append(x){this.children.push(x)},setAttribute(k,v){this[k]=v}});
const ids={};for(const m of html.matchAll(/\bid="([\w-]+)"/g))ids[m[1]]=make();
const keys=[1,2,3,4].map(k=>make({k})),tabs=['demo','guide','logs'].map(tab=>make({tab})),events={};
const canvas={getContext(){return {createImageData(){return {data:new Uint8ClampedArray(400*300*4)}},putImageData(){}}}};
const document={createElement:()=>make(),getElementById(k){if(k.startsWith('pin')&&/^pin\d/.test(k))return ids.headerpins.children.find(e=>e.id===k);assert(ids[k],k);return ids[k]},addEventListener:(k,fn)=>events[k]=fn,querySelector(s){return s==='canvas'?canvas:keys[+s.match(/\d/)[0]-1]},querySelectorAll(s){
if(s==='[data-k]'||s==='.keys button')return keys;
if(s==='nav button')return tabs;
if(s==='#backs button,.keys button,#reset')return [...ids.backs.children,...keys,ids.reset];
if(s==='#headerpins button')return ids.headerpins.children;
if(s==='.steps input')return [];throw Error(s)}};
let app;const c={document,result:x=>app=x,TextEncoder,atob,setTimeout:()=>0,setInterval:()=>0,clearTimeout(){},confirm:()=>true,console};
vm.runInNewContext(src,c);
const current=()=>app.graph[app.get()[0]];
assert.equal(ids.keytable.children.length,4);assert.equal(ids.papertable.children.length,8);
assert.equal(ids.headerpins.children.length,63);assert.equal(ids.backs.children.length,3);
for(let k of '14434434414')keys[+k-1].onclick();
assert.equal(current().phase,1);assert.equal(current().stars,2);
ids.backs.children[1].onclick();assert.equal(current().note,2);assert.equal(current().t.join(''),'202');
ids.fast.onclick();ids.pass.onclick();ids.pass.onclick();assert.equal(current().stars,6);
assert.equal(current().phase,2);ids.reset.onclick();assert.equal(current().stars,2);
let tested=new Set();
for (let [k,m] of Object.entries(app.graph)){
 app.setId(+k);
 if(!tested.has(m.img)){
   tested.add(m.img);app.render();
   if(process.argv[3]){
     let data=fs.readFileSync(process.argv[3]+'/'+k+'.bin'),bytes=app.getBytes();
     for(let j=0;j<120000;j++)if(bytes[j*4]!==((data[j>>3]&(128>>(j%8)))?231:28))throw Error('pixel mismatch');
   }
 }
 if(!m.phase){ids.fast.onclick();assert.equal(current().phase,1);}
}
const board={ready:false,keys:false,wait:'HELLO',until:0,error:false};app.setLink(board);
app.onLine(board,'#D6 0 3 0 0 HELLO');assert.equal(board.ready,true);
app.onLine(board,'#D6 0 3 1 0 KEYS_ON');assert.equal(ids.keys.disabled,true);
app.onLine(board,'#D6 3 3 1 0 K1');assert.equal(current().page,1);
app.onLine(board,'#D6 3 3 1 180 PAPER_OK');assert.equal(ids.paper.disabled,true);
app.onLine(board,'#D6 3 3 1 -1 BUSY_NO_RISE');assert.equal(board.locked,true);
assert.equal(ids.alert.hidden,false);
console.log('PASS Browser logic (DOM stubs):',tested.size,'screen layouts, shortcut, return, approve, key injection, serial feedback, lockout.',process.argv[3]?'All pixels match C++ frames.':'');
