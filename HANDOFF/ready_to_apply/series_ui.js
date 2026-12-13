// UI « série d'exercices » (version fonctionnelle, ancien design) — à intégrer APRÈS le redesign (reprendre la logique, pas le style).
// Dépend de fonctions existantes dans index.html : API, HAS_NATIVE, setScanStatus, openCrop/closeCrop/crop(.sel/.work),
// renderMath, renderStepHtml(s,i,true), renderCorrection(data,{isNew}), saveToHistory, switchTab, runOnline, _exportCurrent(endpoint, ext, btnId),
// plotCandidateFor.
window.__series = null; window.__seriesResults = {}; window.__seriesCancel = false;
function escHtml(t){ return String(t == null ? '' : t).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function toggleManual(forceOpen){ const box = document.getElementById('manualBox'); box.style.display = (forceOpen || box.style.display === 'none') ? 'flex' : 'none'; if(box.style.display === 'flex') document.getElementById('manualText').focus(); }
async function analyzeManual(){
  const text = document.getElementById('manualText').value; if(!text.trim()) return;
  setScanStatus('Analyse du texte…');
  try{ const r = await fetch(API+'/api/segment',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})}); const d = await r.json();
    if(!r.ok){ setScanStatus(d.detail||'Analyse impossible.',true); return; } setScanStatus(''); showSeries({segmentation:d,extraction:{kind:'text',warnings:[]}});
  }catch(e){ setScanStatus('Impossible de joindre le moteur local.',true); }
}
function startDocument(){ setScanStatus(''); if(HAS_NATIVE){ setScanStatus('Ouverture du sélecteur de fichiers…'); IversenNative.postMessage(JSON.stringify({action:'pickDocument'})); return; } document.getElementById('docFile').click(); }
async function onDocFile(ev){ const f = ev.target.files[0]; ev.target.value=''; if(f) await handleFile(f); }
async function handleFile(f){
  if(/^image\//.test(f.type) || /\.(png|jpe?g|webp|bmp|tiff?|gif)$/i.test(f.name)){ const url=URL.createObjectURL(f), img=new Image(); img.onload=()=>{openCrop(img);URL.revokeObjectURL(url);}; img.onerror=()=>setScanStatus('Image illisible.',true); img.src=url; return; }
  await importBlob(f, f.name);
}
async function importBlob(blob, name){
  setScanStatus('Lecture du document…'); const fd=new FormData(); fd.append('file',blob,name);
  try{ const r=await fetch(API+'/api/import-document',{method:'POST',body:fd}); const d=await r.json();
    if(!r.ok){ setScanStatus(d.detail||'Lecture impossible.',true); if(r.status===503) toggleManual(true); return; } setScanStatus(''); showSeries(d);
  }catch(e){ setScanStatus('Impossible de joindre le moteur local.',true); }
}
window.onNativeImport = function(d){ if(!d||d.cancelled){setScanStatus('');return;} if(d.error){setScanStatus(d.error,true);return;} setScanStatus(''); showSeries(d); };
window.onNativeScan = async function(res){
  if(!res||res.cancelled){setScanStatus('');return;} if(res.error){setScanStatus(res.error,true);return;}
  const lines=(res.lines||[]).filter(Boolean);
  if(!lines.length){ setScanStatus('Aucun texte détecté. Reprenez la photo en cadrant mieux, ou collez le texte.',true); toggleManual(true); return; }
  setScanStatus('Analyse des exercices…');
  try{ const r=await fetch(API+'/api/segment',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lines,ocr:true})}); const d=await r.json();
    if(!r.ok){ setScanStatus(d.detail||'Analyse impossible.',true); return; } setScanStatus('');
    showSeries({segmentation:d,extraction:{kind:'image',warnings:['Texte lu par reconnaissance optique : relisez les exposants, fractions et racines avant de corriger.']}});
  }catch(e){ setScanStatus('Impossible de joindre le moteur local.',true); }
};
window.validateCrop = async function(){ const s=crop.sel; const out=document.createElement('canvas'); out.width=Math.max(1,Math.round(s.w)); out.height=Math.max(1,Math.round(s.h));
  out.getContext('2d').drawImage(crop.work,s.x,s.y,s.w,s.h,0,0,out.width,out.height); closeCrop(); out.toBlob(b=>importBlob(b,'exercices.jpg'),'image/jpeg',0.92); };
(function initDrop(){ const z=document.getElementById('dropZone'); if(!z) return;
  ['dragenter','dragover'].forEach(ev=>document.addEventListener(ev,e=>{ if(document.getElementById('tab-photo').classList.contains('active')){e.preventDefault();z.classList.add('over');} }));
  ['dragleave','drop'].forEach(ev=>document.addEventListener(ev,()=>z.classList.remove('over')));
  document.addEventListener('drop',e=>{ if(!document.getElementById('tab-photo').classList.contains('active')) return; e.preventDefault(); const f=e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0]; if(f) handleFile(f); });
})();
function showSeries(data){
  const seg=data.segmentation; window.__series=JSON.parse(JSON.stringify(seg)); window.__seriesResults={};
  const warns=(data.extraction&&data.extraction.warnings)||[]; const st=seg.stats; const box=document.getElementById('seriesPanel');
  if(!st.items){ box.style.display='block'; box.innerHTML='<div class="empty">Aucun exercice détecté dans ce document. Essayez de coller le texte, ou recadrez mieux l\'image.</div>'; return; }
  let html=`<div class="series-head"><h3>Exercices détectés</h3><span class="series-stats">${st.exercises} exercice(s) · ${st.items} question(s) · <b>${st.recognized}</b> reconnue(s)${st.prose?' · '+st.prose+' énoncé(s) rédigé(s)':''}</span></div>`;
  warns.forEach(w=>{ html+=`<div class="series-warn">${escHtml(w)}</div>`; });
  html+=`<div class="hint-line">Relisez chaque ligne (modifiable), décochez ce que vous ne voulez pas corriger, puis lancez la correction.</div>`;
  seg.exercises.forEach(ex=>{ html+=`<div class="ex-block"><h4>${escHtml(ex.title)}</h4>`;
    ex.items.forEach(it=>{ const det=it.detected; const checked=det||it.kind==='math';
      const chip=det?`<span class="chip ok">${escHtml(det.label)}</span>`:(it.kind==='math'?'<span class="chip warn">à préciser</span>':'<span class="chip warn">énoncé rédigé</span>');
      const expo=it.check_exponent?'<span class="chip warn" title="Un exposant a peut-être été perdu (x2 au lieu de x²) : vérifiez avant de corriger">exposant ?</span>':'';
      const ctx=it.context?`<span class="chip ctx" title="${escHtml(it.context)}">Consigne : ${escHtml(it.context)}</span>`:'';
      html+=`<div class="series-item" data-id="${it.id}"><input type="checkbox" ${checked?'checked':''} onchange="updateSeriesCount()" aria-label="Corriger cette question"><div class="si-main"><textarea class="si-text" rows="1" oninput="onSeriesEdit('${it.id}',this)">${escHtml(it.text)}</textarea><div class="si-meta" id="meta-${it.id}">${chip}${expo}${ctx}</div></div></div>`; });
    html+='</div>'; });
  html+=`<div class="series-actions"><button class="btn btn-primary" id="runSeriesBtn" onclick="runSeries()">Corriger la sélection</button><button class="btn btn-ghost" onclick="seriesSelect(true)">Tout cocher</button><button class="btn btn-ghost" onclick="seriesSelect(false)">Tout décocher</button><button class="btn btn-ghost" id="cancelSeriesBtn" style="display:none" onclick="window.__seriesCancel=true">Annuler</button><span class="series-stats" id="seriesCount"></span></div><div class="progress" id="seriesProgress"><div></div></div>`;
  box.style.display='block'; box.innerHTML=html; box.querySelectorAll('.si-text').forEach(t=>autosize(t)); updateSeriesCount(); box.scrollIntoView({behavior:'smooth',block:'start'});
}
function autosize(t){ t.style.height='auto'; t.style.height=Math.min(t.scrollHeight+2,160)+'px'; }
function onSeriesEdit(id,el){ autosize(el); const m=document.getElementById('meta-'+id); if(m&&!m.dataset.edited){ m.dataset.edited='1'; m.insertAdjacentHTML('afterbegin','<span class="chip warn">modifié</span>'); } }
function seriesSelect(on){ document.querySelectorAll('#seriesPanel .series-item input[type=checkbox]').forEach(c=>c.checked=on); updateSeriesCount(); }
function updateSeriesCount(){ const n=document.querySelectorAll('#seriesPanel .series-item input[type=checkbox]:checked').length; const el=document.getElementById('seriesCount'), b=document.getElementById('runSeriesBtn'); if(el) el.textContent=n+' question(s) sélectionnée(s)'; if(b) b.disabled=n===0; }
function collectSeriesItems(){ const out=[]; window.__series.exercises.forEach(ex=>ex.items.forEach(it=>{ const row=document.querySelector(`#seriesPanel .series-item[data-id="${it.id}"]`); if(!row||!row.querySelector('input[type=checkbox]').checked) return; const text=row.querySelector('.si-text').value.trim(); if(text) out.push({id:it.id,text,context:it.context||'',exTitle:ex.title}); })); return out; }
async function runSeries(){
  const items=collectSeriesItems(); if(!items.length) return; window.__seriesCancel=false; window.__seriesResults={};
  const bar=document.getElementById('seriesProgress'), fill=bar.firstElementChild, runBtn=document.getElementById('runSeriesBtn'), cancelBtn=document.getElementById('cancelSeriesBtn');
  bar.style.display='block'; fill.style.width='0%'; runBtn.disabled=true; cancelBtn.style.display='inline-block';
  const CH=4; let done=0;
  for(let i=0;i<items.length&&!window.__seriesCancel;i+=CH){ const chunk=items.slice(i,i+CH);
    try{ const r=await fetch(API+'/api/solve-batch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({items:chunk.map(c=>({id:c.id,text:c.text,context:c.context}))})}); const d=await r.json();
      if(!r.ok) chunk.forEach(c=>window.__seriesResults[c.id]={id:c.id,status:'error',message:d.detail||'Erreur du moteur',statement:c.text}); else d.results.forEach(res=>window.__seriesResults[res.id]=res);
    }catch(e){ chunk.forEach(c=>window.__seriesResults[c.id]={id:c.id,status:'error',message:'Moteur local injoignable.',statement:c.text}); }
    done+=chunk.length; fill.style.width=Math.round(100*done/items.length)+'%'; document.getElementById('seriesCount').textContent=`Correction ${done}/${items.length}…`; }
  runBtn.disabled=false; cancelBtn.style.display='none'; bar.style.display='none'; updateSeriesCount(); window.__seriesItems=items; renderSeriesResults();
}
function finalLatex(c){ const last=c.steps[c.steps.length-1]; return last?last.result_latex:''; }
function renderSeriesResults(){
  const items=window.__seriesItems||[], res=window.__seriesResults; const cnt={ok:0,unrecognized:0,error:0,timeout:0}; let body='', lastEx=null;
  items.forEach(it=>{ const r=res[it.id]; if(!r) return; cnt[r.status]=(cnt[r.status]||0)+1;
    if(it.exTitle!==lastEx){ body+=`<h4 class="res-ex">${escHtml(it.exTitle)}</h4>`; lastEx=it.exTitle; }
    if(r.status==='ok'){ const c=r.correction; const steps=c.steps.map((s,i)=>renderStepHtml(s,i,true)).join('');
      body+=`<details class="res-item"><summary><span class="chip ok">${escHtml(r.label)}</span><span class="res-stmt">${escHtml(it.text)}</span><span class="res-ans">${renderMath(finalLatex(c))}</span></summary><div class="steps" style="padding:12px 14px;">${steps}<div style="text-align:right;margin-top:8px;"><button class="btn btn-ghost" onclick="openSeriesItem('${it.id}')">Ouvrir seul (graphique, export)</button></div></div></details>`;
    }else{ const label=r.status==='unrecognized'?'non reconnu':(r.status==='timeout'?'trop long':'erreur');
      body+=`<details class="res-item" open><summary><span class="chip warn">${label}</span><span class="res-stmt">${escHtml(it.text)}</span></summary><div class="res-fail">${escHtml(r.message||'Non corrigé')}<div class="err-actions"><button class="btn btn-ghost" onclick="backToSeriesEdit('${it.id}')">Modifier l'énoncé</button><button class="btn btn-ghost" onclick="askOnlineFor('${it.id}')">Assistant en ligne</button></div></div></details>`; } });
  const merged=buildMergedCorrection(items,res); window.__mergedSeries=merged; const bad=cnt.unrecognized+cnt.error+cnt.timeout;
  const head=`<div class="correction-head"><div><h2>Série corrigée</h2><p class="series-summary"><span>${cnt.ok} corrigé(s)</span>${bad?`<span>${bad} à vérifier</span>`:''}<span>sur ${items.length}</span></p></div></div>`;
  const panel=document.getElementById('panel');
  panel.innerHTML=head+`<div style="padding:4px 18px 8px;">${body}</div><div class="export-bar"><button class="btn btn-ghost" id="exportDocxBtn" onclick="exportSeries('docx')">Exporter la série en Word</button><button class="btn btn-ghost" id="exportPdfBtn" onclick="exportSeries('pdf')">Exporter la série en PDF</button></div>`;
  window.__lastCorrection=merged; window.__lastFunctionStr=null; window.__currentSolverInfo={type:'series',label:"Série d'exercices"};
  if(cnt.ok){ try{ saveToHistory(merged); }catch(e){} } panel.scrollIntoView({behavior:'smooth',block:'start'});
}
function buildMergedCorrection(items,res){ const steps=[]; let n=0;
  items.forEach(it=>{ const r=res[it.id]; if(!r) return; n++; const tag=`Ex. ${n}`;
    if(r.status==='ok') r.correction.steps.forEach((s,i)=>steps.push({...s,title:(i===0?`${tag} — ${it.text.slice(0,70)}  ·  `:`${tag} · `)+s.title}));
    else steps.push({title:`${tag} — non corrigé`,result_latex:'\\text{non corrigé}',explanation:`${it.text} — ${r.message||''}`,rule_recalled:null,warning:null,is_complete:false,weight:0}); });
  return {exercise_title:"Série d'exercices corrigée",function_str:'',subject_line:`${n} question(s)`,score:null,score_max:20,steps,figure:null}; }
async function exportSeries(kind){ window.__lastCorrection=window.__mergedSeries; if(kind==='pdf') return _exportCurrent('/api/export-pdf','.pdf','exportPdfBtn'); return _exportCurrent('/api/export-docx','.docx','exportDocxBtn'); }
function openSeriesItem(id){ const r=window.__seriesResults[id]; if(!r||!r.correction) return; window.__seriesHtml=document.getElementById('panel').innerHTML; renderCorrection(r.correction,{isNew:false});
  document.getElementById('panel').insertAdjacentHTML('afterbegin','<div style="padding:10px 18px;"><button class="btn btn-ghost" onclick="backToSeries()">← Retour à la série</button></div>');
  window.__lastFunctionStr=(typeof plotCandidateFor==='function')?plotCandidateFor(r.solver_id,{f:(r.statement.match(/f\s*\(\s*x\s*\)\s*=\s*(.+)$/)||[,''])[1]}):null; }
function backToSeries(){ if(window.__seriesHtml){ document.getElementById('panel').innerHTML=window.__seriesHtml; window.__lastCorrection=window.__mergedSeries; } }
function backToSeriesEdit(id){ document.getElementById('seriesPanel').scrollIntoView({behavior:'smooth',block:'start'}); const t=document.querySelector(`#seriesPanel .series-item[data-id="${id}"] .si-text`); if(t) t.focus(); }
function askOnlineFor(id){ const it=(window.__seriesItems||[]).find(x=>x.id===id); if(!it) return; document.getElementById('quickInput').value=(it.context?it.context+' : ':'')+it.text; switchTab('solver'); runOnline(document.getElementById('quickInput').value); }
