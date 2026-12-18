'use strict';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=x=>Number(x).toLocaleString('zh-CN');
const selected=new Set();
let state=null, current=null, info=null, loading=false, currentTicket=0, toastId, retry, lastMs=0;
const viewtime=s=>s.replace('T',' ');
const timeNow=()=>new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,16);
const toast=m=>{clearTimeout(toastId);$('toast').textContent=m;$('toast').hidden=false;toastId=setTimeout(()=>$('toast').hidden=true,4200)};
const api=async(path,payload)=>{
 const rsp=await fetch('/api/'+path,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
 const data=await rsp.json();if(!rsp.ok)throw new Error(data.error||'操作未完成');return data;
};
function error(e,again){$('error').hidden=false;$('error').firstElementChild.textContent=e.message||'本地服务不可达，请检查启动窗口';retry=again}
$('error').lastElementChild.onclick=()=>{$('error').hidden=true;retry?.()};
for(const e of document.querySelectorAll('.close'))e.onclick=()=>e.closest('dialog').close();
async function status(){
 info=await api('info');const d=info.data;
 const mode=info.model?'Chinese-CLIP · 图文融合':'中文描述检索';
 $('mode').textContent=mode+'  /  '+fmt(info.total)+' 张  ·  '+(info.loaded===d.eligible?'索引就绪':'图像索引 '+fmt(info.loaded)+' / '+fmt(d.eligible));
 const cam=$('cam').value;
 $('cam').innerHTML='<option value="">全部点位</option>'+info.cams.map(c=>'<option>'+esc(c)+'</option>').join('');
 $('cam').value=cam;
 const metrics=[['描述覆盖 ID',d.total],['本地可配对',d.paired],['许可待核实，已排除',d.unlicensed],['有效公开图',d.eligible],['可检索中文描述',d.descriptions],['本机新增',info.added]];
 $('details').innerHTML='<div class="metrics">'+metrics.map(([s,v])=>'<div><b>'+fmt(v)+'</b>'+s+'</div>').join('')+'</div>'+
 '<div class="pass">'+esc(d.encoder)+' · 加载 '+d.model_ms+' ms<br>服务初始化 '+info.boot+' ms · 公开图库已编码 '+fmt(info.loaded)+' / '+fmt(d.eligible)+' 张'+(info.indexing?' · 用时 '+Math.round(info.elapsed/1000)+' 秒':'')+'</div>'+
 '<p>完整中文描述中有 '+fmt(d.unpaired)+' 个 ID 缺少本机原图。已配对清单中的重复 '+d.duplicate+'，缺文件 '+d.missing+'，无描述 '+d.no_caption+'，编号错配 '+d.mismatch+'，风险词排除 '+d.risk+'。</p>'+
 '<p>公开图来自 COCO-CN。时间与点位均为模拟字段。包含限制商业使用、禁止演绎或相同方式共享等许可，逐图查看并遵守。仅在本机私下复核，禁止外传。</p>'+
 '<p>不识别身份，不自动定性或处置。未完成编码的图片先按公开中文描述检索，检索仅提供候选。</p>'+(info.issue?'<div class="notice">'+esc(info.issue)+'</div>':'');
 $('caption').required=!info.model;
 $('caption').placeholder=info.model?'可选 · 留空时仅依靠本地视觉编码':'当前仅有描述检索，请填写中文描述';
 return info;
}
$('stats').onclick=async()=>{try{await status();$('info').showModal()}catch(e){error(e,$('stats').onclick)}};
function params(){return Object.fromEntries(['q','cam','start','end','scope'].map(id=>[id,$(id).value]))}
function selection(){
 $('export').disabled=selected.size===0||loading;$('clearSel').disabled=!selected.size;
 $('export').textContent='导出原图 ('+selected.size+')';
 document.querySelectorAll('.card input').forEach(input=>input.checked=selected.has(input.value))
}
function render(){
 const p=state.filters;
 $('applied').textContent=[p.cam?'点位 · '+p.cam:'',p.start?'起 · '+viewtime(p.start):'',p.end?'止 · '+viewtime(p.end):'',p.scope?'范围 · '+$('scope').selectedOptions[0].textContent:''].filter(Boolean).join('　/　');
 $('heading').textContent=p.q?'检索候选':'浏览图库';
 $('cards').innerHTML=state.items.map((r,i)=>'<article role="button" tabindex="0" class="card" aria-label="查看候选 '+(state.offset+i+1)+'">' +
 '<div class="photo"><img alt="'+esc('候选图 '+r.id)+'" src="/thumb?id='+encodeURIComponent(r.id)+'"><span class="rank">'+String(i+1+state.offset).padStart(2,'0')+
 '</span><input type="checkbox" value="'+esc(r.id)+'" aria-label="选择第 '+(state.offset+i+1)+' 张">'+(!r.sim?'<span class="source">'+esc(r.source)+'</span>':'')+'</div>'+
 '<div class="body"><div class="row"><b>'+esc(r.cam)+'</b><small>'+esc(viewtime(r.stamp).slice(5))+'</small></div><div class="desc" title="'+esc(r.caption)+'">'+
 esc(r.caption||'未附描述 · 本机图像编码')+'</div><div class="note">'+esc(r.review==='待复核'?'':r.review+' · ')+esc(r.terms.length?'线索 · '+r.terms.join(' / '):r.simScore!==null?'视觉相似 · '+r.simScore:r.sim?'模拟字段 · '+r.license:'手动录入')+'</div></div></article>').join('')||
 '<div class="empty"><h2>没有符合当前条件的图片</h2><p>请放宽时段、切换点位或更换简短描述。</p><button id="tryAgain">清除条件并重试</button></div>';
 if(!info.total){
   $('cards').innerHTML='<div class="empty"><h2>导入第一张图片</h2><p>图片和索引只保存在本机。加载模型后，无需填写中文描述。</p><button id="firstImage">选择本机图片</button></div>';
   $('firstImage').onclick=()=>$('add').click();
 }else if($('tryAgain'))$('tryAgain').onclick=()=>{$('clearFilters').click()};
 document.querySelectorAll('.card').forEach((card,i)=>{
   const box=card.querySelector('input');
   box.onclick=e=>e.stopPropagation();
   box.onchange=()=>{box.checked?selected.add(box.value):selected.delete(box.value);selection()};
   card.onclick=()=>preview(state.items[i]);
   card.onkeydown=e=>{if(e.target===card&&['Enter',' '].includes(e.key)){e.preventDefault();card.click()}};
 });
 $('previous').disabled=!state.offset;$('next').disabled=state.offset+20>=state.count;
 $('page').hidden=state.count<=20;$('pageNo').textContent=(state.offset/20+1)+' / '+Math.ceil(state.count/20);
 $('select5').textContent=state.offset?'选本页前五':'选中前五';$('select5').disabled=!state.items.length;
 selection()
}
async function search(offset=0){
 const ticket=++currentTicket,t=performance.now();loading=true;$('error').hidden=true;
 if(offset===0)selected.clear();selection();$('count').textContent='本机检索中…';$('run').disabled=true;
 try{
   const next=await api('search',{...params(),offset});
   if(ticket!==currentTicket)return;
   state=next;
   for(const [key,v] of Object.entries(state.filters))$(key).value=v;
   render();
   await Promise.all(Array.from(document.querySelectorAll('.card img')).slice(0,5).map(img=>img.decode().catch(()=>{throw new Error('缩略图读取失败，请检查原图目录')})));
   await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
   if(ticket!==currentTicket)return;
   lastMs=Math.round(performance.now()-t);
   $('count').textContent='筛选后 '+fmt(state.pool)+' 张 · 显示 '+state.items.length+' 张  /  '+lastMs+' ms';
   $('count').title='文本编码 '+state.model_ms+' ms · 本机查询 '+state.ms+' ms · 总候选 '+state.count+' 张 · 总耗时含前五缩略图与绘制';
 }catch(e){if(ticket===currentTicket){$('count').textContent='检索失败';$('cards').innerHTML='';$('page').hidden=true;$('select5').disabled=true;error(e,()=>search())}}
 finally{if(ticket===currentTicket){loading=false;selection();$('run').disabled=false}}
}
$('query').onsubmit=e=>{e.preventDefault();search()};
for(const id of ['start','end','scope','cam'])$(id).onchange=()=>search();
$('clearq').onclick=()=>{$('q').value='';$('q').focus();search()};
function clearFilters(){for(const id of ['cam','start','end','scope'])$(id).value=''}
$('clearFilters').onclick=()=>{clearFilters();search()};
$('reset').onclick=()=>{clearFilters();$('q').value='';search();toast('已重置查询与选择，保留本机导入和复核记录')};
document.querySelectorAll('.samples button:not(.link)').forEach(btn=>btn.onclick=()=>{clearFilters();$('q').value=btn.textContent;search()});
$('previous').onclick=()=>{search(Math.max(0,state.offset-20));scrollTo(0,0)};
$('next').onclick=()=>{search(state.offset+20);scrollTo(0,0)};
$('select5').onclick=()=>{for(const r of state.items.slice(0,5))selected.add(r.id);selection()};
$('clearSel').onclick=()=>{selected.clear();selection()};
function preview(r){
 current=r;
 $('original').src='/image?id='+encodeURIComponent(r.id);
 $('meta').innerHTML='<h2>候选详情</h2><p>'+esc(r.caption||'本机编码 · 无人工描述')+'</p><dl>'+
 [[r.sim?'模拟点位':'录入点位',r.cam],[r.sim?'模拟时间':'录入时间',viewtime(r.stamp)],['图片 ID',r.id],['来源',r.source],['许可',r.license],['语义相似度',r.simScore??'未使用'],['文字线索',r.terms.join('、')||'无']].map(([a,b])=>'<dt>'+a+'</dt><dd>'+esc(b)+'</dd>').join('')+'</dl>'+
 (r.url?'<details><summary>原始来源与许可地址</summary><p>'+esc(r.url)+'<br>'+esc(r.license_url)+'</p></details>':'');
 verdict(r.review);$('preview').showModal()
}
function verdict(value){
 $('reviewMsg').textContent='当前描述 · '+value+'　仅本机记录';
 document.querySelectorAll('#reviews button').forEach(b=>b.classList.toggle('active',b.textContent===value));
}
document.querySelectorAll('#reviews button').forEach(b=>b.onclick=async()=>{
 try{const item=current;const result=await api('review',{q:state.filters.q,id:item.id,status:b.textContent});item.review=result.status;verdict(result.status);render()}
 catch(e){$('reviewMsg').textContent=e.message+'，请重试'}
});
async function download(ids){
 const q=state.filters.q;
 $('export').disabled=true;$('single').disabled=true;
 try{
 const data=await api('export',{ids,q,confirm:true});
 $('files').innerHTML='<div class="pass">已解压核验 · '+ids.length+' 张原图 SHA-256 一致<br>清单.csv 已读取 · 含模拟字段、来源和复核结果</div><div>'+esc(data.file)+'</div><p>'+esc(data.folder)+'</p><ul>'+
 data.members.map(r=>'<li>'+esc(r.name)+'<code>'+esc(r.sha256)+'</code></li>').join('')+'</ul><p>仅供本机复核，严禁外传或用于身份识别。</p><a class="primary" href="/download/'+encodeURIComponent(data.file)+'" download>另存 ZIP</a>';
 $('result').showModal()
 }catch(e){$('preview').close();error(e,()=>download(ids))}
 finally{$('single').disabled=false;selection()}
}
$('export').onclick=()=>download([...selected]);$('single').onclick=()=>download([current.id]);
$('add').onclick=()=>{$('stamp').value=timeNow();$('uploadMsg').textContent='';$('upload').showModal()};
$('uploadForm').onsubmit=async e=>{
 e.preventDefault();$('save').disabled=true;$('uploadMsg').textContent='本机校验与编码中…';
 try{
   const file=$('file').files[0];if(file.size>12582912)throw new Error('图片不能超过 12 MB');
   const bytes=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(file)});
   const data=await api('upload',{bytes,caption:$('caption').value,stamp:$('stamp').value,cam:$('newcam').value,source:$('source').value,license:$('license').value,agreed:$('agreed').checked});
   $('uploadForm').reset();$('upload').close();await status();clearFilters();$('scope').value='local';$('q').value='';await search();
   toast('已入库 · '+data.item.id+'  /  '+data.ms+' ms')
 }catch(e){$('uploadMsg').textContent=e.message+'，请重试'}
 finally{$('save').disabled=false}
};
async function start(){try{await status();await search();if(info.issue)toast(info.issue)}
 catch(e){error(e,start)}}
start();
setInterval(()=>{if(info&&info.model&&info.loaded<info.data.eligible&&!loading&&!document.querySelector('dialog[open]')&&document.activeElement!==$('cam'))status().catch(()=>{})},8000);
