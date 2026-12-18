/* Google Drive sync for the chat page.
   Characters and chats are kept in one file in the Drive "app data" folder: a hidden folder only this site can see.
   Every device signed in to the same Google account merges its own copy with that file, so they all end up the same.
   Merge rule, per character and per chat: whichever side changed since the last sync wins; if both changed,
   chats are joined message by message and a character keeps this device's version. */
window.DriveSync = (()=>{
const SCOPE = "https://www.googleapis.com/auth/drive.appdata";
const FILE = "chat_sync.json";
const API = "https://www.googleapis.com/drive/v3/files", UP = "https://www.googleapis.com/upload/drive/v3/files";
const K = {on:"cl.drive.on", tok:"cl.drive.tok", fid:"cl.drive.fid", base:"cl.drive.base", at:"cl.drive.at"};
const TURNS = "cl.turns.", CHARS = "cl.chars", KEEP = 200;

let opt = null, client = null, token = null, running = false, again = false, timer = null, waitingClick = false;
const ls = {
  get(k,d){ try{ const v=localStorage.getItem(k); return v==null?d:JSON.parse(v); }catch(e){ return d; } },
  set(k,v){ try{ localStorage.setItem(k,JSON.stringify(v)); return true; }catch(e){ return false; } },
  del(k){ try{ localStorage.removeItem(k); }catch(e){} }
};
const hash = v => { const s=JSON.stringify(v==null?null:v); let h=2166136261; for(let i=0;i<s.length;i++){ h^=s.charCodeAt(i); h=Math.imul(h,16777619); } return s.length+":"+(h>>>0).toString(36); };
const linked = () => !!ls.get(K.on,false);
const say = t => opt && opt.status(t);

function paint(){
  if(!opt) return;
  if(!opt.clientId) return say("구글 드라이브 연동은 아직 준비 중이야.");
  if(!linked()) return say("구글 드라이브에 연결하면 다른 기기에서도 같은 대화를 볼 수 있어.");
  if(waitingClick) return say("드라이브 연결이 잠깐 끊겼어. 화면 아무 데나 한 번 누르면 다시 이어져.");
  const at = ls.get(K.at,0);
  say("구글 드라이브와 연동 중이야."+(at ? " 마지막 동기화 "+new Date(at).toLocaleTimeString("ko-KR",{hour:"numeric",minute:"2-digit"}) : ""));
}

/* ---------- sign-in (Google Identity Services, token only, no server) ---------- */
function loadGis(){
  if(window.google && google.accounts && google.accounts.oauth2) return Promise.resolve();
  return new Promise((res,rej)=>{ const s=document.createElement("script"); s.src="https://accounts.google.com/gsi/client"; s.onload=res; s.onerror=rej; document.head.append(s); });
}
async function initClient(){
  if(client) return client;
  await loadGis();
  client = google.accounts.oauth2.initTokenClient({client_id:opt.clientId, scope:SCOPE, callback:r=>{
    if(r && r.access_token){
      token = {v:r.access_token, exp:Date.now()+((+r.expires_in||3600)-120)*1000}; ls.set(K.tok, token);
      ls.set(K.on, true); waitingClick=false; paint(); soon(50);
    } else { paint(); }
  }, error_callback:()=>{ paint(); }});
  return client;
}
function validToken(){
  if(!token) token = ls.get(K.tok,null);
  return token && token.exp > Date.now() ? token.v : null;
}
/* a sign-in window may only open from a click: when the hour-long pass runs out, the next click anywhere renews it (it closes by itself) */
function needClick(){
  if(waitingClick) return; waitingClick=true; paint();
  const go=()=>{ document.removeEventListener("pointerdown",go,true); if(client) client.requestAccessToken({prompt:""}); };
  document.addEventListener("pointerdown",go,true);
}

/* ---------- Drive calls ---------- */
async function call(url, init){
  const t = validToken(); if(!t){ needClick(); throw new Error("token"); }
  const r = await fetch(url, {...init, headers:{...(init&&init.headers||{}), Authorization:"Bearer "+t}});
  if(r.status===401){ token=null; ls.del(K.tok); needClick(); throw new Error("token"); }
  if(!r.ok) throw new Error("drive "+r.status);
  return r;
}
async function findFile(){
  let id = ls.get(K.fid,null);
  if(id) return id;
  const q = encodeURIComponent(`name='${FILE}' and trashed=false`);
  const r = await (await call(`${API}?spaces=appDataFolder&q=${q}&fields=files(id)&orderBy=modifiedTime desc`)).json();
  id = r.files && r.files[0] ? r.files[0].id : null;
  if(id) ls.set(K.fid,id);
  return id;
}
async function readRemote(id){
  if(!id) return {chars:[], turns:{}};
  try{ const d = await (await call(`${API}/${id}?alt=media`)).json(); return {chars:Array.isArray(d.chars)?d.chars:[], turns:d.turns&&typeof d.turns==="object"?d.turns:{}}; }
  catch(e){ if(e.message==="drive 404"){ ls.del(K.fid); return {chars:[], turns:{}}; } throw e; }
}
async function writeRemote(id, data){
  const body = JSON.stringify({v:1, saved:Date.now(), ...data});
  if(id){ await call(`${UP}/${id}?uploadType=media`, {method:"PATCH", headers:{"Content-Type":"application/json"}, body}); return id; }
  const b = "x"+Math.random().toString(36).slice(2);
  const multi = `--${b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n${JSON.stringify({name:FILE, parents:["appDataFolder"]})}\r\n--${b}\r\nContent-Type: application/json\r\n\r\n${body}\r\n--${b}--`;
  const r = await (await call(`${UP}?uploadType=multipart&fields=id`, {method:"POST", headers:{"Content-Type":"multipart/related; boundary="+b}, body:multi})).json();
  ls.set(K.fid, r.id); return r.id;
}

/* ---------- merge ---------- */
function localState(){
  const chars = ls.get(CHARS,[])||[], turns = {};
  chars.forEach(c=>{ const t=ls.get(TURNS+c.id,null); if(t) turns[c.id]=t; });
  return {chars, turns};
}
function pick(l, r, b){
  const lh=l==null?null:hash(l), rh=r==null?null:hash(r);
  if(lh===rh) return {v:l, both:false};
  if(lh===b) return {v:r, both:false};
  if(rh===b) return {v:l, both:false};
  return {v: l==null ? r : l, both: l!=null && r!=null};
}
function joinTurns(a, b){
  const seen=new Set(), out=[];
  [...a, ...b].forEach(m=>{ const k=(m.t||0)+"|"+m.role+"|"+m.content; if(!seen.has(k)){ seen.add(k); out.push(m); } });
  return out.sort((x,y)=>(x.t||0)-(y.t||0)).slice(-KEEP);
}
function merge(L, R, B){
  const lc=new Map(L.chars.map(c=>[c.id,c])), rc=new Map(R.chars.map(c=>[c.id,c]));
  const ids=[...L.chars.map(c=>c.id), ...R.chars.map(c=>c.id).filter(id=>!lc.has(id))];
  const chars=[], turns={};
  ids.forEach(id=>{
    let c=pick(lc.get(id), rc.get(id), (B.chars||{})[id]).v;
    /* deleted on another device while this one kept chatting in it: keep the room */
    if(!c && lc.get(id) && L.turns[id] && hash(L.turns[id])!==(B.turns||{})[id]) c=lc.get(id);
    if(!c) return;
    chars.push(c);
    const l=L.turns[id], r=R.turns[id], p=pick(l, r, (B.turns||{})[id]);
    const t = p.both ? joinTurns(l, r) : p.v;
    if(t) turns[id]=t;
  });
  return {chars, turns};
}
const baseOf = S => ({chars:Object.fromEntries(S.chars.map(c=>[c.id,hash(c)])), turns:Object.fromEntries(Object.entries(S.turns).map(([k,v])=>[k,hash(v)]))});

async function sync(){
  if(!opt || !opt.clientId || !linked()) return;
  if(running){ again=true; return; }
  if(!validToken()){ needClick(); return; }
  if(!opt.canApply()){ soon(3000); return; }
  running=true;
  try{
    const id = await findFile();
    const R = await readRemote(id);
    if(!opt.canApply()){ soon(3000); return; }
    const L = localState(), B = ls.get(K.base,{chars:{},turns:{}});
    const M = merge(L, R, B);
    if(hash(M)!==hash(L)){
      if(!ls.set(CHARS, M.chars)) throw new Error("full");
      Object.keys(L.turns).forEach(k=>{ if(!M.turns[k]) ls.del(TURNS+k); });
      for(const [k,v] of Object.entries(M.turns)) if(!ls.set(TURNS+k, v)) throw new Error("full");
      opt.applied();
    }
    if(hash(M)!==hash(R) || !id) await writeRemote(id, M);
    ls.set(K.base, baseOf(M)); ls.set(K.at, Date.now()); paint();
  }catch(e){
    if(e.message==="full") say("이 기기 저장 공간이 꽉 차서 드라이브 내용을 다 못 넣었어. 프사가 큰 캐릭터를 정리해줘.");
    else if(e.message!=="token") say("드라이브와 동기화를 못 했어. 인터넷을 확인해줘. 잠시 뒤에 다시 해볼게.");
    if(e.message!=="token") soon(60000);
  }finally{
    running=false; if(again){ again=false; soon(500); }
  }
}
function soon(ms){ clearTimeout(timer); timer=setTimeout(sync, ms); }

/* ---------- public ---------- */
return {
  mount(o){
    opt=o; paint();
    if(!opt.clientId) return;
    /* loaded up front: the sign-in window has to open right inside the click, with nothing to wait for */
    initClient().then(()=>{ if(linked()){ if(validToken()) soon(300); else needClick(); } }).catch(()=>{ if(linked()) say("구글 로그인 도구를 못 불러왔어."); });
    document.addEventListener("visibilitychange",()=>{ if(document.visibilityState==="visible" && linked()) soon(300); });
    setInterval(()=>{ if(document.visibilityState==="visible" && linked() && validToken()) sync(); }, 120000);
  },
  /* the page saved characters or chats: send them up a few seconds later */
  touch(key){ if(linked() && (key===CHARS || key.startsWith(TURNS))) soon(4000); },
  connect(){
    if(!opt || !opt.clientId) return say("구글 드라이브 연동은 아직 준비 중이야.");
    if(!client){ say("구글 로그인 도구를 불러오는 중이야. 잠깐 뒤에 다시 눌러줘."); initClient().catch(()=>{}); return; }
    try{ client.requestAccessToken({prompt: linked() ? "" : "consent"}); }
    catch(e){ say("구글 로그인 창을 못 열었어. 팝업 차단을 풀어줘."); }
  },
  disconnect(){
    const t=validToken(); if(t && window.google) try{ google.accounts.oauth2.revoke(t,()=>{}); }catch(e){}
    [K.on,K.tok,K.fid,K.base,K.at].forEach(ls.del); token=null; waitingClick=false; paint();
  },
  linked, syncNow: ()=>sync()
};
})();
