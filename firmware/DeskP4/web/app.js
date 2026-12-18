'use strict';
const $=s=>document.getElementById(s), all=s=>[...document.querySelectorAll(s)];
const tasks=['数学第 32 页','阅读 15 分钟','整理书包'],notes=['','数学第 4 题还要检查','再说说你读到了什么','再核对一下明天的课表'],labels=['未完成','完成中','已完成'];
const tabs=['demo','guide','logs'], pages=['首页','今日事项','修改状态','个人信息','我的愿望'];
let id=0,rev=0,sim=[0,0],link=null,log=[],active='demo';
const context=document.querySelector('canvas').getContext('2d',{alpha:false}),buf=context.createImageData(400,300);
function draw(i){
 const bytes=atob(frames[i]);let off=0;
 for(let row=0;row<300;row++){
  const idx=(bytes.charCodeAt(2*row)+256*bytes.charCodeAt(2*row+1))*50;
  for(let x=0;x<400;x++){
   const bit=strips.charCodeAt(idx+(x>>3)) & (128>>(x&7));
   buf.data[off++]=bit?231:28;buf.data[off++]=bit?234:36;buf.data[off++]=bit?222:33;buf.data[off++]=255;
  }
 }
 context.putImageData(buf,0,0);
}
function alertMsg(t){$('alert').textContent=t;$('alert').hidden=!t;}
function record(t){
 const now=new Date().toLocaleTimeString('zh-CN',{hour12:false}),m=graph[id];
 log.unshift(now+'  '+(link?.ready?'串口':'模拟')+'  '+t+'  ·  '+pages[m.page]+'  ·  '+m.t.filter(v=>v===2).length+'/3  ·  '+m.stars+' 星  ·  第 '+rev+' 次提交');
 if(log.length>400)log.pop();
 $('recent').textContent=log[0];$('eventlog').textContent=log.join('\n');
}
function tab(name){
 active=name;for(const t of tabs)$(t).hidden=t!==name;
 for(const b of all('nav button'))b.classList.toggle('active',b.dataset.tab===name);
}
for(const b of all('nav button'))b.onclick=()=>tab(b.dataset.tab);
$('guideBtn').onclick=()=>{tab('guide');window.scrollTo(0,0);};
$('print').onclick=()=>window.print();
$('clear').onclick=()=>{log=[];$('eventlog').textContent='';$('recent').textContent='暂无记录';};
$('download').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+[...log].reverse().join('\r\n')],{type:'text/plain;charset=utf-8'}));a.download='DeskP4-log.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500);};
function buttonNames(m,n){
 return [['今日事项','个人信息','愿望',m.phase===1?'待审核':m.phase===2?'已通过':n===3?'完成':'暂不能提交'],['返回','上一项','下一项',m.phase?'只读':'改状态'],['返回','未完成','完成中','已完成'],['返回','今日事项','愿望',''],['返回','个人信息','','']][m.page];
}
function render(){
 const m=graph[id],n=m.t.filter(v=>v===2).length,p=m.phase;
 draw(m.img);
 $('page').textContent='孩子端  /  '+pages[m.page];
 const bn=buttonNames(m,n);
 all('.keys button').forEach((b,i)=>{b.title=(i+1)+' · '+(bn[i]||'未使用');b.setAttribute('aria-label',b.title);});
 $('hint').textContent= [
  p===1?'等家长审核，星星还未增加。':p===2?'今天完成了，按 2 查看个人信息。':n===3?'按 4 提交整张清单。':m.note?'按 1 打开清单，查看退回的事项。':'按 1 打开今日事项，按 2 查看个人信息。',
  p?'清单已锁定，按 1 返回首页。':'按 2 或 3 选择事项，按 4 修改状态。',
  '按 2、3、4 分别选择未完成、完成中、已完成。',
  '按 1 回首页，按 3 看自己的愿望。','愿望由家长兑换。按 1 回首页。'][m.page];
 $('phase').textContent=p===2?'已通过':p===1?'待家长审核':m.note?'已退回':'尚未提交';
 $('phase').className='tag'+(p===1||m.note?' wait':'');
 $('items').innerHTML=tasks.map((t,i)=>'<div class="row '+['','doing','done'][m.t[i]]+'"><i>'+(m.t[i]===2?'✓':'0'+(i+1))+'</i><b>'+t+'<small>'+(i?1:2)+' 颗星</small></b><span class="st">'+labels[m.t[i]]+'</span></div>').join('');
 $('stars').textContent=m.stars;
 $('rewardtitle').textContent=p===2?'本次已发放':'整单通过后';
 $('instruction').textContent=p===2?'审核完成，4 颗星已一次到账。孩子可以打开个人信息确认余额。':p===1?'孩子已提交。请检查三项成果，全部合格后再发星，也可以单独退回一项。':n===3?'孩子已经做完三项。回到首页按「完成」，家长才能审核。':m.note?'退回留言 · '+notes[m.note]+'。其他事项保留原进度。':'孩子做完三项后，回到首页按「完成」提交。提交前，星星余额保持不变。';
 $('pass').textContent=p===2?'已发放 4 颗星':'审核通过，发 4 颗星';
 $('fast').hidden=!!link||p!==0;$('backPanel').hidden=p!==1;
 if(p!==1)$('backPanel').open=false;
 $('mode').textContent=!link?'离线演示':link.ready?'已连接':'连接中';
 $('mode').className=link?.ready?'usb':'';
 $('connect').textContent=link?'断开连接':'连接开发板';
 $('lead').textContent=link?'当前预览来自开发板状态。可按实体四键、网页圆键或键盘数字 1–4。':'用下方四个圆键操作，也可按键盘数字 1–4。家长审核在本机模拟。';
 $('boardnote').textContent=link?.ready?'每次重新上电后需重新启用实体键。电脑预览即时更新，实体屏保持上次刷新的画面。':'暂时没有硬件也能体验。接板后使用串口同步，电脑预览随操作变化，实体墨水屏仅手动刷新。';
 syncControls();
}
function syncControls(){
 const busy=!!link&&(!link.ready||!!link.wait||link.error);
 const seconds=link?Math.max(0,Math.ceil((link.until-Date.now())/1000)):0;
 $('pass').disabled=busy||graph[id].phase!==1;
 for(const b of all('#backs button,.keys button,#reset'))b.disabled=busy;
 $('keys').disabled=busy||!link?.ready||link?.keys;$('keys').textContent=link?.keys?'实体四键已启用':'启用实体四键';
 $('paper').disabled=busy||!link?.ready||seconds>0||link?.locked;
 $('paper').textContent=link?.locked?'屏幕异常，已锁定':seconds?'下次全刷还需 '+seconds+' 秒':link?.wait==='PAPER V2'?'墨水屏刷新中…':'刷写当前画面到 V2 屏';
}
setInterval(()=>{if(link)syncControls();},500);
function simAct(a,quiet=false){
 const old=graph[id],before=id;id=a===9?0:old.move[a-1];
 if(!old.phase&&graph[id].phase===1)rev++;
 sim=[id,rev];
 if(quiet)return;
 const tag=a===9?'重置样例':a===5?'模拟家长审核通过':a>=6?'退回 '+tasks[a-6]:'按键 '+a;
 record(tag+(before===id?' · 状态未变':''));
 render();
}
function action(a){
 if(link&&(!link.ready||link.wait||link.error))return;
 if(a>=5&&a<=8&&graph[id].phase!==1)return;
 if(a<=4)flash(a);
 if(link)send(a<=4?String(a):a===9?'RESET DEMO':'CHECK '+rev+' '+(a-5));else simAct(a);
}
function flash(k){const b=document.querySelector('[data-k="'+k+'"]');b.classList.add('hit');setTimeout(()=>b.classList.remove('hit'),110);}
all('[data-k]').forEach(b=>b.onclick=()=>action(+b.dataset.k));
document.addEventListener('keydown',e=>{
 if(active!=='demo'||e.repeat||e.altKey||e.ctrlKey||e.metaKey||!(/^[1-4]$/).test(e.key))return;
 e.preventDefault();action(+e.key);
});
$('reset').onclick=()=>{if(!link||confirm('清空开发板上的演示进度，恢复为 2 星？'))action(9);};
$('pass').onclick=()=>action(5);
tasks.forEach((t,i)=>{const b=document.createElement('button');b.textContent='退回'+['数学','阅读','书包'][i]+' · '+notes[i+1];b.onclick=()=>action(i+6);$('backs').append(b);});
$('fast').onclick=()=>{
 if(link||graph[id].phase)return;

 if(graph[id].page===2)simAct(1,true);
 if(graph[id].page)simAct(1,true);
 simAct(1,true);
 for(let i=0;i<3;i++){
  let m=graph[id];
  if(m.t[m.pos]!==2){simAct(4,true);simAct(4,true);}
  if(i<2)simAct(3,true);
 }
 simAct(1,true);simAct(4,true);
 record('演示 · 模拟逐项完成及提交');render();
};
const friendly={BOOT:'设备启动',HELLO:'连接正常',KEYS_ON:'实体四键已启用',APPROVED:'模拟审核通过',NEW_DEMO:'已重置样例',STALE:'请求版本过期或已经处理',PRINTING:'正在刷新，请勿拔线',PAPER_OK:'已完成全刷，请目视核对',COOLDOWN:'请等到刷新间隔结束',BUSY_STUCK_HIGH:'BUSY 持续高，请断电核对 BUSY、RST 和供电',BUSY_NO_RISE:'BUSY 未拉高，请断电核对 SPI、CS、DC 及屏幕版本',BUSY_TIMEOUT:'BUSY 未释放，断电检查供电与屏幕版本',NVS_ERROR:'存储区读写失败，请检查分区与原有数据，勿直接擦除',KEYS_ERROR:'按键配置失败，请重启检查'};
async function send(line){
 const l=link;if(!l||l.wait||!l.writer)return;
 l.wait=line;syncControls();
 clearTimeout(l.timeout);
 l.timeout=setTimeout(()=>{if(link===l){alertMsg('开发板没有及时回执。请检查固件、UART 端口和接线，连接已关闭。');disconnect(l);}},line==='PAPER V2'?35000:4200);
 try{await l.writer.write(new TextEncoder().encode(line+'\n'));}catch(e){alertMsg('发送失败，请检查连接。');disconnect(l);}
}
function onLine(l,s){
 const m=/^#D6 (\d+) (\d+) ([01]) (-?\d+) ([A-Z0-9_]+)$/.exec(s.trim());
 if(!m||!graph[m[1]]||l!==link)return;
 const event=m[5];if(!l.ready&&!['HELLO','BOOT','NVS_ERROR'].includes(event))return;
 l.ready=true;id=+m[1];rev=+m[2];l.keys=m[3]==='1';l.locked=+m[4]<0;l.until=Date.now()+1000*(+m[4]);
 if(event!=='PRINTING'&&!(l.wait==='PAPER V2'&&event==='HELLO')){l.wait='';clearTimeout(l.timeout);}
 if(event==='NVS_ERROR')l.error=true;
 if(l.locked||l.error||event==='KEYS_ERROR')alertMsg(friendly[event]||'屏幕驱动异常。断电检查后再试。');
 if(/^K[1-4]$/.test(event))flash(+event[1]);
 record((friendly[event]||event)+'  ['+event+']');render();
}
async function receive(l){
 const td=new TextDecoder();let acc='';
 try{
  while(l===link){const {value,done}=await l.reader.read();if(done)break;
   acc+=td.decode(value,{stream:true});const lines=acc.split('\n');acc=lines.pop().slice(-300);
   lines.forEach(line=>onLine(l,line));
  }
 }catch(e){if(link===l)alertMsg('串口已断开，已恢复独立演示。');}
 if(link===l)disconnect(l);
}
async function disconnect(l){
 if(!l||link!==l)return;link=null;clearTimeout(l.timeout);clearTimeout(l.opening);
 [id,rev]=sim;render();record('开发板已断开，恢复本机样例');
 try{await l.reader?.cancel();}catch{}
 try{l.reader?.releaseLock();}catch{}
 try{l.writer?.releaseLock();}catch{}
 try{await l.port.close();}catch{}
}
$('connect').onclick=async()=>{
 if(link){await disconnect(link);return;}
 alertMsg('');
 if(!navigator.serial){alertMsg('此环境未开放串口。请将 HTML 保存到电脑，用桌面 Chrome 或 Edge 打开，离线体验不受影响。');return;}
 let l;
 try{
  const port=await navigator.serial.requestPort();
  await port.open({baudRate:115200});
  l=link={port,ready:false,wait:'',keys:false,locked:false,until:0,error:false};
  l.writer=port.writable.getWriter();l.reader=port.readable.getReader();render();receive(l);
  l.opening=setTimeout(()=>{if(l===link&&!l.ready)send('HELLO');},1100);
 }catch(e){if(e.name!=='NotFoundError')alertMsg('无法连接，请核对串口权限和占用情况。'+e.message);if(l)disconnect(l);}
};
$('keys').onclick=()=>send('KEYS');
$('paper').onclick=()=>{if(link?.ready&&confirm('仅用于微雪 13353 黑白 V2 模块。确认已按图断电接线、J9 空闲，且近 180 秒未全刷。继续？'))send('PAPER V2');};
// P6 edge row and chip row, viewed with the Ethernet jack on the right.
const layout=[['5V','5V','GND','TX','RX','22','GND','5','4','GND','1','36','32','25','GND','54','GND','46','27','45'],['3V3','SDA','SCL','23','GND','21','20','6','3V3','3','2','0','GND','24','33','26','48','53','47','GND']];
const connections=[[22,'K1'],[20,'K2'],[17,'K3'],[15,'K4'],[2,'VCC'],[10,'GND'],[12,'DIN / MOSI'],[14,'CLK / SCK'],[11,'CS'],[8,'DC'],[25,'RST'],[30,'BUSY']];
function pin(p){const r=(p-1)%2,c=Math.floor((p-1)/2),v=layout[r][c];return [isNaN(+v)?v:'GPIO '+v,(r?'内':'外')+'排第 '+(c+1)+' 列'];}
const pins=$('headerpins');
for(let i=0;i<=20;i++){let b=document.createElement('span');b.textContent=i||'左起';pins.append(b);}
layout.forEach((row,r)=>{
 const s=document.createElement('b');s.textContent=r?'内排':'外排';pins.append(s);
 row.forEach((v,c)=>{
   const n=2*c+1+r,match=connections.find(p=>p[0]===n);
   let b=document.createElement('button');b.textContent=v;
   b.className=!match?'spare':match[1].startsWith('K')?'key':n===2||n===10?'pwr':'epd';
   b.disabled=!match;b.id='pin'+n;
   if(match){
    b.title=match[1]+'　·　'+pin(n).join('　·　');
    b.onclick=()=>{all('#headerpins button').forEach(t=>t.classList.toggle('sel',t===b));$('pininfo').textContent=b.title;};
   }
   pins.append(b);
 });
});
connections.forEach(([n,t],i)=>{
 const tr=document.createElement('tr');tr.innerHTML='<td>'+t+'</td><td>'+pin(n)[0]+'</td><td>'+pin(n)[1]+'</td>';
 tr.style.cursor='pointer';tr.onclick=()=>$('pin'+n).click();$(i<4?'keytable':'papertable').append(tr);
});
all('.steps input').forEach((e,i)=>{
 try{e.checked=localStorage.getItem('deskP4_v01_step'+i)==='1';}catch{}
 e.onchange=()=>{try{localStorage.setItem('deskP4_v01_step'+i,e.checked?'1':'0');}catch{}};
});
render();record('已载入本地样例');
