"use strict";
let page="today",model=null,child="",day="";
const screen=$("screen");
function query(){const q=new URLSearchParams();if(child)q.set("child",child);if(day)q.set("day",day);return "?"+q}
function current(){return {child:model.child.id,day:model.day,revision:model.daily.revision,version:model.daily.version}}
function cardTask(t,editable,submitting){
 const request=editable?'<button class="mini-button" data-edit="'+esc(t.id)+'">编辑</button>':'';
 return '<div class="parent-task"><span class="task-check '+t.status+'">'+(t.status==="done"?"✓":t.status==="doing"?"◷":"○")+'</span><div class="parent-task-copy"><b>'+esc(t.title)+'</b><small>'+esc(t.detail||"无补充说明")+'</small><span class="task-star">★ '+t.stars+' 星</span></div><div class="parent-task-right">'+badge(t.status)+request+'</div></div>'
}
function home(m){
 const p=progress(m),d=m.daily,editable=["open","returned"].includes(d.phase);
 const canReview=d.phase==="pending";
 return '<div class="section-title"><div><span class="eyebrow">学习计划</span><h1>'+esc(m.child.name)+(m.day===m.today?'的今天':'的学习计划')+'</h1></div><input id="day" type="date" aria-label="事项日期" value="'+m.day+'"></div><div class="parent-summary"><div class="summary-top"><div><span>完成进度</span><b>'+p.done+'<small> / '+p.total+' 项</small></b></div>'+badge(d.phase)+'</div><div class="progress-track"><span style="width:'+p.pct+'%"></span></div><div class="summary-foot"><span>本单奖励 <b>★ '+p.reward+'</b></span><span>可用余额 <b>★ '+m.child.balance+'</b></span></div></div>'+(canReview?'<section class="review-card"><div><h2>孩子已提交清单</h2><p>第 '+d.version+' 次提交，请核对完成情况。</p></div><div class="review-actions"><button class="secondary" data-action="return">退回补做</button><button class="primary" data-action="approve">审核通过 · +'+p.reward+' 星</button></div></section>':d.phase==="approved"?'<section class="notice good">✓ 本日奖励已入账，不会重复发星。</section>':d.note?'<section class="notice">补做留言 · '+esc(d.note)+'</section>':'')+'<div class="list-title"><h2>每日事项</h2>'+(editable?'<button class="text-button" data-action="task-add">＋ 添加事项</button>':'<small class="subtext">清单已锁定</small>')+'</div><section class="parent-list">'+(m.tasks.length?m.tasks.map(t=>cardTask(t,editable,canReview)).join(""):blank("还没有安排","添加今天或未来日期的学习事项。"))+'</section>'+(m.submissions.length?'<details class="history"><summary>提交与审核历史（'+m.submissions.length+'）</summary>'+m.submissions.map(s=>'<div><b>第 '+s.version+' 次 · '+esc(phaseText[s.decision]||s.decision)+'</b><small>'+readableTime(s.created)+'</small>'+(s.reason?'<p>'+esc(s.reason)+'</p>':'')+'</div>').join("")+'</details>':'')
}
function stars(m){return '<div class="section-title"><div><span class="eyebrow">星星账户</span><h1>'+esc(m.child.name)+'的星星</h1></div></div><div class="wallet-card"><small>可用余额</small><div><span>★</span><b>'+m.child.balance+'</b></div><div class="wallet-actions"><button data-action="plus">＋ 奖励星星</button><button data-action="minus">− 扣除星星</button></div></div><div class="list-title"><h2>收支记录</h2><span class="subtext">按时间倒序</span></div><section class="parent-list">'+(m.ledger.length?m.ledger.map(l=>'<div class="ledger-row"><span class="ledger-icon '+(l.amount>=0?"pos":"neg")+'">'+(l.amount>=0?"★":"↗")+'</span><div><b>'+esc(l.reason)+'</b><small>'+ledgerText[l.type]+' · '+readableTime(l.created)+'</small></div><strong class="'+(l.amount>=0?"positive":"negative")+'">'+(l.amount>0?"+":"")+l.amount+'</strong></div>').join(""):blank("暂无记录","奖励和兑换会保存在这里。"))+'</section>'}
function wishes(m){
 return '<div class="section-title"><div><span class="eyebrow">目标与奖励</span><h1>愿望清单</h1></div><button class="primary" data-action="wish-add">＋ 新增</button></div><section class="notice good">★ 可用 '+m.child.balance+' 星 · 兑换需要家长确认</section>'+["short","middle","long"].map(tier=>'<div class="list-title"><h2>'+tierText[tier]+'愿望</h2></div><section class="parent-list">'+(m.wishes.filter(w=>w.tier===tier).map(w=>'<div class="parent-wish"><div class="wish-icon">'+({short:"♡",middle:"▤",long:"☀"}[tier])+'</div><div class="wish-info"><b>'+esc(w.title)+'</b><small>★ '+w.cost+' 星'+(w.redeemed?" · 已兑换":"")+'</small><div class="progress-track mini"><span style="width:'+Math.min(100,m.child.balance/w.cost*100)+'%"></span></div></div><div class="wish-buttons">'+(w.redeemed?'<span class="status approved">已兑换</span>':'<button class="mini-button" data-wish-edit="'+w.id+'">编辑</button><button class="mini-button redeem" data-redeem="'+w.id+'" '+(m.child.balance<w.cost?"disabled":"")+'>兑换</button>')+'</div></div>').join("")||'<div class="soft-empty">暂无'+tierText[tier]+'愿望</div>')+'</section>').join("")
}
function children(m){return '<div class="section-title"><div><span class="eyebrow">家庭成员</span><h1>孩子管理</h1></div><button class="primary" data-action="child-add">＋ 添加</button></div><section class="parent-list">'+(m.children.length?m.children.map(c=>'<div class="kid-item"><div class="kid-avatar '+esc(c.avatar)+'">'+avatarGlyph[c.avatar]+'</div><div><b>'+esc(c.name)+'</b><small>★ '+c.balance+' 星</small></div><div class="kid-actions"><button class="mini-button" data-child-edit="'+c.id+'">编辑</button><button class="mini-button" data-pair="'+c.id+'">配对码</button></div></div>').join(""):blank("添加第一个孩子","建立档案后就能布置每日学习事项。"))+'</section><p class="subtext">每个孩子的事项、星星和愿望独立保存。设备访问码只允许对应孩子修改自己的进度。</p>'}
function render(){
 if(!model)return;updateTabs(page);
 $("children").innerHTML=model.children.map(c=>'<option value="'+c.id+'" '+(c.id===model.child?.id?"selected":"")+'>'+avatarGlyph[c.avatar]+" "+esc(c.name)+'</option>').join("")||'<option>暂无孩子</option>';
 if(!model.child&&page!=="children"){page="children";updateTabs(page)}
 screen.innerHTML=({today:home,stars,wishes,children}[page])(model)
}
function received(m){model=m;child=m.child?.id||"";day=m.day;render()}
const client=new Client("parent",received,query,()=>{model=null;child="";day="";$("children").replaceChildren()});
function go(p){if(!model||!["today","stars","wishes","children"].includes(p))return;page=p;render();window.scrollTo({top:0,behavior:"instant"})}
function taskForm(t){
 const ctx=current();const edit=!!t;t=t||{title:"",detail:"",stars:1};
 modal(edit?"编辑事项":"添加事项",'<label>事项名称<input name="title" required maxlength="30" value="'+esc(t.title)+'" placeholder="如：数学练习"></label><label>完成要求<input name="detail" maxlength="100" value="'+esc(t.detail)+'" placeholder="如：练习册第 32 页"></label><label>审核后奖励星星<input name="stars" required type="number" min="0" max="99" value="'+t.stars+'"></label>'+(edit?'<p class="subtext">修改要求后，事项会恢复为未完成。</p><button type="button" class="danger-text" data-delete-task="'+t.id+'">删除此事项</button>':''),"保存",async f=>{await client.change({op:edit?"task_edit":"task_add",...ctx,id:t.id,title:f.get("title"),detail:f.get("detail"),stars:Number(f.get("stars"))});toast("事项已保存")})
}
function review(approve){
 const ctx=current(),m=model,p=progress(m);
 modal(approve?"审核通过":"退回指定事项",approve?'<div class="confirm-big"><span>★</span><b>奖励 '+p.reward+' 颗星星</b></div><p>'+esc(m.child.name)+' 的 '+m.day+' 清单，第 '+ctx.version+' 次提交。</p><p class="subtext">通过后立即到账，同一清单不会重复发星。</p>':'<p>请选择需要补做的事项，其余进度保留。</p><div class="check-list">'+m.tasks.map(t=>'<label class="check-row"><input type="checkbox" name="ids" value="'+t.id+'"><span>'+esc(t.title)+'</span></label>').join("")+'</div><label>补做原因<textarea name="reason" required maxlength="160" rows="2" placeholder="具体说明需要补做的内容"></textarea></label>',approve?"确认审核通过":"确认退回",async f=>{await client.change({op:approve?"approve":"return",...ctx,...(approve?{}:{ids:f.getAll("ids"),reason:f.get("reason")})});toast(approve?"审核通过，星星已入账":"已退回指定事项")})
}
function adjust(plus){
 const c=model.child;
 modal(plus?"奖励星星":"扣除星星",'<p class="subtext">'+esc(c.name)+' · 当前余额 '+c.balance+' 星</p><label>数量<input name="amount" type="number" min="1" max="999" required value="1"></label><label>原因<textarea name="reason" required rows="3" maxlength="120" placeholder="'+(plus?"如：主动整理书桌":"请填写具体原因")+'"></textarea></label>',plus?"确认奖励":"确认扣除",async f=>{await client.change({op:"adjust",child:c.id,amount:Number(f.get("amount"))*(plus?1:-1),reason:f.get("reason")});toast("星星记录已保存")})
}
function wishForm(w){
 const c=model.child,edit=!!w;w=w||{title:"",tier:"short",cost:5};
 modal(edit?"编辑愿望":"新增愿望",'<label>愿望名称<input name="title" required maxlength="32" value="'+esc(w.title)+'" placeholder="如：一起去公园"></label><label>目标周期<select name="tier">'+Object.keys(tierText).map(t=>'<option value="'+t+'" '+(t===w.tier?"selected":"")+'>'+tierText[t]+'</option>').join("")+'</select></label><label>所需星星<input type="number" name="cost" required min="1" max="99999" value="'+w.cost+'"></label>'+(edit?'<button type="button" class="danger-text" data-delete-wish="'+w.id+'">删除愿望</button>':''),"保存愿望",async f=>{await client.change({op:edit?"wish_edit":"wish_add",child:c.id,id:w.id,title:f.get("title"),tier:f.get("tier"),cost:Number(f.get("cost"))});toast("愿望已保存")})
}
function redeem(id){const w=model.wishes.find(t=>t.id===id),c=model.child;if(!w||w.redeemed)return;
 modal("确认兑换",'<div class="confirm-big"><span>♡</span><b>'+esc(w.title)+'</b></div><p>扣除 '+w.cost+' 星，兑换后剩余 '+Math.max(0,c.balance-w.cost)+' 星。</p>',"确认兑换",async()=>{await client.change({op:"redeem",child:c.id,id:w.id});toast("兑换完成")})
}
function kidForm(c){
 const edit=!!c;c=c||{name:"",avatar:"star"};
 modal(edit?"编辑孩子":"添加孩子",'<label>孩子昵称<input name="name" maxlength="16" required value="'+esc(c.name)+'" placeholder="请输入昵称"></label><label>临时形象</label><div class="avatar-options">'+Object.keys(avatarText).map(a=>'<label><input type="radio" name="avatar" value="'+a+'" '+(c.avatar===a?"checked":"")+'><span>'+avatarGlyph[a]+'</span><small>'+avatarText[a]+'</small></label>').join("")+'</div>',"保存档案",async f=>{const r=await client.change({op:edit?"child_edit":"child_add",child:c.id,name:f.get("name"),avatar:f.get("avatar")});if(r.child){child=r.child;day=todayLocal();await client.refresh(true)}toast("档案已保存")})
}
async function pair(id){
 const c=model.children.find(t=>t.id===id);
 try{let r=await client.request("/api/pair?child="+encodeURIComponent(id));modal(c.name+"的设备访问码",'<p class="subtext">仅在孩子的设备端输入。更新后旧码失效。</p><input readonly id="pairCode" aria-label="设备访问码" value="'+esc(r.code)+'"><button type="button" class="text-button" data-copy-code>复制访问码</button>',"更新配对码",async()=>{const r=await client.change({op:"pair_rotate",child:id});toast("旧访问码已失效");setTimeout(()=>pair(id),80)})}catch(e){toast(e.message)}
}
function del(action,id){const isTask=action==="task_delete",ctx=current();$("modal").close();modal(isTask?"删除事项？":"删除愿望？","<p>该未锁定记录将从清单中移除。</p>","确认删除",async()=>{await client.change({op:action,...ctx,id});toast("已删除")})}
document.addEventListener("click",e=>{
 const b=e.target.closest("button");if(!b||b.disabled)return;
 if(b.id==="logout"){client.showLogin();return}
 if(!model)return;
 if(b.dataset.page)return go(b.dataset.page);if(b.id==="manage")return go("children");
 if(b.dataset.edit)return taskForm(model.tasks.find(t=>t.id===b.dataset.edit));
 if(b.dataset.wishEdit)return wishForm(model.wishes.find(w=>w.id===b.dataset.wishEdit));
 if(b.dataset.redeem)return redeem(b.dataset.redeem);
 if(b.dataset.childEdit)return kidForm(model.children.find(c=>c.id===b.dataset.childEdit));
 if(b.dataset.pair)return pair(b.dataset.pair);
 if(b.hasAttribute("data-copy-code")){$("pairCode").select();if(navigator.clipboard)navigator.clipboard.writeText($("pairCode").value).then(()=>toast("已复制")).catch(()=>toast("请选择文本手动复制"));return}
 if(b.dataset.deleteTask)return del("task_delete",b.dataset.deleteTask);
 if(b.dataset.deleteWish)return del("wish_delete",b.dataset.deleteWish);
 switch(b.dataset.action){case"task-add":taskForm();break;case"approve":review(true);break;case"return":review(false);break;case"plus":adjust(true);break;case"minus":adjust(false);break;case"wish-add":wishForm();break;case"child-add":kidForm();break}
});
document.addEventListener("change",e=>{
 if(e.target.id==="children"){child=e.target.value;client.refresh(true)}
 if(e.target.id==="day"&&e.target.value){day=e.target.value;client.refresh(true)}
});
client.init();
