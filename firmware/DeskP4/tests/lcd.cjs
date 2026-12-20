/* Run the bundled page and its actual WebAssembly core with an in-memory canvas. */
'use strict';
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'../H02.html'),'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
let time=600, tick, keydown, image, dest;
const ctx={
  createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
  putImageData(f){image=f.data.slice()}, fillRect(){}, drawImage(_, ...args){dest=args}
};
const el=()=>({getContext:()=>ctx, setAttribute(){}, classList:{add(){},remove(){}},selectedIndex:0});
const elements=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],el()]));
const buttons=Array.from({length:4},el);
const document={getElementById:id=>elements[id],createElement:el,querySelectorAll:()=>buttons,
  addEventListener:(ev,fn)=>{if(ev==='keydown')keydown=fn}};
const env={document,atob,performance:{now:()=>time},setInterval:f=>{tick=f},setTimeout:f=>f()};
const a=vm.runInNewContext(script+'\napp',env);
const v=a.value;
const click=k=>buttons[k-1].onclick();
const advance=ms=>{time+=ms;tick()};
const sequence=keys=>[...keys].forEach(k=>click(+k));
const screen=elements.screen;
assert.equal(v(3),2);
assert.equal(elements.approve.disabled,true);
const first=image;
advance(600);
assert.notDeepEqual(image,first,'fish must change pose');
elements.wide.onclick();
assert.deepEqual(dest,[80,0,640,480]);
for(const [w,h,x0,scale] of [[320,240,0,1],[800,480,80,2]]){
  for(let x=-1;x<=w;x++){
    const expect=x<x0 || x>=w-x0?0:1+Math.floor((x-x0)/(scale*80));
    assert.equal(a.hit(x,198*scale,w,h),expect);
    assert.equal(a.hit(x,197*scale,w,h),0);
    assert.equal(a.hit(x,h,w,h),0);
  }
}
screen.getBoundingClientRect=()=>({left:0,top:0,width:400,height:240});
screen.onclick({clientX:390,clientY:220});
assert.equal(v(4),0,'wide letterbox ignored');
screen.onclick({clientX:315,clientY:220});
assert.equal(v(6),1200);
elements.h02.onclick();
advance(120050);
assert.equal(v(6),1080);
keydown({key:'2',target:{},preventDefault(){}});
advance(9000);
assert.equal(v(6),1080);
assert.equal(v(5),0);
click(2);advance(9950);
elements.boot.onclick();
assert.equal(v(9),0);
assert.equal(v(5),0);
click(4);
assert.equal(v(6),1070);
elements.jump.onclick();
assert.equal(v(6),0);
assert.equal(v(7),0,'timeout is not completion');
assert.equal(v(3),2);
click(4);
assert.equal(v(7),1);
sequence('343');
assert.equal(v(6),900);
click(4);
sequence('343');
assert.equal(v(4),0,'no countdown for packing');
sequence('4414');
assert.equal(v(2),1);
assert.equal(v(1),1);
assert.equal(v(3),2);
assert.equal(elements.approve.disabled,false);
elements.reject.onclick();
assert.equal(v(7),2);
assert.equal(v(10),1);
assert.equal(a.press(5,1),0);
click(4);
assert.equal(v(6),1200);
sequence('414');
assert.equal(v(1),2);
assert.equal(a.press(5,1),0);
elements.approve.onclick();
assert.equal(v(3),6);
assert.equal(a.press(5,2),0);
elements.boot.onclick();
assert.equal(v(3),6);
elements.reset.onclick();
assert.equal(v(1),2);
assert.equal(v(7),0);
assert.equal(v(3),2);
sequence('14434434414');
assert.equal(v(2),1);
assert.equal(v(1),3);
console.log('PASS H02 preview, touch boundaries, timing, reboot, resubmission, stale/duplicate approval');
if(process.argv[2]){
  const raw=Buffer.from(a.memory.buffer,a.frame(),320*240*2);
  fs.writeFileSync(process.argv[2],raw);
}
