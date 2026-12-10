/* Device album for the chat pages.
   Photos are added from the page itself and kept only in this browser (IndexedDB),
   so each device has its own album. Zip export/import moves an album between devices. */
window.DeviceAlbum = (()=>{
const MAX = 60;
const API = "https://api.anthropic.com/v1/messages";
const CAPTION_MODEL = "claude-haiku-5-5";

const css = `
.album-panel{display:flex;flex-direction:column;gap:10px;padding:12px 16px;background:var(--panel);border-bottom:1px solid var(--line);max-height:58vh;overflow-y:auto}
.album-head{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.album-head b{color:var(--fg);font-weight:600;font-size:14px}
.album-head .album-info{flex:1 1 100%;order:9}
.album-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px}
.album-item{display:flex;flex-direction:column;gap:6px;border:1px solid var(--line);border-radius:12px;padding:6px;background:var(--bg)}
.album-item img{width:100%;aspect-ratio:1/1;object-fit:cover;border-radius:8px;display:block}
.album-item input{font:inherit;font-size:16px;color:var(--fg);background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:5px 8px;width:100%}
.album-item .row2{display:flex;align-items:center;gap:2px;font-size:11.5px;color:var(--muted)}
.album-item .row2 span{min-width:0;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.album-item .row2 button{font:inherit;font-size:12px;color:var(--muted);background:none;border:0;cursor:pointer;padding:4px 5px;flex:none}
.album-empty{font-size:13px;color:var(--muted)}`;
const st = document.createElement("style"); st.textContent = css; document.head.append(st);

/* ---------- storage (IndexedDB) ---------- */
let dbp = null;
function openDb(){
  if(!dbp) dbp = new Promise((res,rej)=>{
    const r = indexedDB.open("chat-album", 1);
    r.onupgradeneeded = () => { r.result.createObjectStore("photos", {keyPath:"id"}); };
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error);
  });
  return dbp;
}
function req(mode, fn){
  return openDb().then(d => new Promise((res,rej)=>{
    const t = d.transaction("photos", mode), r = fn(t.objectStore("photos"));
    t.oncomplete = () => res(r && r.result); t.onerror = t.onabort = () => rej(t.error);
  }));
}
const dbAll = () => req("readonly", s => s.getAll());
const dbPut = p => req("readwrite", s => s.put(p));
const dbDel = id => req("readwrite", s => s.delete(id));

let all = [];   /* every photo on this device, all owners */
const ready = dbAll().then(r => { all = (r||[]).filter(x => x && x.id && typeof x.img === "string"); }).catch(() => { all = []; });

/* ---------- images ---------- */
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2,7);
function shrink(blob){
  return new Promise((res,rej)=>{ const r = new FileReader(); r.onerror = rej;
    r.onload = () => { const img = new Image(); img.onerror = rej; img.onload = () => {
      const W = Math.min(820, img.width), H = Math.round(img.height*W/img.width);
      const c = document.createElement("canvas"); c.width = W; c.height = H; c.getContext("2d").drawImage(img,0,0,W,H);
      res(c.toDataURL("image/jpeg", 0.72)); }; img.src = r.result; };
    r.readAsDataURL(blob); });
}
/* near-duplicate check: 16x16 average hash compared by Hamming distance */
function hash(dataUrl){
  return new Promise(res=>{ const im = new Image();
    im.onload = () => { try{ const c = document.createElement("canvas"); c.width = c.height = 16; const x = c.getContext("2d"); x.drawImage(im,0,0,16,16);
      const d = x.getImageData(0,0,16,16).data, g = []; for(let i=0;i<d.length;i+=4) g.push(d[i]*.3+d[i+1]*.59+d[i+2]*.11);
      const avg = g.reduce((a,b)=>a+b,0)/g.length; res({bits:g.map(v=>v>avg?1:0), ratio:im.width/im.height}); }catch(e){ res(null); } };
    im.onerror = () => res(null); im.src = dataUrl; });
}
function same(a,b){ if(!a||!b||Math.abs(a.ratio-b.ratio)>0.03) return false; let n=0; for(let i=0;i<a.bits.length;i++) if(a.bits[i]!==b.bits[i]) n++; return n<=12; }
const hashes = new Map();
async function hashOf(p){ if(!hashes.has(p.id)) hashes.set(p.id, await hash(p.img)); return hashes.get(p.id); }
function dataUrlToBlob(u){
  const i = u.indexOf(","), mime = (u.slice(0,i).match(/data:([^;]+)/)||[])[1] || "image/jpeg";
  const bin = atob(u.slice(i+1)), arr = new Uint8Array(bin.length); for(let k=0;k<bin.length;k++) arr[k] = bin.charCodeAt(k);
  return new Blob([arr], {type:mime});
}
function loadScript(src){ return new Promise((res,rej)=>{ const s = document.createElement("script"); s.src = src; s.onload = res; s.onerror = rej; document.head.append(s); }); }
async function zipLib(){ if(!window.JSZip) await loadScript("https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"); return window.JSZip; }

/* ---------- automatic caption with the person's own API key ---------- */
async function describe(img, key, hint){
  const i = img.indexOf(","), mt = (img.slice(0,i).match(/data:([^;]+)/)||[])[1] || "image/jpeg";
  const res = await fetch(API, {method:"POST",
    headers:{"content-type":"application/json","x-api-key":key,"anthropic-version":"2023-06-01","anthropic-dangerous-direct-browser-access":"true"},
    body:JSON.stringify({model:CAPTION_MODEL, max_tokens:120, messages:[{role:"user", content:[
      {type:"image", source:{type:"base64", media_type:mt, data:img.slice(i+1)}}, {type:"text", text:hint}]}]})});
  if(!res.ok) throw new Error(res.status===401 ? "API 키가 맞지 않아." : res.status===429 ? "잠깐 쉬었다가 다시 눌러줘." : "설명 적기가 안 됐어. 다시 눌러줘.");
  const d = await res.json();
  return (d.content||[]).filter(c=>c.type==="text").map(c=>c.text).join("").replace(/["'\n\[\]]/g," ").replace(/\s+/g," ").trim().slice(0,60);
}

/* ---------- panel ---------- */
function mount(o){
  /* o: {panel, owner, title(), getKey(), hint(), onChange()} */
  let owner = o.owner;
  const auto = typeof o.getKey === "function";   /* no captioning model: descriptions are typed by hand */
  const capping = new Set();
  const el = (t,c) => { const e = document.createElement(t); if(c) e.className = c; return e; };
  const btn = (t,c) => { const b = el("button", c||"ghost"); b.type = "button"; b.textContent = t; return b; };
  const P = o.panel; P.classList.add("album-panel"); P.textContent = "";
  const head = el("div","album-head"), title = el("b"), info = el("span","album-info");
  const INFO = auto ? "여기 넣은 사진 중에서 대화하다 어울리는 걸 골라 보내. 사진은 이 기기에만 저장돼." : "여기 넣은 사진 중에서 대화하다 어울리는 걸 골라 보내. 사진마다 무슨 장면인지 꼭 적어줘. 그걸 보고 골라. 사진은 이 기기에만 저장돼.";
  const bAdd = btn("사진 추가"), bAuto = btn("설명 자동으로 적기"), bExp = btn("내보내기"), bImp = btn("가져오기"), bClr = btn("전부 지우기"), bClose = btn("닫기");
  const fAdd = el("input"); fAdd.type = "file"; fAdd.accept = "image/*"; fAdd.multiple = true; fAdd.hidden = true;
  const fImp = el("input"); fImp.type = "file"; fImp.accept = ".zip,application/zip"; fImp.hidden = true;
  head.append(title, bAdd, bAuto, bExp, bImp, bClr, bClose, info, fAdd, fImp);
  const grid = el("div","album-grid"); P.append(head, grid);
  info.textContent = INFO; bAuto.hidden = !auto;
  const say = t => { info.textContent = t; clearTimeout(say.t); say.t = setTimeout(()=>{ info.textContent = INFO; }, 4500); };

  const list = () => all.filter(p => p.owner===owner).sort((a,b) => a.t-b.t);
  function changed(){ paint(); if(o.onChange) o.onChange(); }
  function paint(){
    title.textContent = o.title();
    grid.textContent = "";
    const L = list();
    if(!L.length){ const e = el("div","album-empty"); e.textContent = "아직 사진이 없어. 사진 추가를 눌러서 넣어줘."; grid.append(e); }
    L.forEach((p,i)=>{
      const it = el("div","album-item");
      const im = new Image(); im.alt = p.cap || "앨범 사진"; im.src = p.img; im.loading = "lazy";
      const inp = el("input"); inp.value = p.cap || ""; inp.maxLength = 120; inp.setAttribute("aria-label", (i+1)+"번 사진 설명");
      inp.placeholder = capping.has(p.id) ? "설명 적는 중…" : "무슨 장면이야?";
      inp.addEventListener("change", ()=>{ p.cap = inp.value.trim(); dbPut(p).catch(()=>{}); if(o.onChange) o.onChange(); });
      const r2 = el("div","row2"), n = el("span"); n.textContent = (i+1)+"번"+(p.name ? " · "+p.name : ""); n.title = p.name || "";
      r2.append(n);
      if(auto && !capping.has(p.id)){ const c = btn(p.cap ? "다시 적기" : "설명 적기", ""); c.onclick = () => caption(p, true); r2.append(c); }
      const d = btn("지우기", "");
      d.onclick = () => {
        if(!d.dataset.arm){ d.dataset.arm = "1"; d.textContent = "정말?"; setTimeout(()=>{ delete d.dataset.arm; d.textContent = "지우기"; }, 3000); return; }
        all = all.filter(x => x.id!==p.id); hashes.delete(p.id); dbDel(p.id).catch(()=>{}); changed();
      };
      r2.append(d); it.append(im, inp, r2); grid.append(it);
    });
    bAdd.disabled = L.length >= MAX;
  }
  async function caption(p, force){
    const key = o.getKey();
    if(!key){ say("설정에서 API 키를 넣으면 설명을 자동으로 적어줄 수 있어. 직접 적어도 돼."); return; }
    if(capping.has(p.id) || (p.cap && !force)) return;
    capping.add(p.id); paint();
    try{ const c = await describe(p.img, key, o.hint()); if(c){ p.cap = c; await dbPut(p); } }
    catch(e){ say(e.message || "설명 적기가 안 됐어. 다시 눌러줘."); }
    capping.delete(p.id); changed();
  }
  /* add one image (file or blob); returns the photo, "dup", "full" or null */
  async function addOne(blob, name, cap){
    if(list().length >= MAX) return "full";
    const img = await shrink(blob), h = await hash(img);
    for(const q of list()) if(same(h, await hashOf(q))) return "dup";
    const p = {id:uid(), owner, img, cap:String(cap||"").slice(0,120), name:String(name||"").slice(0,120), t:Date.now()+all.length};
    await dbPut(p); hashes.set(p.id, h); all.push(p); return p;
  }
  async function addMany(entries){
    let added = [], dup = 0, full = false;
    for(const e of entries){
      try{
        const r = await addOne(e.blob, e.name, e.cap);
        if(r==="dup") dup++; else if(r==="full"){ full = true; break; } else if(r) added.push(r);
        if(added.length % 4 === 1) paint();
      }catch(err){ if(err && err.name==="QuotaExceededError"){ say("이 기기 저장 공간이 꽉 찼어."); break; } }
    }
    changed();
    say((added.length ? added.length+"장 넣었어." : "새로 넣은 사진이 없어.") + (dup ? " 이미 있는 사진 "+dup+"장은 뺐어." : "") + (full ? " 앨범은 "+MAX+"장까지야." : ""));
    if(auto && o.getKey()) for(const p of added) if(!p.cap) await caption(p, false);
  }

  bAdd.onclick = () => fAdd.click();
  fAdd.onchange = () => { const fs = [...(fAdd.files||[])]; fAdd.value = ""; addMany(fs.filter(f=>/^image\//.test(f.type)).map(f=>({blob:f, name:f.name, cap:""}))); };
  bAuto.onclick = async () => {
    const todo = list().filter(p => !p.cap);
    if(!todo.length) return say("설명이 비어 있는 사진이 없어. 하나씩 고치려면 사진 밑 '다시 적기'를 눌러.");
    if(!o.getKey()) return say("설정에서 API 키를 먼저 넣어줘.");
    bAuto.disabled = true;
    for(let i=0;i<todo.length;i++){ bAuto.textContent = "적는 중 "+(i+1)+"/"+todo.length; await caption(todo[i], false); }
    bAuto.textContent = "설명 자동으로 적기"; bAuto.disabled = false;
  };
  bExp.onclick = async () => {
    const L = list(); if(!L.length) return say("앨범이 비어 있어.");
    bExp.disabled = true; bExp.textContent = "묶는 중…";
    try{
      const Z = await zipLib(), zip = new Z(), used = new Set(), meta = [];
      L.forEach((p,i)=>{
        const base = String(p.name||("photo-"+(i+1))).replace(/\.[^.]+$/,"").replace(/[\\/:*?"<>|]/g,"_").trim() || ("photo-"+(i+1));
        let fn = base+".jpg", k = 2; while(used.has(fn)) fn = base+" ("+(k++)+").jpg"; used.add(fn);
        zip.file("album/"+fn, dataUrlToBlob(p.img)); meta.push({file:fn, caption:p.cap||""});
      });
      zip.file("album/album.json", JSON.stringify(meta, null, 2));
      const url = URL.createObjectURL(await zip.generateAsync({type:"blob"}));
      const a = el("a"); a.href = url; a.download = "album.zip"; document.body.append(a); a.click(); a.remove();
      setTimeout(()=>URL.revokeObjectURL(url), 3000);
      say("album.zip으로 저장했어. 다른 기기에서 '가져오기' 하면 돼.");
    }catch(e){ say("내보내기가 안 됐어. 인터넷 연결을 확인하고 다시 눌러줘."); }
    bExp.textContent = "내보내기"; bExp.disabled = false;
  };
  bImp.onclick = () => fImp.click();
  fImp.onchange = async () => {
    const f = fImp.files && fImp.files[0]; fImp.value = ""; if(!f) return;
    bImp.disabled = true; bImp.textContent = "여는 중…";
    try{
      const Z = await zipLib(), z = await Z.loadAsync(f);
      const metaPath = Object.keys(z.files).find(n => /(^|\/)album\.json$/i.test(n));
      let picks = [];
      if(metaPath){
        const base = metaPath.replace(/album\.json$/i, ""), meta = JSON.parse(await z.file(metaPath).async("string"));
        (Array.isArray(meta) ? meta : []).forEach(m => { const zf = m && typeof m.file==="string" && z.file(base+m.file); if(zf) picks.push({zf, name:m.file, cap:m.caption||""}); });
      } else {
        picks = Object.values(z.files).filter(x => !x.dir && /\.(jpe?g|png|webp|gif)$/i.test(x.name)).map(x => ({zf:x, name:x.name.split("/").pop(), cap:""}));
      }
      if(!picks.length) say("zip 안에서 사진을 못 찾았어.");
      else { const entries = []; for(const p of picks) entries.push({blob: await p.zf.async("blob"), name:p.name, cap:p.cap}); await addMany(entries); }
    }catch(e){ say("이 파일은 열 수 없어. 내보내기로 만든 zip인지 확인해줘."); }
    bImp.textContent = "가져오기"; bImp.disabled = false;
  };
  bClr.onclick = () => {
    if(!bClr.dataset.arm){ bClr.dataset.arm = "1"; bClr.textContent = "정말 다 지울까?"; setTimeout(()=>{ delete bClr.dataset.arm; bClr.textContent = "전부 지우기"; }, 3500); return; }
    delete bClr.dataset.arm; bClr.textContent = "전부 지우기";
    list().forEach(p => { hashes.delete(p.id); dbDel(p.id).catch(()=>{}); });
    all = all.filter(p => p.owner!==owner); changed();
  };
  bClose.onclick = () => { P.hidden = true; };

  ready.then(changed);
  return {
    ready, list,
    byId: id => all.find(p => p.id===id) || null,
    setOwner(x){ owner = x; paint(); },
    removeOwner(x){ all.filter(p => p.owner===x).forEach(p => dbDel(p.id).catch(()=>{})); all = all.filter(p => p.owner!==x); paint(); },
    open(){ P.hidden = false; paint(); },
    toggle(){ P.hidden = !P.hidden; if(!P.hidden) paint(); }
  };
}
return {mount};
})();
