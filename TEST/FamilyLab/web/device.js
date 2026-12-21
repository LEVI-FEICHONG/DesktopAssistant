"use strict";
let page="home", model=null, focus=null, focusKey="", celebrateUntil=0;
const screen=$("screen");
function mascot(mood="idle",avatar="star"){
 const mark=avatar==="leaf"?"leaf-body":avatar==="moon"?"moon-body":"star-body";
 return '<div class="mascot '+mood+'" aria-hidden="true"><div class="mascot-orbit orbit-one"></div><div class="mascot-orbit orbit-two"></div><div class="mascot-shadow"></div><div class="mascot-float"><div class="mascot-body '+mark+'"></div><div class="mascot-face"><span class="eye"></span><span class="eye"></span><span class="cheek left"></span><span class="cheek right"></span><span class="mouth"></span></div><i class="mascot-twinkle twinkle-a">✦</i><i class="mascot-twinkle twinkle-b">✧</i></div></div>'
}
function restoreFocus(m){
 const key="desk-focus-"+m.child.id+"-"+m.day;
 if(key!==focusKey){
  focusKey=key;focus={task:"",duration:25*60,remaining:25*60,end:0};
  try{const f=JSON.parse(localStorage.getItem(key)||"null");if(f&&[300,900,1500].includes(f.duration)&&Number.isFinite(f.remaining)&&f.remaining>=0&&f.remaining<=f.duration&&Number.isFinite(f.end)&&f.end>=0&&typeof f.task==="string")focus=f}catch{}
 }
}
function saveFocus(){try{localStorage.setItem(focusKey,JSON.stringify(focus))}catch{}}
function taskCard(t,i,locked){
 return '<button class="task-row" data-task="'+esc(t.id)+'" '+(locked?'aria-label="'+esc(t.title)+'，'+esc(statusText[t.status])+'"':'')+'><span class="task-check '+esc(t.status)+'">'+(t.status==="done"?"✓":t.status==="doing"?"◷":String(i+1).padStart(2,"0"))+'</span><span class="task-copy"><b>'+esc(t.title)+'</b><small>'+esc(t.detail||"点击查看事项")+'</small></span><span class="task-star"><span>★</span> '+t.stars+'</span>'+badge(t.status)+'<span class="chevron">›</span></button>'
}
function locked(){return model&&["pending","approved"].includes(model.daily.phase)}
function currentMood(m){return m.daily.phase==="approved"?"happy":m.daily.phase==="pending"?"waiting":m.daily.phase==="returned"?"concern":m.tasks.some(t=>t.status==="doing")?"working":"idle"}
function submitLabel(m,p){return m.daily.phase==="approved"?"已审核 · 星星到账":m.daily.phase==="pending"?"已提交 · 等待家长审核":p.total===0?"等待今日安排":"提交今日清单"}
function submitButton(m){const p=progress(m);return '<button class="primary submit stretch" data-action="submit" '+(locked()||!p.total||p.done!==p.total?'disabled':'')+'>'+esc(submitLabel(m,p))+(locked()?"":" <span>↗</span>")+'</button>'}
function home(m){
 const p=progress(m),mood=currentMood(m),active=m.tasks.find(t=>t.status==="doing")||m.tasks.find(t=>t.status==="todo");
 const phrase=m.daily.phase==="approved"?"今天的努力被看见啦！":m.daily.phase==="pending"?"已经交给家长啦。":m.daily.phase==="returned"?"补好指定的事项就行。":active?"我们先完成一件小事。":p.total?"都做完啦，准备交给家长。":"等待家长安排今天的任务。";
 return '<div class="home-grid"><article class="buddy-card"><div class="buddy-top"><span class="mood-label"><i></i>'+ (mood==="happy"?"庆祝时刻":mood==="waiting"?"等待审核":mood==="working"?"陪你专注":mood==="concern"?"一起补做":"学习伙伴")+'</span><button class="buddy-touch" data-action="pet" aria-label="拍拍伙伴">拍拍我</button></div>'+mascot(mood,m.child.avatar)+'<div class="buddy-copy"><h1>'+esc(m.child.name)+'，'+(new Date().getHours()<12?"上午好":new Date().getHours()<18?"下午好":"晚上好")+'</h1><p id="buddyLine">'+esc(phrase)+'</p></div><button class="focus-shortcut" data-action="focus">◷ 开始专注 <span>›</span></button></article><article class="task-panel"><div class="panel-title"><div><h2>今天的事项</h2><span class="subtext">'+p.done+' / '+p.total+' 已完成</span></div>'+badge(m.daily.phase)+'</div><div class="progress-track"><span style="width:'+p.pct+'%"></span></div><div class="home-tasks">'+(m.tasks.length?m.tasks.slice(0,3).map((t,i)=>taskCard(t,i,locked())).join(""):blank("今天还没有事项","等家长布置任务。"))+'</div>'+(m.tasks.length>3?'<button class="more-task" data-page="tasks">查看全部 '+m.tasks.length+' 项 ›</button>':'')+'<div class="home-bottom">'+(m.daily.note?'<div class="return-note">'+esc(m.daily.note)+'</div>':'')+submitButton(m)+'</div></article></div>'
}
function tasks(m){const p=progress(m);return '<article class="full-panel"><div class="panel-title"><div><h1>今日事项</h1><span class="subtext">'+p.done+' / '+p.total+' 已完成 · 预计 '+p.reward+' 星</span></div>'+badge(m.daily.phase)+'</div><div class="progress-track"><span style="width:'+p.pct+'%"></span></div>'+(m.daily.note?'<p class="return-note">家长留言 · '+esc(m.daily.note)+'</p>':'')+'<div class="list-scroll">'+(m.tasks.length?m.tasks.map((t,i)=>taskCard(t,i,locked())).join(""):blank("还没有事项","等待家长发布。"))+'</div>'+submitButton(m)+'</article>'}
function timerRemaining(){return focus?.end?Math.max(0,Math.ceil((focus.end-Date.now())/1000)):Math.max(0,focus?.remaining||0)}
function formatTimer(n){return String(Math.floor(n/60)).padStart(2,"0")+":"+String(n%60).padStart(2,"0")}
function focusView(m){
 const available=m.tasks.filter(t=>t.status!=="done");
 if(!available.some(t=>t.id===focus.task))focus.task=available[0]?.id||"";
 return '<div class="focus-grid"><article class="timer-panel"><div class="panel-title"><h2>专注时光</h2><span class="subtext">一点一点，认真做</span></div><div class="timer-outer"><div id="ring" class="timer-ring" style="--angle:0deg"><div><span id="timerStatus">准备专注</span><b id="timer" aria-label="剩余时间">'+formatTimer(timerRemaining())+'</b><small>保持自己的节奏</small></div></div></div><div class="timer-actions"><button class="secondary" data-action="reset-timer">重置</button><button class="primary" id="timerToggle" data-action="toggle-timer">'+(focus.end?"暂停":"开始")+'</button></div></article><article class="focus-side"><div class="panel-title"><h2>这次做什么？</h2></div><label class="focus-label">选择事项<select id="focusTask" '+(focus.end?"disabled":"")+'>'+(available.length?available.map(t=>'<option value="'+esc(t.id)+'" '+(t.id===focus.task?"selected":"")+'>'+esc(t.title)+'</option>').join(""):'<option value="">暂无未完成事项</option>')+'</select></label><div class="presets">'+[5,15,25].map(n=>'<button class="'+(focus.duration===n*60?"active":"")+'" data-minutes="'+n+'" '+(focus.end?"disabled":"")+'>'+n+' 分钟</button>').join("")+'</div>'+mascot(focus.end?"working":"idle",m.child.avatar)+'<p class="focus-tip">计时结束后，由你自己确认事项是否完成。</p><button class="secondary stretch" data-action="finish-focus" '+(!focus.task||locked()?"disabled":"")+'>查看事项 / 确认完成</button></article></div>'
}
function me(m){return '<div class="profile-grid"><article class="profile-card">'+mascot("happy",m.child.avatar)+'<h1>'+esc(m.child.name)+'</h1><div class="wallet"><span>★</span><b>'+m.child.balance+'</b><small>可用星星</small></div><button class="text-button" data-action="ledger">查看星星记录 ›</button></article><article class="wish-panel"><h2>我的愿望</h2><div class="wish-scroll">'+(m.wishes.length?m.wishes.map(w=>'<div class="wish-row"><span class="wish-icon">'+({short:"♡",middle:"▤",long:"☀"}[w.tier])+'</span><div><small>'+tierText[w.tier]+'</small><b>'+esc(w.title)+'</b><div class="progress-track mini"><span style="width:'+Math.min(100,m.child.balance/w.cost*100)+'%"></span></div></div><span class="wish-cost">'+(w.redeemed?"已兑换":"★ "+w.cost)+'</span></div>').join(""):blank("还没有愿望","和家长一起设置吧。"))+'</div><small class="subtext">想兑换愿望时，请告诉家长。</small></article></div>'}
function render(scroll=true){
 if(!model?.child)return;
 const old=screen.querySelector(".list-scroll,.home-tasks,.wish-scroll");const top=scroll?old?.scrollTop||0:0;
 $("name").textContent=model.child.name+"的学习伙伴";$("stars").textContent=model.child.balance;
 updateTabs(page);
 screen.innerHTML=({home,tasks,focus:focusView,me}[page])(model);
 const next=screen.querySelector(".list-scroll,.home-tasks,.wish-scroll");if(next)next.scrollTop=top;
 if(page==="focus")tickTimer()
}
function celebrate(reward){
 if(Date.now()<celebrateUntil)return;celebrateUntil=Date.now()+3200;
 const host=$("confetti");host.innerHTML='<div class="celebrate-banner"><b>✦ 获得 '+reward+' 颗星星！</b><small>家长审核通过</small></div>'+Array.from({length:15},(_,i)=>'<span class="fall-star" style="--x:'+((i*37)%100)+'%;--delay:'+((i%5)*.09)+'s;--rot:'+((i*47)%360)+'deg">★</span>').join("");
 host.classList.add("show");setTimeout(()=>{host.classList.remove("show");host.innerHTML=""},3100)
}
function received(m,previous){
 model=m;restoreFocus(m);
 const seenKey="desk-celebrated-"+m.child.id+"-"+m.day;
 if(previous?.child?.id===m.child.id&&previous.daily.phase!=="approved"&&m.daily.phase==="approved"&&sessionStorage.getItem(seenKey)!==String(m.daily.version)){
  sessionStorage.setItem(seenKey,String(m.daily.version));celebrate(progress(m).reward)
 }
 render()
}
const client=new Client("device",received,()=>"",()=>{model=null;page="home"});
function goto(p){if(!model||!["home","tasks","focus","me"].includes(p))return;page=p;render(false)}
function context(m=model){return {child:m.child.id,day:m.day,revision:m.daily.revision,version:m.daily.version}}
function taskDialog(ident){
 const m=model,t=m.tasks.find(x=>x.id===ident);if(!t)return;
 if(locked()){modal(t.title,'<p class="task-detail">'+esc(t.detail)+'</p>'+badge(t.status)+'<p class="subtext">'+esc(phaseText[m.daily.phase])+'，当前版本已锁定。</p>',null,null);return}
 let selected=t.status;modal(t.title,'<p class="task-detail">'+esc(t.detail||"选择当前完成状态。")+'</p><div class="state-options">'+["todo","doing","done"].map(s=>'<label class="state-choice '+s+'"><input type="radio" name="status" value="'+s+'" '+(s===selected?"checked":"")+'><span>'+({todo:"○",doing:"◷",done:"✓"}[s])+'</span><b>'+statusText[s]+'</b></label>').join("")+'</div><p class="subtext">完成后可提交清单，家长审核通过才会发星。</p>',"保存状态",async fd=>{
  await client.change({op:"task_status",...context(m),id:t.id,status:fd.get("status")});toast("事项已更新")
 })
}
function submit(){const m=model,p=progress(m);if(locked()||!p.total||p.done!==p.total)return;
 modal("提交今日清单？",'<div class="confirm-big"><span>✓</span><b>'+p.total+' 项全部完成</b></div><p>家长审核通过后，今日预计获得 <b>'+p.reward+'</b> 颗星星。</p><p class="subtext">当前余额保持 '+m.child.balance+' 星。</p>',"提交给家长",async()=>{await client.change({op:"submit",...context(m)});toast("已提交，等待家长审核")})
}
function ledger(){modal("星星记录",'<div class="ledger-list">'+(model.ledger.length?model.ledger.map(l=>'<div class="ledger-row"><div><b>'+esc(l.reason)+'</b><small>'+readableTime(l.created)+'</small></div><b class="'+(l.amount>=0?"positive":"negative")+'">'+(l.amount>0?"+":"")+l.amount+'</b></div>').join(""):blank("暂无星星记录","完成学习任务后，由家长审核奖励。"))+'</div>',null,null)}
function tickTimer(){
 if(!focus)return;
 const left=timerRemaining();if(focus.end&&left===0){focus.remaining=0;focus.end=0;saveFocus();toast("专注时间到！记得确认事项。");if(page==="focus")render()}
 if($("timer")){$("timer").textContent=formatTimer(left);$("timerStatus").textContent=focus.end?"正在专注":left===0?"专注结束":left<focus.duration?"已暂停":"准备专注";$("ring").style.setProperty("--angle",(360*(1-left/focus.duration))+"deg")}
}
function timerAction(action){
 if(action==="toggle-timer"){
  if(focus.end){focus.remaining=timerRemaining();focus.end=0}else{if(!focus.remaining)focus.remaining=focus.duration;focus.end=Date.now()+focus.remaining*1000}
 }else focus={...focus,remaining:focus.duration,end:0};
 saveFocus();render()
}
document.addEventListener("click",e=>{
 const a=e.target.closest("button");if(!a||a.disabled||!model)return;
 if(a.dataset.page)return goto(a.dataset.page);
 if(a.dataset.task)return taskDialog(a.dataset.task);
 if(a.dataset.minutes){focus.duration=Number(a.dataset.minutes)*60;focus.remaining=focus.duration;focus.end=0;saveFocus();render();return}
 if(a.id==="balance")return goto("me");
 switch(a.dataset.action){
  case "focus":goto("focus");break;
  case "pet":{const m=screen.querySelector(".mascot");m?.classList.remove("patted");void m?.offsetWidth;m?.classList.add("patted");if($("buddyLine"))$("buddyLine").textContent="我在这里，陪你一起努力。";break}
  case "submit":submit();break;
  case "ledger":ledger();break;
  case "toggle-timer":case "reset-timer":timerAction(a.dataset.action);break;
  case "finish-focus":if(focus.task)taskDialog(focus.task);break;
 }
});
document.addEventListener("change",e=>{if(e.target.id==="focusTask"){focus.task=e.target.value;saveFocus()}});
function clock(){const d=new Date();$("clock").textContent=d.toLocaleTimeString("zh-CN",{hour:"2-digit",minute:"2-digit",hour12:false});$("date").textContent=d.toLocaleDateString("zh-CN",{month:"long",day:"numeric",weekday:"short"})}
clock();setInterval(clock,1000);setInterval(tickTimer,250);client.init();
