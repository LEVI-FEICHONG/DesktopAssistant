"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const statusText = {todo:"未完成",doing:"完成中",done:"已完成"};
const phaseText = {open:"进行中",pending:"待审核",returned:"待补做",approved:"审核通过"};
const tierText = {short:"短期",middle:"中期",long:"长期"};
const avatarText = {star:"小星星",leaf:"小树叶",moon:"小月亮"};
const avatarGlyph = {star:"✦",leaf:"♧",moon:"☾"};
const ledgerText = {opening:"期初",manual:"家长调整",reward:"任务奖励",redeem:"愿望兑换"};
const todayLocal = () => new Date().toLocaleDateString("sv-SE");
function newKey(){return globalThis.crypto?.randomUUID?.() || Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("")}
function readableTime(s){return String(s).slice(5,16).replace("T"," ")}
function badge(s){return '<span class="status '+esc(s)+'">'+esc(statusText[s]||phaseText[s]||s)+'</span>'}
function progress(m){const d=m.tasks.filter(t=>t.status==="done").length,n=m.tasks.length;return {done:d,total:n,pct:n?100*d/n:0,reward:m.tasks.reduce((a,t)=>a+t.stars,0)}}
function toast(message){$("toast").textContent=message;$("toast").hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$("toast").hidden=true,2800)}
function setOnline(yes){const el=$("net");el.classList.toggle("offline",!yes);el.innerHTML='<i></i>'+ (yes?"已连接":"连接中断")}
function updateTabs(page){document.querySelectorAll("#tabs button").forEach(x=>{x.classList.toggle("active",x.dataset.page===page);x.setAttribute("aria-current",x.dataset.page===page?"page":"false")})}
class Client{
 constructor(role,update,query,logout){this.role=role;this.key="desk-family-"+role;this.token=sessionStorage.getItem(this.key)||"";this.update=update;this.query=query;this.logout=logout;this.online=false;this.mutating=false;this.generation=0;this.polling=false;this.model=null}
 async request(path,{method="GET",body,token=this.token}={}){
  let res;try{res=await fetch(path,{method,headers:{...(body?{"Content-Type":"application/json"}:{}),...(token?{Authorization:"Bearer "+token}:{})},body:body?JSON.stringify(body):undefined,cache:"no-store",signal:AbortSignal.timeout(7000)})}
  catch(e){this.online=false;setOnline(false);throw Error("无法连接服务。操作状态未知，请恢复网络后核对。")}
  const r=await res.json();if(!res.ok){const e=Error(r.error||"请求失败");e.status=res.status;throw e}return r
 }
 showLogin(){
  this.token="";sessionStorage.removeItem(this.key);this.model=null;this.online=false;this.polling=false;this.generation++;setOnline(false);if($("modal").open)$("modal").close();
  $("screen").innerHTML="";if(this.logout)this.logout();if(!$("login").open)$("login").showModal()
 }
 async login(code){await this.request("/api/login",{method:"POST",body:{role:this.role,code},token:""});this.token=code;sessionStorage.setItem(this.key,code);this.generation++;$("login").close();await this.refresh(true)}
 async refresh(force=false){
  if(!this.token||(!force&&(this.polling||this.mutating)))return;
  const seq=++this.generation;this.polling=true;
  try{const r=await this.request("/api/state"+this.query());if(seq!==this.generation)return;
   const changed=JSON.stringify({...r,serverTime:null})!==JSON.stringify(this.model?{...this.model,serverTime:null}:null);
   const before=this.model;const reconnected=!this.online;this.model=r;this.online=true;setOnline(true);if(changed||force||reconnected)this.update(r,before)
  }catch(e){if(seq!==this.generation)return;if(e.status===401){this.showLogin();return}this.online=false;setOnline(false);if(force)toast(e.message)}
  finally{if(seq===this.generation)this.polling=false}
 }
 async change(action,key){
  if(this.mutating)throw Error("正在保存，请稍候");
  if(!this.online)throw Error("当前连接中断，请恢复网络后重试");
  this.mutating=true;
  const pendingKey=this.key+"-uncertain-"+this.token;
  let pending={};try{pending=JSON.parse(sessionStorage.getItem(pendingKey)||"{}")}catch(e){}
  const fingerprint=JSON.stringify(action);
  const requestKey=key||pending[fingerprint]||newKey();
  pending[fingerprint]=requestKey;sessionStorage.setItem(pendingKey,JSON.stringify(pending));
  const forget=()=>{delete pending[fingerprint];sessionStorage.setItem(pendingKey,JSON.stringify(pending))};
  try{const r=await this.request("/api/action",{method:"POST",body:{...action,key:requestKey}});forget();await this.refresh(true);return r}
  catch(e){if(e.status>=400&&e.status<500)forget();if(e.status===401){this.showLogin()}else if(e.status===409)await this.refresh(true);throw e}
  finally{this.mutating=false}
 }
 init(){
  $("loginForm").addEventListener("submit",async e=>{e.preventDefault();const button=e.target.querySelector("button[type=submit]");button.disabled=true;$("loginError").textContent="";
   try{await this.login($("code").value.trim());$("code").value=""}catch(err){$("loginError").textContent=err.message}finally{button.disabled=false}});
  $("login").addEventListener("cancel",e=>e.preventDefault());
  if(this.token){$("screen").innerHTML=blank("连接服务中","请确认联调服务正在运行");this.refresh(true)}else this.showLogin();
  setInterval(()=>this.refresh(),1200)
 }
}
let saving=false;
function modal(title,html,button,commit){
 $("modalTitle").textContent=title;$("modalBody").innerHTML=html;$("modalError").textContent="";
 $("modalActions").innerHTML='<button type="button" class="secondary" data-close>取消</button>'+(commit?'<button type="submit" class="primary">'+esc(button||"确定")+'</button>':'');
 $("modal").showModal();
 $("modalForm").onsubmit=async e=>{
  e.preventDefault();if(!commit||saving)return;saving=true;
  const b=$("modalActions").querySelector("button[type=submit]");b.disabled=true;$("modalError").textContent="";
  try{await commit(new FormData(e.target));$("modal").close()}
  catch(err){$("modalError").textContent=err.message}
  finally{saving=false;b.disabled=false}
 }
}
document.addEventListener("click",e=>{if(e.target.closest("[data-close]")&&!saving)$("modal").close()});
$("modal").addEventListener("cancel",e=>{if(saving)e.preventDefault()});
function blank(label,detail){return '<div class="empty"><div class="empty-art">✦</div><b>'+esc(label)+'</b><p>'+esc(detail)+'</p></div>'}
