/* Crop and resize a picture before it is saved (profile photo, album photos).
   ImageCropper.open(src, opts) shows a dialog and resolves to a JPEG data URL, or null when cancelled.
   opts: {title, round (circle guide, square output), out (fixed output side, e.g. 256),
          aspects: [[label, ratio|0]] (0 = the picture's own shape), sizes: [[label, longest side]], size (default longest side)} */
window.ImageCropper = (()=>{
const css = `
.crop-back{position:fixed;inset:0;z-index:1000;background:rgba(0,0,0,.55);display:grid;place-items:center;padding:12px}
.crop-box{background:var(--panel);color:var(--fg);border-radius:16px;width:min(480px,100%);max-height:100%;overflow:auto;display:flex;flex-direction:column;gap:10px;padding:14px}
.crop-box h3{margin:0;font-size:15px}
.crop-stage{position:relative;width:100%;aspect-ratio:1/1;background:#111;border-radius:12px;overflow:hidden;touch-action:none;cursor:grab}
.crop-stage:active{cursor:grabbing}
.crop-stage canvas{position:absolute;inset:0;width:100%;height:100%}
.crop-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px;font-size:13px;color:var(--muted)}
.crop-row .lbl{min-width:44px}
.crop-row button{font:inherit;font-size:13px;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:999px;padding:4px 10px;cursor:pointer}
.crop-row button.on{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
.crop-row input[type=range]{flex:1;accent-color:var(--accent)}
.crop-foot{display:flex;justify-content:flex-end;gap:8px}
.crop-foot button{font:inherit;font-size:14px;border-radius:10px;padding:7px 14px;cursor:pointer;border:1px solid var(--line);background:var(--bg);color:var(--fg)}
.crop-foot button.ok{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
.crop-hint{font-size:12px;color:var(--muted)}`;
let styled = false;

function load(src){
  return new Promise((res,rej)=>{ const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = src; });
}

async function open(src, o = {}){
  if(!styled){ const st = document.createElement("style"); st.textContent = css; document.head.append(st); styled = true; }
  const img = await load(src);
  const IW = img.naturalWidth, IH = img.naturalHeight;
  const aspects = o.round ? [["정사각형", 1]] : (o.aspects || [["원본", 0], ["1:1", 1], ["4:3", 4/3], ["3:4", 3/4], ["16:9", 16/9]]);
  const sizes = o.out ? null : (o.sizes || [["작게", 480], ["보통", 820], ["크게", 1200]]);
  let ratio = aspects[0][1] || IW/IH, size = o.size || (sizes ? sizes[1][1] : 0);

  const el = (t,c,txt) => { const e = document.createElement(t); if(c) e.className = c; if(txt!=null) e.textContent = txt; return e; };
  const back = el("div","crop-back"), box = el("div","crop-box"); back.append(box);
  box.setAttribute("role","dialog"); box.setAttribute("aria-label", o.title || "사진 자르기");
  const stage = el("div","crop-stage"), cv = el("canvas"); stage.append(cv);
  box.append(el("h3","",o.title || "사진 자르기"), stage, el("div","crop-hint","사진을 끌어서 옮기고, 아래 막대나 두 손가락(마우스 휠)으로 크게 하거나 작게 해."));

  const zoomRow = el("div","crop-row"), zoom = el("input"); zoom.type = "range"; zoom.min = "1"; zoom.max = "5"; zoom.step = "0.01"; zoom.value = "1";
  zoomRow.append(el("span","lbl","확대"), zoom); box.append(zoomRow);
  const chips = (label, list, cur, pick) => {
    if(!list || list.length < 2) return;
    const r = el("div","crop-row"); r.append(el("span","lbl",label));
    list.forEach(([t,v]) => { const b = el("button", v===cur ? "on" : "", t); b.type = "button";
      b.onclick = () => { r.querySelectorAll("button").forEach(x => x.classList.remove("on")); b.classList.add("on"); pick(v); }; r.append(b); });
    box.append(r);
  };
  chips("모양", aspects, aspects[0][1], v => { ratio = v || IW/IH; fit(true); });
  const sizeNote = el("span","crop-hint");
  chips("크기", sizes, size, v => { size = v; note(); });
  if(sizes){ const r = el("div","crop-row"); r.append(sizeNote); box.append(r); }
  const foot = el("div","crop-foot"), bNo = el("button","","취소"), bOk = el("button","ok","적용");
  bNo.type = bOk.type = "button"; foot.append(bNo, bOk); box.append(foot);
  document.body.append(back);

  /* view state: frame (crop window) in stage pixels; image drawn at scale s with top-left at (x,y) */
  let W = 0, fw = 0, fh = 0, fx = 0, fy = 0, base = 1, s = 1, x = 0, y = 0;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  function layout(){
    W = stage.clientWidth;
    cv.width = W*dpr; cv.height = W*dpr;
    const m = W*0.08, room = W - 2*m;
    if(ratio >= 1){ fw = room; fh = room/ratio; } else { fh = room; fw = room*ratio; }
    fx = (W-fw)/2; fy = (W-fh)/2;
    base = Math.max(fw/IW, fh/IH);
  }
  function clamp(){
    s = Math.max(base, s);
    x = Math.min(fx, Math.max(fx + fw - IW*s, x));
    y = Math.min(fy, Math.max(fy + fh - IH*s, y));
  }
  function fit(keepCenter){
    const cx = keepCenter && W ? (fx + fw/2 - x)/s : IW/2, cy = keepCenter && W ? (fy + fh/2 - y)/s : IH/2;
    layout(); s = base*(+zoom.value); x = fx + fw/2 - cx*s; y = fy + fh/2 - cy*s; clamp(); draw(); note();
  }
  function zoomTo(ns, px, py){
    const ix = (px - x)/s, iy = (py - y)/s;
    s = Math.min(base*5, Math.max(base, ns)); x = px - ix*s; y = py - iy*s; clamp();
    zoom.value = String(s/base); draw(); note();
  }
  function draw(){
    const g = cv.getContext("2d"); g.setTransform(dpr,0,0,dpr,0,0);
    g.clearRect(0,0,W,W); g.drawImage(img, x, y, IW*s, IH*s);
    g.save(); g.fillStyle = "rgba(0,0,0,.55)"; g.beginPath(); g.rect(0,0,W,W);
    if(o.round) g.arc(fx+fw/2, fy+fh/2, fw/2, 0, Math.PI*2, true); else g.rect(fx+fw, fy, -fw, fh);
    g.fill("evenodd"); g.restore();
    g.strokeStyle = "rgba(255,255,255,.9)"; g.lineWidth = 1.5; g.beginPath();
    if(o.round) g.arc(fx+fw/2, fy+fh/2, fw/2, 0, Math.PI*2); else g.rect(fx, fy, fw, fh);
    g.stroke();
  }
  const cropRect = () => ({sx:(fx-x)/s, sy:(fy-y)/s, sw:fw/s, sh:fh/s});
  function outSize(){
    const r = cropRect();
    if(o.out) return [o.out, o.out];
    const k = Math.min(1, size/Math.max(r.sw, r.sh));
    return [Math.max(1, Math.round(r.sw*k)), Math.max(1, Math.round(r.sh*k))];
  }
  function note(){ if(sizes){ const [w,h] = outSize(); sizeNote.textContent = "저장 크기: "+w+" × "+h; } }

  /* dragging and pinching */
  const pts = new Map(); let pinch = null;
  stage.addEventListener("pointerdown", e => { stage.setPointerCapture(e.pointerId); pts.set(e.pointerId, {x:e.clientX, y:e.clientY}); pinch = null; });
  stage.addEventListener("pointermove", e => {
    if(!pts.has(e.pointerId)) return;
    const prev = pts.get(e.pointerId), cur = {x:e.clientX, y:e.clientY}; pts.set(e.pointerId, cur);
    const R = stage.getBoundingClientRect(), k = W / R.width;
    if(pts.size === 1){ x += (cur.x-prev.x)*k; y += (cur.y-prev.y)*k; clamp(); draw(); return; }
    const [a,b] = [...pts.values()], d = Math.hypot(a.x-b.x, a.y-b.y);
    const mx = ((a.x+b.x)/2 - R.left)*k, my = ((a.y+b.y)/2 - R.top)*k;
    if(pinch) zoomTo(s * d/pinch, mx, my);
    pinch = d;
  });
  const up = e => { pts.delete(e.pointerId); pinch = null; };
  stage.addEventListener("pointerup", up); stage.addEventListener("pointercancel", up);
  stage.addEventListener("wheel", e => { e.preventDefault(); const R = stage.getBoundingClientRect(), k = W/R.width;
    zoomTo(s * Math.exp(-e.deltaY*0.0015), (e.clientX-R.left)*k, (e.clientY-R.top)*k); }, {passive:false});
  zoom.addEventListener("input", () => zoomTo(base*(+zoom.value), fx+fw/2, fy+fh/2));
  const onResize = () => fit(true); window.addEventListener("resize", onResize);

  layout(); fit(false);
  return new Promise(res => {
    const done = v => { window.removeEventListener("resize", onResize); document.removeEventListener("keydown", key); back.remove(); res(v); };
    const key = e => { if(e.key === "Escape") done(null); };
    document.addEventListener("keydown", key);
    bNo.onclick = () => done(null);
    back.addEventListener("pointerdown", e => { if(e.target === back) done(null); });
    bOk.onclick = () => {
      const r = cropRect(), [w,h] = outSize(), c = document.createElement("canvas"); c.width = w; c.height = h;
      const g = c.getContext("2d"); g.imageSmoothingQuality = "high";
      g.fillStyle = "#fff"; g.fillRect(0,0,w,h);
      g.drawImage(img, r.sx, r.sy, r.sw, r.sh, 0, 0, w, h);
      done(c.toDataURL("image/jpeg", o.out ? 0.85 : 0.8));
    };
  });
}
return {open};
})();
