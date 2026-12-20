'use strict';
const el=id=>document.getElementById(id), all=s=>Array.from(document.querySelectorAll(s));
const api=location.protocol.startsWith('http'), fmt=v=>Math.round(v).toLocaleString('en-US'),tl=v=>fmt(v)+' TL';
const safe=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const line=(a,b)=>'<div class="line"><span>'+a+'</span><b>'+b+'</b></div>';
const gap=r=>r.estimate>0?100*(r.unit_tl_m2/r.estimate-1):Infinity;
const group=r=>gap(r)<-15?'Below':gap(r)>15?'Above':'In range';
const badge=r=>'<b class="badge '+group(r)+'">'+group(r)+' · '+(gap(r)>0?'+':'')+gap(r).toFixed(1)+'%</b>';
const clean=s=>s.toLocaleLowerCase('tr').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replaceAll('ı','i');
const options=list=>list.map(z=>'<option>'+safe(z)+'</option>').join('');
const types=[...new Set(base.rows.map(r=>r.imar_durumu).filter(Boolean))].sort();
el('zone').innerHTML='<option value="">Unknown</option>'+options(types);
el('zoning').innerHTML='<option value="">All zoning</option><option value="missing">Unreported</option>'+options(types);
el('people').textContent=team.map(m=>m.name.trim()).filter(Boolean).join(' · ')||'Karabük University · Team details pending';
el('state').textContent=api?'Study data':'Offline preview';
let dataset=base,shown=[],picked=base.rows[208],mode=0,epoch=0,tab=0;
const standard={name:'Grid scenario',alan_m2:1000,imar_durumu:'Tarla',arsa_tipi:null,tapu_durumu:'Müstakil Tapulu',kimden:'Emlak Ofisinden',gabari:null,kaks_emsal:null};
const mapKeys=new Map(cells.map((r,i)=>[r[0]+'_'+r[1],i]));
function cell(i){return {...standard,...Object.fromEntries(gridKeys.map((k,j)=>[k,cells[i][j]])),estimate:dataset.prices[i]}}
function predict(r){
 const tree=dataset.tree;
 const features=tree.names.map(k=>{
  if(k==='missingindicator_kaks_emsal')return +(r.kaks_emsal==null);
  if(k==='kaks_emsal')return Math.fround(r.kaks_emsal??tree.med);
  for(const s of ['imar_durumu','arsa_tipi','tapu_durumu','kimden','gabari'])if(k.startsWith(s+'_'))return +(k===s+'_'+(r[s]??'Missing'));
  return Math.fround(r[k])
 });
 let p=Math.fround(tree.base);
 for(let t of tree.trees){while(Array.isArray(t))t=features[t[0]]<Math.fround(t[1])?t[2]:t[3]; p=Math.fround(p+Math.fround(t))}
 return Math.max(0,p)
}
function switchTab(i){
 tab=i;all('nav button').forEach((b,n)=>b.classList.toggle('on',n===i));
 all('main>section').forEach((s,n)=>s.hidden=i!==n);
 el('filters').hidden=i===2;document.querySelector('main').scrollTop=0;
 if(i===0)resize();else if(i===1)table();
}
all('nav button').forEach((b,i)=>b.onclick=()=>switchTab(i));
function filter(){
 const v=k=>el(k).value,q=clean(v('query').trim());
 shown=dataset.rows.filter(r=>(!q||clean(r.name).includes(q))&&(!v('zoning')||(r.imar_durumu||'missing')===v('zoning'))&&
 (!v('price')||[2000,5000,10000,Infinity].findIndex(t=>r.estimate<t)===Number(v('price')))&&
 (!v('budget')||r.alan_m2*r.unit_tl_m2<=+v('budget')+.001)&&r.alan_m2>=+v('areaMin')&&(!v('deal')||group(r)===v('deal'))).sort((a,b)=>gap(a)-gap(b));
 el('count').textContent=shown.length+' / '+dataset.rows.length+' listings';
 if(picked?.unit_tl_m2&&!shown.includes(picked)||!picked)select(shown[0]||null);
 if(tab===1)table();legend();draw()
}
all('#filters input,#filters select').forEach(e=>e.oninput=filter);
el('reset').onclick=()=>{all('#filters input,#filters select').forEach(e=>e.value='');filter()};
function table(){
 el('rows').innerHTML=shown.map((r,i)=>'<tr data-i="'+i+'"><td><b>'+safe(r.name)+'</b></td><td>'+safe(r.imar_durumu||r.arsa_tipi||'—')+'</td><td>'+fmt(r.alan_m2)+' m²</td><td>'+tl(r.unit_tl_m2*r.alan_m2)+'</td><td>'+tl(r.estimate)+'</td><td>'+badge(r)+'</td><td><button class="light">View ↗</button></td></tr>').join('')||'<tr><td colspan="7">No matches. Reset filters to see all listings.</td></tr>';
 all('#rows tr[data-i]').forEach(tr=>tr.onclick=()=>{let r=shown[tr.dataset.i];switchTab(0);cx=r.x;cy=r.y;zoom=2.5;select(r);document.querySelector('main').scrollTop=0;window.scrollTo(0,0)})
}
function select(r){
 epoch++;picked=r;el('result').hidden=true;
 el('scenario').hidden=!r;el('access').innerHTML='';
 if(!r){el('detail').innerHTML='<h2>No matches</h2><p>Reset filters or click the grid.</p>';draw();return}
 const listing=r.unit_tl_m2!=null;
 el('detail').innerHTML='<div class="eyebrow">'+(listing?'SELECTED LISTING':'LOCATION SCENARIO')+'</div><h2>'+safe(r.name)+'</h2><p>'+fmt(r.alan_m2)+' m² &nbsp; · &nbsp; '+safe(r.imar_durumu||r.arsa_tipi||'Unreported')+' &nbsp; · &nbsp; '+safe(r.tapu_durumu||'Title unknown')+'</p>'+
 (r.flag?'<p>Approximate map centre. Verify the location.</p>':'')+
 '<div class="hero"><p>'+(listing?'Spatial validation estimate':'Model estimate')+'</p><strong>'+fmt(r.estimate)+' <small>TL/m²</small></strong><p>'+tl(r.estimate*r.alan_m2)+' estimated total</p></div>'+
 (listing?line('Asking price',tl(r.unit_tl_m2*r.alan_m2))+line('Ask vs. estimate',badge(r)):'')+
 (!listing?line('Price index',fmt(100*r.estimate/dataset.median)+' · median 100'):'');
 el('area').value=r.alan_m2;el('zone').value=r.imar_durumu||'';el('far').value=r.kaks_emsal??'';el('park').value='';el('asking').value=listing?Math.round(r.unit_tl_m2*r.alan_m2):'';
 el('access').innerHTML=line('WGS 84',r.latitude.toFixed(5)+', '+r.longitude.toFixed(5))+['road','park','transport','school','hospital','center'].map(k=>line(({road:'Main road',park:'Park',transport:'Transit',school:'School',hospital:'Hospital',center:'Ankara centre'})[k],fmt(r['dist_'+k])+' m')).join('')+line('Zoning',safe(r.imar_durumu||'Unreported'))+line('Height limit',safe(r.gabari||'Unknown'));
 document.querySelector('aside').scrollTop=0;draw()
}
el('restore').onclick=()=>select(picked);
el('scenario').oninput=()=>{epoch++;el('result').hidden=true};
el('scenario').onsubmit=e=>{
 e.preventDefault();let r={...picked,alan_m2:+el('area').value,imar_durumu:el('zone').value||null,kaks_emsal:el('far').value===''?null:+el('far').value};
 if(r.imar_durumu)r.arsa_tipi=null;
 if(el('park').value!=='')r.dist_park=Math.min(r.dist_park,+el('park').value);
 const p=predict(r),old=predict(picked),ask=+el('asking').value;
 const box=el('result');box.hidden=false;
 box.innerHTML=line('Scenario',tl(p)+'/m²')+line('Total',tl(p*r.alan_m2))+line('Change per m²',(p>=old?'+':'')+tl(p-old))+
 (ask&&p>0?line('Ask vs. scenario',badge({estimate:p,unit_tl_m2:ask/r.alan_m2})):'')+
 '<p>Compared with the full model baseline of '+tl(old)+'/m². The listing card uses a separate held-out estimate. A new park can only shorten the distance.</p>';
 if(!p)box.innerHTML='<p>Estimate below the valid price range. Try different parameters.</p>';
 box.scrollIntoView({block:'nearest'})
};
const canvas=document.querySelector('canvas'),ctx=canvas.getContext('2d'),relief=new Image();
const satellite=new Image(), credit=document.querySelector('.mapcredit'), defaultCredit=credit.textContent;
let showDots=true,showLabels=true;
satellite.onload=draw;
satellite.onerror=()=>{if(mode===3)notice('Satellite file missing. Copy sentinel2_2026.webp into the web folder.')};
let w=0,h=0,zoom=1.45,cx=483800,cy=4389800,scale=1;
const px=x=>w/2+(x-cx)*scale,py=y=>h/2-(y-cy)*scale;
const colors=['#237375','#56ac99','#acd6a6','#f2db87','#f29b60','#d05b42','#8b3945'];
const indexColors=['#364366','#567b99','#96bfd3','#e5dfbe','#d6aa63','#ca7643','#a44026'];
const palette=(p)=>(mode===1?indexColors:colors)[[.55,.75,1,1.5,2.5,5,Infinity].findIndex(v=>p/dataset.median<v)];
const path=new Path2D();
roads.forEach(a=>a.forEach(([x,y],i)=>i?path.lineTo(x,y):path.moveTo(x,y)));
function resize(){w=canvas.clientWidth;h=canvas.clientHeight;if(!w||!h)return;const d=Math.min(2,window.devicePixelRatio||1);canvas.width=w*d;canvas.height=h*d;ctx.setTransform(d,0,0,d,0,0);draw()}
function draw(){
 if(tab||!w||!h)return;scale=Math.min(w/44800,h/61500)*zoom;
 ctx.fillStyle=mode===3?'#dce5df':'#e8ece4';ctx.fillRect(0,0,w,h);
 if(mode===3){
  // GeoTIFF bounds, in metres, WGS 84 / UTM zone 36N.
  if(satellite.naturalWidth)ctx.drawImage(satellite,px(461560),py(4418070),45070*scale,68580*scale);
  else{ctx.fillStyle='#183d38';ctx.fillText(satellite.complete?'Satellite file unavailable':'Loading Sentinel-2…',w/2,h/2)}
 }else if(relief.naturalWidth)ctx.drawImage(relief,px(461550),py(4418070),45090*scale,68580*scale);
 const size=300*scale;
 if(mode<2){
 ctx.globalAlpha=.77;
 for(let i=0;i<cells.length;i++){
  const x=px(cells[i][0]),y=py(cells[i][1]);if(x< -size||x>w+size||y< -size||y>h+size)continue;
  ctx.fillStyle=palette(dataset.prices[i]);let a=Math.round(x-size/2),b=Math.round(y-size/2);
  ctx.fillRect(a,b,Math.round(x+size/2)-a,Math.round(y+size/2)-b)
 }
 ctx.globalAlpha=1}
 if(mode!==3){ctx.save();ctx.translate(px(0),py(0));ctx.scale(scale,-scale);ctx.lineJoin='round';
 ctx.strokeStyle='#454c4675';ctx.lineWidth=2.4/scale;ctx.stroke(path);ctx.strokeStyle='#fffff0';ctx.lineWidth=1.35/scale;ctx.stroke(path);ctx.restore()}
 const radius=Math.min(7,2.6+zoom*.85);
 if(mode!==3||showDots)for(const r of shown){ctx.beginPath();ctx.arc(px(r.x),py(r.y),radius,0,2*Math.PI);ctx.fillStyle=mode===2?palette(r.estimate):mode===3?'#00e2d2':'#123e43';ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=1.2;ctx.stroke()}
 const taken=[];ctx.font='600 12px Segoe UI,Arial';ctx.lineJoin='round';ctx.textAlign='center';
 if(mode!==3||showLabels)for(const [name,x,y] of labels){let a=px(x),b=py(y)-13;
 if(a<42||a>w-40||b<60||b>h-25||taken.some(([x,y])=>Math.abs(x-a)<112&&Math.abs(y-b)<38))continue;
 taken.push([a,b]);ctx.strokeStyle='#fffffff0';ctx.lineWidth=3.6;ctx.strokeText(name,a,b);ctx.fillStyle='#243d40';ctx.fillText(name,a,b)}
 if(picked&&(mode!==3||showDots)){let a=px(picked.x),b=py(picked.y);
 ctx.beginPath();ctx.arc(a,b,13,0,Math.PI*2);ctx.strokeStyle='#163938';ctx.lineWidth=3;ctx.stroke();ctx.fillStyle='white';ctx.fill();ctx.beginPath();ctx.arc(a,b,8,0,Math.PI*2);ctx.fillStyle='#007466';ctx.fill();
 ctx.fillStyle='#102f33';ctx.font='bold 12px Segoe UI,Arial';let text=mode===1&&!picked.unit_tl_m2?'Index '+fmt(100*picked.estimate/dataset.median):tl(picked.estimate)+'/m²';let width=ctx.measureText(text).width+18;
 ctx.beginPath();ctx.roundRect(a-width/2,b-47,width,25,5);ctx.fill();ctx.fillStyle='white';ctx.fillText(text,a,b-30)}
 const metres=[50000,20000,10000,5000,2000,1000,500,200,100].find(v=>v*scale<95)||100;
 el('scale').style.width=metres*scale+'px';el('scale').textContent=metres>=1000?metres/1000+' km':metres+' m';
}
function legend(){
 el('map').classList.toggle('satellite',mode===3);
 credit.textContent=mode===3?'Contains modified Copernicus Sentinel data (2026) · Google Earth Engine':defaultCredit;
 if(mode===3){
  el('legend').innerHTML='<div class="sathead"><b>Sentinel-2 RGB</b><span>10 m</span></div><div class="satmeta">16 Sep – 25 Nov 2026<br>Median of 30 images · B4 / B3 / B2</div><div class="spread legendNote"><label><input id="satDots" type="checkbox">'+shown.length+' listings</label><label><input type="checkbox" id="satLabels">Labels</label></div>';
  el('satDots').checked=showDots;el('satLabels').checked=showLabels;
  el('satDots').onchange=e=>{showDots=e.target.checked;draw()};
  el('satLabels').onchange=e=>{showLabels=e.target.checked;draw()};
  return
 }
 let index=mode===1,ref=dataset.median;
 el('legend').innerHTML='<b>'+(index?'Price index · median 100':mode===2?'Listing estimates · TL/m²':'Tarla scenario · TL/m²')+'</b><div class="colors">'+(index?indexColors:colors).map(c=>'<i style="background:'+c+'"></i>').join('')+'</div><div class="spread">'+(index?'<span>&lt;55</span><span>100</span><span>500+</span>':'<span>&lt;'+fmt(ref*.55)+'</span><span>'+fmt(ref)+'</span><span>'+fmt(ref*5)+'+</span>')+'</div><div class="legendNote"><span class="dot"></span>'+shown.length+' listings '+(mode<2?' · 300 m grid':' · held-out')+'</div>'
}
function setmode(i){mode=i;if(i===3&&!satellite.getAttribute('src')){satellite.src='sentinel2_2026.webp';}all('.toggle button').forEach((b,n)=>b.classList.toggle('active',n===i));legend();draw()}
all('.toggle button').forEach((b,i)=>b.onclick=()=>setmode(i));
function adjust(f,a=w/2,b=h/2){let prev=zoom;zoom=Math.max(.65,Math.min(24,zoom*f));cx+=(a-w/2)*(1-prev/zoom)/scale;cy-=(b-h/2)*(1-prev/zoom)/scale;draw()}
el('plus').onclick=()=>adjust(1.5);el('minus').onclick=()=>adjust(1/1.5);
el('home').onclick=()=>{zoom=1;cx=484000;cy=4381000;draw()};
const xy=e=>{const box=canvas.getBoundingClientRect();return [e.clientX-box.left,e.clientY-box.top]};
canvas.onwheel=e=>{e.preventDefault();adjust(e.deltaY<0?1.2:1/1.2,...xy(e))};
let drag=null,timer;
function hit(a,b){
 let r=null,lim=100;
 if(mode!==3||showDots)for(const s of shown){const d=(px(s.x)-a)**2+(py(s.y)-b)**2;if(d<lim){lim=d;r=s}}
 const x=cx+(a-w/2)/scale,y=cy-(b-h/2)/scale;
 const i=mapKeys.get((Math.round(x/300)*300)+'_'+(Math.round((y-120)/300)*300+120));
 return {r,x,y,i}
}
function notice(t){clearTimeout(timer);el('notice').hidden=false;el('notice').textContent=t;timer=setTimeout(()=>el('notice').hidden=true,3600)}
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[...xy(e),cx,cy];el('tip').hidden=true};
canvas.onpointermove=e=>{
 let [a,b]=xy(e);if(drag){cx=drag[2]-(a-drag[0])/scale;cy=drag[3]+(b-drag[1])/scale;draw();return}
 let {r,i}=hit(a,b);const tip=el('tip');tip.hidden=!r&&i===undefined;if(tip.hidden)return;
 let p=r?r.estimate:dataset.prices[i];tip.textContent=(r?r.name+' · ':'Grid · ')+(mode===1&&!r?'Index '+fmt(100*p/dataset.median):tl(p)+'/m²');
 tip.style.left=Math.min(w-195,a+12)+'px';tip.style.top=Math.max(5,b-44)+'px'
};
canvas.onpointerleave=()=>el('tip').hidden=true;
canvas.onpointercancel=()=>drag=null;
canvas.onpointerup=async e=>{
 const [a,b]=xy(e);if(!drag)return;const moved=Math.hypot(a-drag[0],b-drag[1]);drag=null;if(moved>5)return;
 const {r,i,x,y}=hit(a,b);if(r){select(r);return}
 if(i===undefined){notice(mode===3?'Outside the valuation grid. Select a point closer to a listing.':'Outside coverage. Choose a coloured grid cell or a listing.');return}
 select(cell(i));const saved=epoch;
 if(api){
  try{const response=await fetch('/api/point?x='+x+'&y='+y);const data=await response.json();if(epoch!==saved)return;
    if(!response.ok)throw Error(data.detail);
    const item={...standard,...data,name:'Selected location'};item.estimate=predict(item);select(item)
  }catch(err){if(saved===epoch)notice('Using the nearest grid centre. '+err.message)}
 }
};
relief.onload=draw;relief.src='relief.webp';new ResizeObserver(resize).observe(el('map'));
function download(filename,rows){
 const csv=rows.map(row=>row.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
el('export').onclick=()=>download('listings_'+dataset.version+'.csv',[['name','latitude','longitude','area_m2','zoning','land_type','asking_TL_m2','estimate_TL_m2','ask_difference_pct','class','approximate','version'],...shown.map(r=>[r.name,r.latitude,r.longitude,r.alan_m2,r.imar_durumu,r.arsa_tipi,r.unit_tl_m2,r.estimate,gap(r).toFixed(2),group(r),r.flag,dataset.version])]);
el('gridExport').onclick=()=>download('grid_'+dataset.version+'.csv',[['latitude','longitude','price_TL_m2','index','version'],...cells.map((r,i)=>[r[3],r[2],dataset.prices[i],100*dataset.prices[i]/dataset.median,dataset.version])]);
function lab(){
 const s=dataset.stats;
 el('stats').innerHTML=[['Model version',dataset.version,dataset.date],['Pooled R²',s.r2.toFixed(3),'Spatial validation'],['RMSE',tl(s.rmse)+'/m²','Held-out predictions'],['Median absolute error (%)',s.medape.toFixed(1)+'%',dataset.rows.length+' listings']].map(([a,b,c])=>'<article>'+a+'<b class="big">'+b+'</b>'+c+'</article>').join('');
 el('compare').innerHTML=line('Original R² / RMSE',base.stats.r2.toFixed(3)+' / '+fmt(base.stats.rmse))+
 (dataset!==base?line('Updated R² / RMSE',s.r2.toFixed(3)+' / '+fmt(s.rmse))+'<p>Scores use different samples and possibly different folds.</p>':'')+line('Grid median',tl(dataset.median)+'/m²');
}
async function upload(fit){
 const file=el('file').files[0];if(!file){el('status').textContent='Select a file first.';return}
 el('check').disabled=el('fit').disabled=el('file').disabled=true;
 el('status').textContent=fit?'Fitting five folds and updating the grid…':'Checking columns, coordinates and features…';
 try{
 const req=await fetch('/api/import?fit='+fit,{method:'POST',body:file,headers:{'X-Study':'golbasi'}});
 if(!req.ok){let error=await req.json().catch(()=>({}));throw Error(error.detail||'Update failed. Check the file and server.')}
 const response=await req.json();
 if(!fit){el('status').textContent=response.count+' valid '+(response.count===1?'row':'rows')+'. Ready to retrain.';el('fit').disabled=false}
 else{
  dataset=response;el('reset').click();select(dataset.rows.at(-1));legend();lab();el('status').textContent='Updated. Open Explore for the new map. Export results before refreshing.';
 }
 }catch(e){el('status').textContent=e.message}
 finally{el('file').disabled=el('check').disabled=false}
}
el('file').onchange=()=>{el('fit').disabled=true;el('status').textContent=''};
el('check').onclick=()=>upload(false);el('fit').onclick=()=>upload(true);
if(!api){el('file').disabled=el('check').disabled=true;el('status').textContent='For uploads and retraining, run Start_Windows.bat and use the page it opens.'}
resize();filter();select(picked);legend();lab();
