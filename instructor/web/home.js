'use strict';
const $=id=>document.getElementById(id);
const en=localStorage.getItem('lang')==='en', t=(ru,english)=>en?english:ru;
document.documentElement.lang=t('ru','en');
if(en)document.querySelectorAll('[data-en]').forEach(el=>el.textContent=el.dataset.en);
$('lang').textContent=t('EN','RU');
$('lang').onclick=()=>{localStorage.setItem('lang',t('en','ru')); location.reload()};
$('guide').onclick=()=>$('spec').showModal();
$('close').onclick=()=>$('spec').close();
const node=(tag,text,cl='')=>{const e=document.createElement(tag); e.className=cl; e.textContent=text;return e};
for(const v of ['.......','....p..','..y.y..','..ppyp.','.yypypy','pypyppy'].join(''))$('board').append(node('i','',v==='.'?'':v));
const pct=x=>(x*100).toFixed(1).replace('.',t(',','.'))+'%';
const isNano=row=>row.num_rows>=50&&row.num_rows<500;
function badge(row){
  const el=node('span','Nano','nanoTag');
  el.title=t('Примеров в файле — ','Examples in file · ')+row.num_rows;
  el.setAttribute('aria-label','Nano · '+row.num_rows);
  return el;
}
function showLeaderboard(data){
  const series=data.rows;
  const nanos=new Map((data.nano_rows||[]).map(row=>[row.team,row]));
  $('target').textContent=pct(data.challenge_target??0.8223);
  $('previous').textContent=pct(data.target);
  $('nanoTarget').textContent=pct(data.nano_target??0.7533);
  $('empty').hidden=!!series.length;
  $('results').hidden=!series.length;
  $('emptyTitle').textContent=t('Пока нет результатов','No scores yet');
  $('emptyText').textContent=t('Здесь появятся лучшие результаты команд после проверки.','The first score will appear after evaluation.');
  $('honors').hidden=!series.some(team=>team.score>data.target);
  const rows=[];
  series.forEach((team,i)=>{
    const tr=document.createElement('tr'),score=node('td',''),name=node('td',team.team);
    if(team.score>data.target){
      const check=node('span','✓','medal');
      check.title=t('Побили первый рекорд','Beat the first target');
      name.append(check);
    }
    if(isNano(team))score.append(badge(team));
    score.append(node('strong',pct(team.score)));
    tr.append(node('td',i+1),name,node('td',team.num_rows,'extra'),node('td',team.submissions,'extra'),score);
    rows.push(tr);
    const nano=nanos.get(team.team);
    if(nano&&!isNano(team)){
      tr.className='hasNano';
      const sub=node('tr','','nanoLine'),label=node('td','');
      label.append(badge(nano));
      label.setAttribute('aria-label',team.team+' · Nano');
      sub.append(node('td',''),label,node('td',nano.num_rows,'extra'),node('td',nano.submissions,'extra'),node('td',pct(nano.score)));
      rows.push(sub);
    }
  });
  $('rows').replaceChildren(...rows);
  $('count').textContent=t('Активных — ','Active · ')+data.pending_count;
  const jobs=data.queue.map(j=>{
    const div=node('div','','job');
    const states={running:t('Проверяем','Evaluating'),queued:t('В очереди','Queued'),error:t('Ошибка','Failed'),done:pct(j.score)};
    div.append(node('span','#'+j.job_id,'muted'),node('span',j.team));
    if(isNano(j))div.append(badge(j));
    div.append(node('span',states[j.status],j.status));
    return div;
  });
  if(!jobs.length)jobs.push(node('p',t('Очередь пока пуста.','The queue is empty.'),'muted'));
  $('jobs').replaceChildren(...jobs);
}
let ticket=0;
async function refresh(){
  const serial=++ticket;
  try{
    const r=await fetch('/api/leaderboard',{signal:AbortSignal.timeout(7000)});
    if(!r.ok)throw Error();
    const data=await r.json();
    if(serial!==ticket)return;
    $('live').textContent=t('В эфире','Live');
    $('live').style.color='';
    showLeaderboard(data);
  }catch{
    $('live').textContent=t('Переподключение','Reconnecting');
    $('live').style.color='var(--gold)';
    $('live').title=$('live').textContent;
  }
}
const f=$('files'), form=$('submit'),promptLabel=$('filenames').textContent;
f.onchange=()=>{$('filenames').textContent=Array.from(f.files,x=>x.name).join(', ')||promptLabel};
f.ondragenter=()=>$('zone').classList.add('drag');
f.ondrop=f.ondragleave=()=>$('zone').classList.remove('drag');
const say=(s,cl='error')=>$('notice').append(node('p',s,cl));
form.onsubmit=async e=>{
  e.preventDefault();
  if($('send').disabled)return;
  $('notice').replaceChildren();
  const files=[...f.files];
  if(!files.length||files.length>3||files.some(x=>x.size>524288||!x.name.toLowerCase().endsWith('.npz')))
    return say(t('Загружайте не более трёх файлов .npz одновременно, по 512 КБ каждый. Число попыток не ограничено.','Queue up to 3 .npz files at a time, 512 KB each. Attempts are unlimited.'));
  const data=new FormData(form);
  $('send').disabled=true;
  let ok=0;
  try{
    for(const file of files){
      data.set('file',file);
      try{
        const res=await fetch('/api/submit',{method:'POST',body:data,signal:AbortSignal.timeout(30000)});
        const msg=await res.json();
        if(!res.ok){
          const error=t(({403:'Имя занято. Введите исходный пароль или выберите другое имя.',409:'Такой датасет или его отражение уже есть у вашей команды.',429:'Попробуйте ещё раз чуть позже.'})[res.status],null);
          say(file.name+' · '+(error||msg.detail||t('Ошибка файла','File error')));continue
        }
        ok++;
        say('#'+msg.job_id+(isNano(msg)?' · Nano':'')+' · '+file.name+t(' в очереди. Уникальных позиций — ',' queued. Unique boards · ')+msg.num_unique,'ok');
      }catch{say(t('Связь прервалась. Проверьте очередь перед повтором.','Connection lost. Check the queue before retrying.'))}
    }
    if(ok===files.length){f.value='';f.onchange()}
  }finally{$('send').disabled=false;refresh()}
};
async function poll(){if(!document.hidden)await refresh();setTimeout(poll,3000)}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
poll();

// Team-only history. No filename, code or lookup is stored by this page.
(()=>{
const icon=(path)=>'<svg aria-hidden="true" viewBox="0 0 24 24">'+path+'</svg>';
const lock=icon('<rect x="5" y="10" width="14" height="11" rx="2.5"/><path d="M8 10V7a4 4 0 1 1 8 0v3M12 14v3"/>');
const cup=icon('<path d="M6 4h12v4c0 6-3 8-6 8s-6-2-6-8ZM6 6H2c0 4 1 7 5 7M18 6h4c0 4-1 7-5 7M12 16v4m-4 1h8"/>');
const doc=icon('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8ZM14 2v6h6m-12 5h8m-8 4h5"/>');
const arrows=icon('<path d="M7 20V4L3 8m4-4 4 4M17 4v16l4-4m-4 4-4-4"/>');
const check=icon('<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>');
const modal=$('mine'), auth=$('authBlock'), input=$('historyFile');
const privacy=t('Имена файлов видны только вашей команде','Only your team can see filenames');
const rowsRU=new Intl.PluralRules('ru');
$('myOpen').insertAdjacentHTML('afterbegin',lock);
document.querySelector('.teamLock').innerHTML=lock;
let jobs=[], bestId=null, byScore=false, found=null, request=null, timer=null;
const aliases=new Map();
const result=j=>j.status==='done'&&j.score!==null
  ? (100*j.score).toFixed(2).replace('.',t(',','.'))+'%'
  : ({queued:t('В очереди','Queued'),running:t('Проверяем','Evaluating'),error:t('Ошибка','Failed')})[j.status];
function contents(el,j,best){
  const info=node('div','','fileinfo');
  if(best){
    const head=node('div',t('Лучшая попытка','Best submission'),'topLabel');
    head.insertAdjacentHTML('afterbegin',cup);
    info.append(head);
  }else{
    const thumb=node('span','','document');
    thumb.innerHTML=found===j.job_id?check:doc;
    el.append(thumb);
  }
  const filename=j.filename||aliases.get(j.job_id);
  const title=node('span',filename||t('Имя файла не сохранено','Filename not recorded'),'filename'+(filename?'':' missing'));
  if(!j.filename&&filename)title.title=t('Имя файла, выбранного для сверки','Name of the file selected for comparison');
  const unit=t(({one:' строка',few:' строки',many:' строк'})[rowsRU.select(j.num_rows)],' rows');
  const meta=node('div','#'+j.job_id+' · '+j.time+' · '+j.num_rows.toLocaleString(t('ru-RU','en-US'))+unit,'filemeta');
  if(isNano(j))meta.append(badge(j));
  info.append(title,meta);
  el.append(info,j.status==='done'?node('strong',result(j)):node('span',result(j),'muted '+j.status));
  el.classList.toggle('recognized',found===j.job_id);
}
function draw(){
  const winner=jobs.find(j=>j.job_id===bestId);
  $('winner').replaceChildren();
  $('winner').hidden=!winner;
  if(winner)contents($('winner'),winner,true);
  const list=jobs.filter(j=>j!==winner);
  if(byScore)list.sort((a,b)=>(b.score??-1)-(a.score??-1)||b.job_id-a.job_id);
  $('otherTitle').textContent=winner?t('Другие отправки','Other submissions'):t('Отправки','Submissions');
  $('otherTitle').parentElement.hidden=!list.length;
  $('sort').hidden=list.length<2;
  $('sort').textContent=byScore?t('По баллу','By score'):t('Сначала новые','Newest first');
  $('sort').insertAdjacentHTML('afterbegin',arrows);
  $('sort').title=byScore?t('Сначала новые','Newest first'):t('По баллу','By score');
  $('older').replaceChildren(...list.map(j=>{
    const el=node('div','','submission');
    contents(el,j,false);
    return el;
  }));
  if(!jobs.length)$('older').append(node('p',t('Пока нет отправок.','No submissions yet.'),'muted'));
  $('compareBox').hidden=!jobs.length;
}
function message(text,kind,filename=''){
  const box=$('matched'), body=node('div','');
  box.hidden=false;box.className=kind;
  if(filename)body.append(node('b',filename),document.createElement('br'));
  body.append(node('span',text));
  const clear=node('button','✕');
  clear.setAttribute('aria-label',t('Скрыть','Hide'));
  clear.onclick=()=>{box.hidden=true;$('matchFile').focus()};
  box.replaceChildren(body,clear);
  modal.scrollTop=modal.scrollHeight;
}
function showMatch(name,match){
  const item=jobs.find(j=>j.job_id===match.job_id);
  found=item?.job_id??null;
  if(item&&!item.filename)aliases.set(found,name);
  draw();
  if(item){
    const caption=found===bestId?t('Совпадает с лучшей попыткой','Matches your best submission'):t('Совпадает с попыткой','Matches submission');
    message(caption+' #'+found+' · '+result(item),'',name);
  }else{
    message(match.same_examples
      ?t('Те же примеры, но порядок строк или ориентация досок отличаются. Точного совпадения нет.','Same examples in another order or orientation. No exact match.')
      :t('Среди ваших отправок совпадений нет.','No match among your submissions.'),'failed',name);
  }
}
function clearPrivate(){
  if(request)request.abort();
  request=null;clearTimeout(timer);timer=null;
  jobs=[];bestId=null;found=null;byScore=false;aliases.clear();
  auth.reset();$('historyCode').value='';$('historyTeam').value='';input.value='';
  auth.hidden=false;$('teamHistory').hidden=true;
  $('login').disabled=false;$('matchFile').disabled=false;
  $('privacy').textContent=privacy;
  $('historyError').textContent='';
  for(const id of ['winner','older','matched'])$(id).replaceChildren();
  $('matched').hidden=true;
}
function failText(status){
  if(status===403||status===400)return t('Проверьте имя и пароль команды.','Check the team name and passphrase.');
  if(status===413||status===422)return t('Выберите корректный .npz до 512 КБ.','Choose a valid .npz up to 512 KB.');
  if(status===429)return t('Слишком много запросов. Попробуйте через минуту.','Too many requests. Try again in a minute.');
  return t('Не удалось получить историю. Повторите попытку.','Could not load history. Please try again.');
}
async function loadHistory(file=null,auto=false){
  if(request||!modal.open)return;
  if(file&&(file.size>524288||!file.name.toLowerCase().endsWith('.npz'))){
    message(failText(422),'failed',file.name);return;
  }
  clearTimeout(timer);
  const current=new AbortController();
  request=current;
  const timeout=setTimeout(()=>current.abort(),20000);
  $('historyError').textContent='';$('login').disabled=true;$('matchFile').disabled=true;
  const data=new FormData(auth);
  if(file){
    data.set('file',file);
    message(t('Сверяем данные…','Comparing…'),'pending',file.name);
  }
  try{
    const res=await fetch('/api/my-submissions',{method:'POST',body:data,signal:current.signal,cache:'no-store'});
    if(!res.ok)throw new Error('history',{cause:res.status});
    const payload=await res.json();
    if(request!==current||!modal.open)return;
    jobs=payload.jobs;bestId=payload.best_job;
    $('privacy').textContent=payload.team+' · '+privacy;
    auth.hidden=true;$('teamHistory').hidden=false;
    if(file)showMatch(file.name,payload.match);
    else{
      draw();
      if(!auto){$('myHeading').focus({preventScroll:true});modal.scrollTop=0;}
    }
    if(jobs.some(j=>['queued','running'].includes(j.status))){
      timer=setTimeout(()=>loadHistory(null,true),4500);
    }
  }catch(e){
    if(request!==current||!modal.open)return;
    if(auth.hidden&&e.cause!==403)message(failText(e.cause),'failed',file?.name);
    else{
      $('teamHistory').hidden=true;auth.hidden=false;
      $('historyError').textContent=failText(e.cause);
      $('historyCode').value='';$('historyCode').focus();
    }
  }finally{
    clearTimeout(timeout);
    if(request===current){
      request=null;$('login').disabled=false;$('matchFile').disabled=false;
    }
  }
}
$('sort').onclick=()=>{byScore=!byScore;draw();$('older').scrollTop=0};
$('myOpen').onclick=()=>{
  clearPrivate();
  $('historyTeam').value=$('name').value.trim();
  modal.showModal();
  ($('historyTeam').value?$('historyCode'):$('historyTeam')).focus();
};
function closeMine(){
  clearPrivate();
  if(modal.open)modal.close();
}
$('dismiss').onclick=closeMine;
modal.addEventListener('cancel',clearPrivate);
window.addEventListener('pagehide',closeMine);
auth.onsubmit=event=>{event.preventDefault();loadHistory()};
$('matchFile').onclick=()=>input.click();
input.onchange=()=>{
  const file=input.files[0];
  input.value='';
  if(file)loadHistory(file);
};

})();
