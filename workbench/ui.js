'use strict'
const $=id=>document.getElementById(id),state=(window.groups||[]).filter(g=>g.entries?.length),live=!!window.ticket
const stage=$('stage'),canvas=$('canvas'),svg=$('ink')
let bi=0,idx=0,prior=false,z=1,dx=0,dy=0,drag=null,mode='',route='',sel=-1,focus=-1,historyPos=[0,0]
let armed=false,gift=false,beforeRef=null
const pair=()=>state[bi]?.entries[idx]
const version=p=>p.reward?(p.armed?'gift':'free'):(p.armed||!p.plain?'new':'plain')
const extension=window.stageTools
const current=()=>extension?.view(pair())||(prior?pair().old:gift?(armed?pair().gift:pair().free):armed||!pair().plain?pair().new:pair().plain)
const types=[
 ['3','MookBigGuy','#ff8a65'],['6','MookArmouredGuy','#f5c54e'],['13','MookGunplacement','#ffe799'],
 ['W','WallOfGuns','#ef95ee'],['D','MookDoor','#65efd5'],['R','Mook [-1]','#b1c9f4'],
 ['H','地狱地面','#ff8a65'],['F','飞行敌人','#80cfff'],['B','小 Boss','#ffd365'],['S','特殊兵种','#b7e48d']]
const hellNames=['地狱犬','亡灵','倒地亡灵','术士','爆裂怪','自爆亡灵','地狱重兵','骨虫','游魂','游魂','捕魂者','装甲重兵','骨虫首领','后排骨虫首领']
const bossNames=['猛犸坦克','武装直升机','Dolf','猛犸直升机','巨型机甲']
const key=o=>o.type==='HellEnemy'?(o.variation>=12?'B':[8,9].includes(o.variation)?'F':'H'):o.type==='Miniboss'?'B':o.type==='Mook'&&o.variation>=7&&o.variation!==13?'S':o.type==='MookDoor'?'D':o.type==='WallOfGuns'?'W':o.variation===-1?'R':String(o.variation)
const group=k=>types.find(a=>a[0]===k)
const term=terminology.name
const label=o=>['HellEnemy','Miniboss'].includes(o.type)?o.type+' ['+o.variation+'] '+((o.type==='HellEnemy'?hellNames:bossNames)[o.variation]||''):o.type==='WallOfGuns'?term(o.type)+' ['+o.variation+'] '+({6:'向左锯',7:'向右锯',8:'向左火箭',9:'向右火箭'}[o.variation]||''):o.type==='MookDoor'?term(o.type):terminology.unit(o.variation)
const units=v=>v.objects.filter(o=>['Mook','MookDoor','WallOfGuns','HellEnemy','Miniboss'].includes(o.type))
const same=(o,p)=>o.x===p.x&&o.y===p.y
function classify(v,k){
 const a=units(v).filter(o=>key(o)===k)
 return a.filter((o,i)=>!a.slice(0,i).some(p=>same(p,o)))
}
const fitWidth=()=>Math.min(stage.clientWidth,stage.clientHeight*current().w/current().h)
function position(){
 if(!pair())return
 const v=current(),w=z*fitWidth(),h=w*v.h/v.w,tx=Math.max(0,(w-stage.clientWidth)/2),ty=Math.max(0,(h-stage.clientHeight)/2)
 dx=Math.max(-tx,Math.min(tx,dx));dy=Math.max(-ty,Math.min(ty,dy))
 canvas.style.width=w+'px';canvas.style.height=h+'px'
 canvas.style.transform='translate('+Math.round((stage.clientWidth-w)/2+dx)+'px,'+Math.round((stage.clientHeight-h)/2+dy)+'px)'
 $('terrain').style.imageRendering=w>=v.w*32?'pixelated':'auto'
 $('fit').textContent=z===1?'适应':Math.round(100*w/v.w/32)+'%'
 stage.style.cursor=z===1?'zoom-in':'grab'
}
function reset(){z=1;dx=dy=0;position()}
function scale(n,x=0,y=0){
 n=Math.max(1,Math.min(32,n));dx=x+(dx-x)*n/z;dy=y+(dy-y)*n/z;z=n;position()
}
function center(o){
 const v=current()
 z=Math.max(2,v.w*32/fitWidth());dx=(v.w/2-o.x-.5)*fitWidth()*z/v.w;dy=(o.y+.5-v.h/2)*fitWidth()*z/v.w;position()
}
const sprites={'3':'big','6':'mech','13':'gun',W:'wall',D:'door',R:'flag'}
const choice={theme:'Forest',density:'standard',count:'1'}
let busy=false,stopped=false,timer,noticeTimer
function toggle(el,yes){
  el.classList.toggle('on',yes)
  el.setAttribute('aria-pressed',String(yes))
}
function tab(intel,extra=false){
  $('controls').hidden=intel||extra
  $('intel').hidden=!intel
  toggle($('settings'),!intel&&!extra)
  toggle($('inspect'),intel)
  extension?.panel(extra)
}
$('settings').onclick=()=>{tab(false);if(pending&&!busy)resume()}
$('inspect').onclick=()=>tab(true)
if(window.broDesktop){
  document.querySelector('#intel>h2').append($('endpoints'))
  $('guide').querySelector('dl').insertAdjacentHTML('afterbegin','<dt>历史条滚轮</dt><dd>选中上一张或下一张地图</dd>')
  $('guide').insertAdjacentHTML('beforeend','<p id="desktopHelp"></p>')
  $('desktopHelp').textContent='当前使用 '+window.outputMode+'。将鼠标悬停在种子上可查看地图参数。在「战术检查」中可标记起终点。'
  $('desktopHelp').textContent+=' 生成的 BFC 自动写入程序旁的 Levels。同名关卡会自动编号。'
}
$('help').onclick=()=>$('guide').showModal()
$('close').onclick=()=>$('guide').close()
$('dismiss').onclick=()=>$('notice').hidden=true
function note(msg,error=false){
  clearTimeout(noticeTimer)
  $('message').textContent=msg
  $('notice').hidden=false
  if(!error)noticeTimer=setTimeout(()=>$('notice').hidden=true,3900)
}
function range(){
  const start=$('seed').valueAsNumber,n=+choice.count
  $('seed').max=2147483648-n
  $('range').textContent=n>1&&Number.isInteger(start)?start+' – '+(start+n-1):''
  $('range').title=$('range').textContent
}
function choose(id,value){
  choice[id]=String(value)
  for(const b of $(id).children)toggle(b,b.dataset.value===choice[id])
  range()
}
if(window.broThemes)window.themeButtons($('theme'),window.broThemes)
for(const id of Object.keys(choice)){
  for(const b of $(id).children)b.onclick=()=>{choose(id,b.dataset.value);revise({keep:id==='density'})}
  choose(id,choice[id])
}
let frozen=null,draftTicket=null
const extent=window.mapOptions||{minWidth:100,maxWidth:100,minHeight:60,maxHeight:60,weathers:['auto']}
for(const [id,lo,hi] of [['width',extent.minWidth,extent.maxWidth],['height',extent.minHeight,extent.maxHeight]]){
  const input=$(id)
  input.min=lo;input.max=hi
  input.title=(id==='width'?'地图宽度':'地图高度')+'（'+lo+'–'+hi+' 格）。调整尺寸会按比例移动已有手绘节点。'
  // A small number may be the start of a valid size (1 → 10 → 100).
  // Keep the last committed size for an empty edit, including after loading a map.
  let previous=Number(input.defaultValue)
  input.onfocus=()=>{if(input.validity.valid)previous=input.valueAsNumber}
  function commit(){
    const n=input.valueAsNumber
    const next=Math.max(lo,Math.min(hi,Number.isFinite(n)?Math.round(n):previous))
    previous=next
    if(input.value===String(next))return
    input.value=next
    if(!matchMedia('(prefers-reduced-motion: reduce)').matches)
      input.animate([{boxShadow:'inset 0 -3px #ffbe39'}, {boxShadow:'inset 0 -3px transparent'}],420)
    revise({typing:true})
  }
  input.oninput=()=>{
    if(input.valueAsNumber>hi)commit()
    else revise({typing:true})
  }
  input.onchange=input.onblur=commit
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)commit()}
}
const weatherNames={auto:'自动',NoChange:'保持原状',Day:'白天',Night:'夜晚',Burning:'燃烧',Overcast:'阴天',DampCave:'潮湿洞穴'}
const weatherName=value=>weatherNames[value]||value||'自动'
const weatherTitle=v=>weatherName(v.actualWeather||v.weather)
$('weather').replaceChildren(...extent.weathers.map(code=>new Option(weatherName(code),code)))
$('weather').onchange=()=>revise({keep:true})
const eventMode=$('eventMode'),eventResult=$('eventResult')
const eventNames=Object.fromEntries(Array.from(eventMode.options,o=>[o.value,o.textContent]))
eventMode.onchange=()=>revise({keep:true})
eventResult.onclick=()=>note(eventResult.title)
function showEvent(event){
  const name=eventNames[event?.mode],added=event?.status==='added'
  eventResult.hidden=!name||(!added&&event.status!=='skipped')
  eventResult.dataset.status=event?.status||''
  const label=eventResult.hidden?'':name+' · '+(added?'已添加':'未添加')
  eventResult.firstElementChild.textContent=label
  eventResult.title=[label,event?.reason].filter(Boolean).join('。')
}
$('unlockSize').onclick=()=>{revise();$('width').focus()}
let fixed=false,pending=false,revision=0,previewTimer,waiting=null,fetching=false
const planning=()=>!$('blueprint').hidden
const planner=routeTools.setup($,state,()=>pair()&&current(),choice,toggle,revise)
function params(){
  const q={seed:+$('seed').value,count:+choice.count,kind:$('kind').value,theme:choice.theme,variant:+$('variant').value,mode:choice.density}
  q.width=$('width').valueAsNumber
  q.height=$('height').valueAsNumber
  q.weather=$('weather').value
  q.eventMode=eventMode.value
  if(extension?.canSketch?.(q.kind)!==false){
    const points=planner.sketch
    if(points)q.sketch=points
  }
  if(frozen)q.source=frozen
  return q
}
function freshSeed(){
  const used=new Set(state.flatMap(g=>g.entries.map(e=>e.new.seed)))
  let s
  do{s=Math.floor(Math.random()*1000000000)}while(used.has(s)||s===+$('seed').value)
  $('seed').value=s
  range()
}
function actionLabels(){
  $('width').disabled=$('height').disabled=!!frozen
  $('unlockSize').hidden=!frozen
  $('sizeHint').hidden=!!frozen
  toggle($('lockSeed'),fixed)
  window.icon($('lockSeed').querySelector('i'),fixed?'lock':'unlock')
  $('lockSeed').setAttribute('aria-label',fixed?'解除种子锁定':'固定种子')
  $('lockSeed').title=fixed?'点击后，生成完成会自动换种子':'成图后再次生成会换新种子。点击固定当前种子'
  if(!busy){
    const exact=fixed||pending
    const savedDraft=pending&&!planning()
    $('settings').lastChild.textContent=savedDraft?'草稿设置':'生成设置'
    $('generate').querySelector('span').textContent=savedDraft?'生成草稿':+choice.count===1?(exact?'生成此图':'随机生成'):(exact?'生成 ':'随机 ')+choice.count+' 张'
    if(fixed&&!pending&&+choice.count===1)$('generate').querySelector('span').textContent='按种子生成'
    $('generate').title=(exact?'按当前种子完整渲染并保存':'用新种子生成并保存')+' (G)'
  }
  $('adopt').disabled=!pair()?.new.file||planning()
  if(planning())$('remix').disabled=busy||!!(window.freezeGrid&&!frozen&&!draftTicket)
  else $('remix').disabled=busy||!pair()||!current().file
  $('resume').hidden=!(busy||pending)||planning()
  $('resume').textContent=busy?'查看进度':'返回草稿'
  $('when').hidden=!$('resume').hidden
  $('hideDraft').hidden=!pair()
  $('inspect').disabled=!pair()||planning()
  extension?.availability(pair(),planning())
  $('library').classList.toggle('previewing',planning())
}
function stopPreview(){
  revision++
  clearTimeout(previewTimer)
  waiting=null
}
function browse(){
  planner.visible(false)
  actionLabels()
}
function resume(){
  if(!busy&&!pending)return
  planner.visible(true)
  tab(false)
  actionLabels()
}
$('resume').onclick=resume
$('hideDraft').onclick=browse
async function nextPreview(){
  // Keep one local planner running and coalesce rapid edits to the most recent request.
  if(fetching||!waiting)return
  const job=waiting
  waiting=null
  fetching=true
  try{
    const data=await post('preview',job.q)
    if(job.id===revision){
      draftTicket=data.ticket
      planner.receive(data)
      actionLabels()
      if(frozen)$('draftStatus').textContent+=' · 保留原地形'
    }
  }catch(err){
    if(job.id===revision){
      $('draftStatus').textContent='预览失败'
      note(err.message,true)
    }
  }finally{
    fetching=false
    if(waiting)nextPreview()
  }
}
function revise({index,typing=false,keep=false}={}){
  if(!live||busy||stopped)return
  if(!keep)frozen=null
  draftTicket=null
  if(index===undefined)index=pending?Math.min(planner.active,+choice.count-1):0
  stopPreview()
  pending=true
  $('notice').hidden=true
  range()
  const valid=$('form').checkValidity()
  if(!$('width').checkValidity()||!$('height').checkValidity()){
    const info='宽 '+extent.minWidth+'–'+extent.maxWidth+' 格，高 '+extent.minHeight+'–'+extent.maxHeight+' 格'
    actionLabels()
    if(planning())$('draftStatus').textContent=info
    else if(!typing)note(info,true)
    return
  }
  const q=params()
  planner.begin(q,true,index)
  actionLabels()
  if(!valid){
    $('draftStatus').textContent='请检查输入的数字'
    return
  }
  const id=revision
  previewTimer=setTimeout(()=>{
    waiting={id,q:{...q,seed:q.seed+index,count:1}}
    nextPreview()
  },typing?140:0)
}
$('seed').oninput=()=>{fixed=true;revise({typing:true,index:0})}
$('variant').oninput=()=>revise({typing:true,keep:true})
$('lockSeed').onclick=()=>{
  fixed=!fixed
  if(fixed)revise()
  else actionLabels()
}
$('dice').onclick=()=>{
  fixed=false
  freshSeed()
  revise({index:0})
  if(matchMedia('(max-width:960px)').matches)$('workspace').scrollIntoView()
}
$('less').onclick=()=>{$('variant').stepDown();revise({keep:true})}
$('more').onclick=()=>{$('variant').stepUp();revise({keep:true})}
function syncForm(v,kind=v.kind){
  $('seed').value=v.seed
  $('kind').value=kind
  $('kind').onchange()
  $('width').value=v.w??100
  $('height').value=v.h??60
  $('weather').value=extent.weathers.includes(v.weather)?v.weather:'auto'
  eventMode.value=Object.hasOwn(eventNames,v.event?.mode)?v.event.mode:'off'
  planner.setSketch(v.sketch)
  $('variant').value=v.edition
  choose('theme',v.theme)
  choose('density',v.mode)
}
$('adopt').onclick=()=>{
  syncForm(pair().new)
  fixed=true
  choose('count',1)
  revise()
}
function matching(base){
  const found=[]
  state.forEach((batch,b)=>batch.entries.forEach((entry,i)=>{
    const matches=v=>v?.file&&v.seed===base.seed&&v.theme===base.theme&&v.kind===base.kind&&v.w===base.w&&v.h===base.h&&v.terrain===base.terrain&&JSON.stringify(v.sketch||null)===JSON.stringify(base.sketch||null)
    const key=Object.keys(entry).find(k=>entry[k]===base)||['new',...Object.keys(entry)].find(k=>matches(entry[k]))
    if(key&&matches(entry[key]))found.push({v:entry[key],key,b,i})
  }))
  return found
}
$('remix').onclick=()=>{
  if(busy)return
  if(planning()&&pending){
    if(window.freezeGrid){
      if(!frozen&&!draftTicket)return
      frozen=frozen||{ticket:draftTicket}
      $('seed').value=+ $('seed').value+planner.active
      choose('count',1)
    }
  }else{
    const v=pair()&&current()
    if(!v?.file)return
    syncForm(v)
    choose('count',1)
    frozen=window.freezeGrid?{file:v.file,terrain:v.terrain}:null
  }
  const q=params()
  const existing=new Set(state.flatMap(g=>g.entries.map(e=>e.new))
    .filter(m=>m.file&&m.seed===q.seed&&m.theme===q.theme&&m.mode===q.mode&&m.w===q.width&&m.h===q.height&&
       (q.kind==='auto'||q.kind===m.kind)&&JSON.stringify(q.sketch||null)===JSON.stringify(m.sketch||null))
    .map(m=>m.edition))
  let n=q.variant
  do{n=(n+1)%2147483648}while(existing.has(n))
  $('variant').value=n
  revise({index:0,keep:true})
}
let timeline=[],cursor=0
const dateLabel=(t,short=false)=>{
  if(!t)return ''
  const d=new Date(t),pad=n=>String(n).padStart(2,'0')
  return (short?'':pad(d.getMonth()+1)+'/'+pad(d.getDate())+' ')+pad(d.getHours())+':'+pad(d.getMinutes())+':'+pad(d.getSeconds())
}
function filmstrip(){
  // Keep source indices stable for comparisons and old links. Only the view is sorted.
  timeline=state.flatMap((g,b)=>g.entries.map((e,i)=>({b,i,e,t:e.created||0})))
    .sort((a,b)=>b.t-a.t||b.b-a.b||b.i-a.i)
  const fragment=document.createDocumentFragment()
  for(const [j,{b,i,e,t}] of timeline.entries()){
    const v=e[version(e)]
    const btn=document.createElement('button'),img=new Image(),label=document.createElement('span'),stamp=document.createElement('small')
    img.loading='lazy'
    img.decoding='async'
    img.alt=''
    img.src=v.png+(live?'?thumb':'')
    label.textContent=v.file?'#'+v.seed:'原作 '+v.seed
    stamp.textContent=(window.broDesktop&&v.edition?'布置 '+v.edition+' · ':extension?.badge(e)||'')+dateLabel(t,true)
    btn.append(img,label,stamp)
    btn.dataset.created=t
    btn.dataset.seed=v.seed
    btn.title=[dateLabel(t),v.file?term(v.theme)+' · '+routeTools.title(v)+' · '+v.w+' × '+v.h+' · '+weatherTitle(v)+' · 布置 '+v.edition+(v.sketch?' · 手绘':''):v.title].join('　')
    btn.onclick=()=>go(j)
    fragment.append(btn)
  }
  $('strip').replaceChildren(fragment)
}
function select(b,i=0,op='',compare=false,fromGeneration=false){
  if(!fromGeneration)browse()
  if(!state[b].entries[i].new.file&&pair()?.new.file&&!initial){
    beforeRef={bi,idx,armed,gift,prior,z,dx,dy,mode,route,sel,focus,intel:!$('intel').hidden,
      view:extension?.key(),extra:extension?.isOpen(),snapshot:extension?.snapshot?.()}
    tab(true)
  }
  bi=b
  idx=i
  cursor=timeline.findIndex(item=>item.b===b&&item.i===i)
  const e=pair(),n=timeline.length
  const key=op&&e[op]?.png?op:version(e)
  extension?.enter(e,key)
  prior=key==='old'
  if(!compare||fromGeneration||op){
    if(!compare)mode=route=''
    else if(group(mode))mode=''
    armed=prior?e.armed:['new','gift'].includes(key)
    gift=prior?e.reward:['gift','free'].includes(key)
  }else{
    if(group(mode))mode=''
    gift=!!(gift&&e.gift)
    armed=!!(armed&&classify(e.new,'W').length)
  }
  drag=null
  sel=focus=-1
  if(e.new.file)historyPos=[bi,idx]
  $('prev').disabled=$('next').disabled=n<2
  $('page').textContent=(cursor+1)+' / '+n
  $('when').textContent=dateLabel(e.created)
  $('when').title='创建时间 · 最新在前'
  for(const [j,btn] of Array.from($('strip').children).entries())toggle(btn,cursor===j)
  scrollThumb()
  if(!compare)reset()
  if(!pending&&!busy&&(!fixed||window.broDesktop)&&e.new.file){
    syncForm(e.new,state[b].kind||e.new.kind)
    choose('count',1)
  }
  show()
  actionLabels()
}
function go(pos){
  const v=timeline[(pos+timeline.length)%timeline.length]
  if(v)select(v.b,v.i)
}
$('latest').onclick=()=>go(0)
function scrollThumb(){
  const strip=$('strip'),btn=strip.children[cursor]
  if(!btn)return
  const start=btn.offsetLeft,limit=strip.scrollLeft+strip.clientWidth
  if(start<strip.scrollLeft||start+btn.offsetWidth>limit)
    strip.scrollLeft=start-strip.clientWidth/2+btn.clientWidth/2
}
function versions(v){
  const list=matching(v)
  const modes={standard:'标准',busy:'密集',quiet:'稀疏',scenery:'无兵'}
  $('edition').replaceChildren(...list.map(({v:other,key,b,i})=>{
    const selected=b===bi&&i===idx
    const option=new Option((list.length>1?'对照 ':'布置 ')+other.edition,b+':'+i+(key==='new'?'':':'+key),selected,selected)
    if(list.length===1)return option
    const batch=document.createElement('optgroup')
    const desc=other.levelName||other.file.includes('saved/')?dateLabel(state[b].entries[i].created):'随附'
    batch.label=modes[other.mode]+' · '+weatherTitle(other)+' · '+desc
    batch.append(option)
    return batch
  }))
  $('edition').disabled=list.length<=1
  $('edition').title=list.length>1?'同地形对照 · '+terminology.batch(state[bi].name):'生成另一份同地形布置后可在此切换'
}
$('edition').onchange=()=>{
  const [b,i,key='new']=$('edition').value.split(':')
  select(+b,+i,key,true,false)
}
function endpointInfo(v){
  const m=v.mission
  let text='绿点标出出生格，橙点标出目标格。SpawnPoint[1] 在游戏渲染中不显示角色。'
  if(m?.edge)text+='接应位置靠近地图边界，请在游戏里确认接应空间。'
  if(m?.needsClearance){
    const target=m.extraction==='portal'?'传送门':'直升机'
    text+='终点上方有遮挡。'+(m.permanent?.length
      ?'附近有不可破坏的方块，请检查通往'+target+'的路线。'
      :'前往'+target+'时，可能要先打掉头顶的障碍。')
  }
  return text
}
function show(){
  const v=current(),human=!v.file,e=pair()
  showEvent(v.event)
  $('empty').hidden=true
  canvas.hidden=false
  $('terrain').src=v.png
  svg.setAttribute('viewBox','0 0 '+v.w+' '+v.h)
  $('category').textContent=term(v.theme)+'  ·  '+v.w+' × '+v.h+' · '+weatherTitle(v)
  $('category').title=$('category').textContent
  $('clearance').hidden=!(v.mission?.needsClearance||v.mission?.edge)
  $('endpoints').title=endpointInfo(v)
  $('number').textContent=human?'原作':'#'+v.seed
  $('title').textContent=routeTools.title(v)+(v.sketch?' · 手绘':'')+(extension?.caption(v)||'')
  $('title').title=v.title
  $('source').textContent=''
  $('versions').hidden=$('record').hidden=$('bfc').hidden=$('ways').hidden=human
  $('remix').disabled=human||busy
  $('old').disabled=human||!e.old
  $('old').querySelector('span').textContent=prior?'回新版':'旧布置'
  toggle($('old'),prior)
  $('weapon').disabled=human||prior||!e.plain||!classify(e.new,'W').length
  $('weapon').title=($('weapon').disabled?'当前布置无可切换的 ':'仅切换 ')+term('WallOfGuns')+' (W)'
  toggle($('weapon'),!prior&&!!armed)
  $('reward').hidden=!e.gift
  $('reward').disabled=human||prior||!e.gift
  toggle($('reward'),!prior&&!!gift)
  $('blind').hidden=!state.some(g=>!g.entries[0].new.file)||!state.some(g=>g.entries[0].new.file)
  $('blind').querySelector('span').textContent=human?'回生成图':'看原作'
  toggle($('blind'),human)
  $('png').href=v.png
  if(!human){
    if(!window.broDesktop)$('bfc').href=v.file
    $('record').href=v.data
    const filename=v.levelName?v.levelName.slice(0,-4):[v.theme,v.kind,v.w+'x'+v.h,v.actualWeather||v.weather||'auto',v.mode,'v'+v.edition,v.file.split('/').at(-1).slice(0,-4)].join('-')
    $('bfc').download=filename+'.bfc'
    $('record').download=filename+'.scene.json'
    $('png').download=filename+'.png'
    versions(v)
  }else{
    for(const id of ['bfc','record'])$(id).removeAttribute('href')
    $('png').download=''
  }
  // The relative filename includes the unique batch folder and exact variant.
  if(!initial)history.replaceState(null,'','#map/'+(v.levelName?v.file:v.png))
  const count=units(v).filter(o=>o.type==='Mook').length
  const infernal=units(v).some(o=>o.type==='HellEnemy')&&!count
  const sums=infernal?['H','F','B'].map(k=>[classify(v,k).length,group(k)[1]]):[[count,'Mook'],[classify(v,'D').length,'MookDoor'],[classify(v,'W').length,'WallOfGuns']]
  $('summary').replaceChildren(...sums.map(([n,k])=>{
    const cell=document.createElement('div'),num=document.createElement('b')
    num.textContent=n
    cell.append(num,term(k))
    return cell
  }))
  $('filters').replaceChildren()
  for(const [k,name,color] of types){
    if(k==='R'&&!human)continue
    const points=classify(v,k)
    if(!points.length&&(infernal||['H','F','B','S'].includes(k)))continue
    const b=document.createElement('button'),dot=document.createElement('em'),num=document.createElement('b')
    const sprite=document.createElement('i')
    sprite.className='sprite'
    sprite.style.setProperty('--unit','var(--bf-'+sprites[k]+',none)')
    b.className='trace'
    b.dataset.k=k
    b.disabled=!points.length
    dot.style.background=color
    num.textContent=points.length
    b.title=name
    if(['H','F','B','S'].includes(k))b.append(dot,name,num)
    else b.append(dot,sprite,k==='W'||k==='D'?term(name):terminology.unit(k==='R'?-1:k),num)
    $('filters').append(b)
    b.onclick=()=>{
      sel=mode===k?(sel+1)%points.length:0
      mode=k
      const o=points[sel]
      focus=v.objects.indexOf(o)
      center(o)
      paint()
    }
  }
  for(const id of ['intact','rifle','heavy']){
    const path=v.routes.find(p=>p.profile===id)
    $(id).disabled=!path
    $(id).title=path?'静态路线 · '+path.breaks.length+' 格破坏':'没有对应的可用路线'
  }
  $('plan').disabled=!v.design.length
  $('plan').firstChild.textContent=v.sketch?'手绘路线':'预设路线'
  extension?.update(e,v)
  if(window.broDesktop)$('number').title=[v.levelName,$('title').textContent,$('category').textContent,endpointInfo(v)].join('\n')
  if(route&&$(route).disabled)route=''
  paint()
  position()
}
function paint(){
 const v=current(),H=v.h
 svg.replaceChildren()
 const draw=(tag,attrs,txt)=>{
   const el=document.createElementNS('http://www.w3.org/2000/svg',tag)
   for(const k in attrs)el.setAttribute(k,attrs[k])
   if(txt)el.textContent=txt;svg.append(el)
 }
 const path=(ps,color,dotted=false)=>routeTools.line(svg,ps,color,dotted,.22,H)
 const on=(id,b)=>toggle($(id),b)
 for(const id of ['plan','intact','rifle','heavy'])on(id,id===route)
 on('clean',!mode&&!route&&!showEndpoints);on('all',mode==='all');on('lines',mode==='lines')
 for(const b of $('filters').children)toggle(b,mode===b.dataset.k)
 if(route==='plan')v.design.forEach((p,j)=>path(p.points,routeTools.colors[j%3],true))
 else if(route)path(v.routes.find(p=>p.profile===route).points,'#e3ff78')
 if(route==='plan'&&v.sketch){
   const pts=v.design[0].points
   routeTools.ends(svg,pts[0],pts.at(-1),.76)
 }
 if(mode&&mode!=='all'){
  for(let [i,x,y,u,t,kind] of v.lanes){
   const o=v.objects[i]
   if(mode!=='lines'&&mode!==key(o))continue
   if(mode==='6'&&o.approach)continue
   path([[x,y],[u,t]],group(key(o))?.[2]||'#fff',kind!=='gun')
   draw('circle',{cx:u+.5,cy:H-t-.5,r:.21,fill:group(key(o))?.[2]||'#fff'})
  }
 }
 if(mode)for(const o of units(v)){
  const k=key(o),main=group(k)
  if(mode!=='all'&&mode!=='lines'&&mode!==k)continue
  const selected=focus>=0&&same(o,v.objects[focus]),color=main?.[2]||'#e4edf4'
  const x=o.x+.5,y=H-o.y-.5
  if(k==='D'&&mode!=='all')for(let q of o.links||[])path([[o.x,o.y],q],color,true)
  for(const j of [0,1]){
   const stroke={fill:'none',stroke:j?color:'#07131a','stroke-width':j?.16:.34}
   if(k==='D'||k==='W')draw('rect',{x:k==='D'?x-1.32:x-.53,y:y-(k==='D'?1.55:2.53),width:k==='D'?2.64:2.06,height:k==='D'?2.1:3.06,rx:.15,...stroke})
   else draw('circle',{cx:x,cy:y-.28,r:main?.9:.55,...stroke})
  }
  if(selected)draw('circle',{cx:x,cy:y-.32,r:2.1,fill:'none',stroke:'#fff','stroke-width':.14,'stroke-dasharray':'.32 .22'})
  if(k==='6'&&mode==='6'&&o.approach){
    path(o.approach.points,'#88ebff',false)
    path(o.drop.points,'#ffca4e',true)
    path([[o.x,o.y],o.use],'#85ff99',true)
    for(let [u,t] of o.cut)draw('rect',{x:u,y:H-t-1,width:1,height:1,fill:'#ff6453',opacity:.8})
  }else if(k==='6'&&mode!=='all'&&o.overhead&&!o.approach){
    for(let [u,t] of o.overhead.thin)draw('rect',{x:u,y:H-t-1,width:1,height:1,fill:'#ff6453',opacity:.7})
    const p=o.overhead.perch
    if(p)path([[p[0],p[1]],[p[2],p[1]],[p[2],o.y+2]],'#ff6453',true)
  }
 }
 const r=focus>=0?v.objects[focus]:null
 let tip=!v.file?'按原图记录标记。随机点可能与画面中的实际兵种不同。':'点击兵种或装置可放大定位。导出的单关地图不含触发器。'
 if(v.sketch&&route)tip=route==='plan'?'手绘路线已在布置后逐格检查。起点和终点会就近落在平台上。':'寻路器独立计算走法，可能抄近路。按 P 查看铺设的手绘路线。'
 if(mode==='lines'){
   const actors=units(v)
   const unknown=actors.filter(o=>!(o.type==='Mook'&&[3,13].includes(o.variation)||o.type==='WallOfGuns'&&[6,7,8,9].includes(o.variation)))
   tip='实线表示水平净空，虚线表示火箭初向、锯下落或门旁梯口。'
   if(unknown.length)tip+=(unknown.length===actors.length?'本图全部敌人':unknown.length+' 个单位或装置')+'的攻击未建模。无射线不能判定安全。'
 }
 const activePath=route==='plan'?v.design?.[0]:v.routes?.find(p=>p.profile===route)
 if(activePath?.contact&&(!mode||mode==='lines')){
   tip+=' 经过 '+activePath.contact.length+' 个敌人或装置的初始位置，实际伤害未知。'
 }
 if(r){
   const matches=units(v).filter(o=>same(r,o)&&key(o)===mode)
   tip=(sel+1)+' / '+classify(v,mode).length+'　'+matches.map(label).join(' + ')+'　('+r.x+', '+r.y+')'
   if(r.role&&['H','F','B','S'].includes(mode))tip+='　'+r.role
   if(mode==='R')tip+='　全关大个子概率设置 '+v.prob+'%。'
   if(mode==='6')tip+=r.approach?'　奖励候选。蓝线接近，黄线落点，'+(r.cut.length?'红格须打穿，':'无须破坏，')+'绿线指向同层目标。':r.overhead?.perch?'　红线为可能的夺取入口，未验证玩家能否抵达。':r.overhead?.thin?.length?'　红格为薄顶，可能从上方夺取。':r.overhead?.roof?'　上方有遮挡。':'　上方开放，可能有夺取机会。'
   if(mode==='6'&&r.lip&&units(v).some(o=>o.type==='Mook'&&o.x===r.lip[0]&&o.y===r.lip[1]))tip+='　上层入口有兵。'
   if(mode==='D'){
     const guards=units(v).filter(o=>o.type==='Mook'&&o.y===r.y&&Math.abs(o.x-r.x)<=1)
     tip+='　'+(guards.length?'门前有 '+guards.length+' 个兵位。':'门前三格无初始驻兵。')+'虚线连接五格内的同层梯口。'
   }
 }
 $('info').textContent=tip
 extension?.paint({draw,path,mode,route})
 on('endpoints',showEndpoints)
 if(showEndpoints){
   const ps=(v.routes?.find(p=>p.profile==='intact')||v.routes?.[0]||v.design?.[0])?.points
   const radius=Math.max(1.15,Math.min(v.w,v.h)/40)
   for(const [point,color,label] of [[v.mission?.start||v.start||ps?.[0],'#7af585','起'],[v.mission?.goal||v.goal||ps?.at(-1),'#ff9a60','终']]){
     if(!point)continue
     const x=point[0]+.5,y=v.h-point[1]-.5
     draw('circle',{cx:x,cy:y,r:radius,fill:color,stroke:'#101b24','stroke-width':.28})
     draw('text',{x,y:y+radius*.39,'text-anchor':'middle',fill:'#101b24','font-size':radius*1.2,'font-weight':'900'},label)
   }
 }
}
let showEndpoints=false
$('endpoints').onclick=()=>{
  showEndpoints=!showEndpoints
  paint()
  if(showEndpoints)note(endpointInfo(current()))
  else if($('message').textContent===$('endpoints').title)$('notice').hidden=true
}
$('prev').onclick=()=>go(cursor-1)
$('next').onclick=()=>go(cursor+1)
for(const id of ['old','weapon','reward']){
  $(id).onclick=()=>{
    if(id==='old')prior=!prior
    if(id==='weapon')armed=!armed
    if(id==='reward')gift=!gift
    focus=sel=-1
    if(group(mode))mode=''
    show()
  }
}
$('blind').onclick=()=>{
  if(!$('blind').hidden){
    if(pair().new.file)select(state.findIndex(g=>!g.entries[0].new.file))
    else if(beforeRef){
      const saved=beforeRef
      select(saved.bi,saved.idx,saved.view)
      ;({armed,gift,prior,z,dx,dy,mode,route,sel,focus}=saved)
      extension?.restore?.(saved.snapshot)
      tab(saved.intel,saved.extra)
      show()
      beforeRef=null
    }else select(...historyPos)
  }
}
$('clean').onclick=()=>{focus=sel=-1;mode=route='';showEndpoints=false;extension?.clear();paint()}
$('intel').addEventListener('click',e=>{
  if(e.target.closest('button')&&stage.getBoundingClientRect().top<0)
    $('workspace').scrollIntoView({block:'start'})
})
for(const id of ['lines','all'])$(id).onclick=()=>{mode=mode===id?'':id;focus=sel=-1;paint()}
for(const id of ['plan','intact','rifle','heavy'])$(id).onclick=()=>{
  if(current().file){route=route===id?'':id;paint()}
}
$('plus').onclick=()=>scale(z*1.4)
$('minus').onclick=()=>scale(z/1.4)
$('fit').onclick=reset
$('native').onclick=()=>scale(32*current().w/fitWidth())
$('expand').onclick=()=>{
  const wide=document.body.classList.toggle('wide')
  toggle($('expand'),wide)
  $('expand').title=wide?'收起地图 (V)':'展开地图 (V)'
  $('expand').setAttribute('aria-label',$('expand').title)
  position()
  scrollThumb()
}
$('terrain').onerror=()=>{
  canvas.hidden=true
  empty('无法读取地图图片','请选择其他地图，或检查当前批次的 PNG 文件。')
}
function empty(title,msg){
  $('empty').hidden=false
  $('empty').querySelector('strong').textContent=title
  $('empty').querySelector('span').textContent=msg
}
stage.onwheel=e=>{
  if(!pair())return
  e.preventDefault()
  const r=stage.getBoundingClientRect()
  scale(z*(e.deltaY>0?.8:1.25),e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2)
}
stage.onpointerdown=e=>{
  if(!pair()||e.button!==0||!e.isPrimary)return
  drag=[e.clientX,e.clientY,dx,dy]
  stage.setPointerCapture(e.pointerId)
}
stage.onpointermove=e=>{
  if(!pair()||!e.isPrimary)return
  if(drag){
    dx=drag[2]+e.clientX-drag[0]
    dy=drag[3]+e.clientY-drag[1]
    position()
    return
  }
  const r=canvas.getBoundingClientRect(),v=current()
  const x=Math.floor(v.w*(e.clientX-r.left)/r.width),y=v.h-1-Math.floor(v.h*(e.clientY-r.top)/r.height)
  const names=units(v).filter(o=>Math.hypot(x-o.x,y-o.y)<1.2).map(label)
  $('source').textContent=x<0||y<0||x>=v.w||y>=v.h?'':'('+x+', '+y+') '+names.join(' · ')
}
stage.onpointerleave=()=>$('source').textContent=''
stage.onpointercancel=()=>drag=null
stage.onpointerup=e=>{
  if(!e.isPrimary)return
  if(drag&&Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<3){
    const r=stage.getBoundingClientRect()
    if(z===1)scale(2,e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2)
    else reset()
  }
  drag=null
}
new ResizeObserver(()=>{position();scrollThumb()}).observe(stage)
let wheelRemainder=0, wheelStamp=0
$('library').addEventListener('wheel',e=>{
  if(e.ctrlKey||timeline.length<2)return
  const delta=Math.abs(e.deltaY)>=Math.abs(e.deltaX)?e.deltaY:e.deltaX
  if(!delta)return
  e.preventDefault()
  if(e.timeStamp-wheelStamp>200||delta*wheelRemainder<0)wheelRemainder=0
  wheelStamp=e.timeStamp
  wheelRemainder+=e.deltaMode?Math.sign(delta)*40:delta
  if(Math.abs(wheelRemainder)<36)return
  const next=Math.max(0,Math.min(timeline.length-1,cursor+Math.sign(wheelRemainder)))
  wheelRemainder=0
  if(next!==cursor)go(next)
},{passive:false})
document.addEventListener('keydown',e=>{
  if(stopped||document.querySelector('dialog[open]')||/INPUT|SELECT/.test(e.target.tagName)||e.ctrlKey||e.metaKey||e.altKey)return
  if(e.key==='?')return $('help').click()
  const key=e.key.toLowerCase()
  if(!planning()&&extension?.shortcut(key)){e.preventDefault();return}
  if(live&&!busy&&!e.repeat&&['r','g'].includes(key)){
    e.preventDefault()
    tab(false)
    if(key==='r')$('dice').click()
    else $('form').requestSubmit()
    return
  }
  if(!pair())return
  if(e.key==='Home'){e.preventDefault();return go(0)}
  if(planning()){
    if(e.key==='Escape')return browse()
    const way=extension?.draftKey?.(key)||({p:'plan',1:'intact',2:'rifle',3:'heavy'})[key]
    if(way)return $('draftWays').querySelector('[data-way="'+way+'"]')?.click()
    if(!['arrowleft','arrowright','h'].includes(key))return
  }
  if(e.key==='Escape'&&document.body.classList.contains('wide'))return $('expand').click()
  const id={arrowleft:'prev',arrowright:'next',b:'old',w:'weapon',m:'reward',d:'all',f:'lines',h:'blind',0:'clean',escape:'fit',p:'plan',1:'intact',2:'rifle',3:'heavy',v:'expand'}[e.key.toLowerCase()]
  if(id&&!$(id).disabled){
    e.preventDefault()
    if($('intel').contains($(id))&&id!=='clean')tab(true)
    $(id).click()
  }
})
async function readBatch(response,progress){
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer=''
  try{
    while(true){
      const {value,done}=await reader.read()
      if(done)throw Error('生成连接中断，重新打开工作台可查看已保存的批次。')
      const lines=(buffer+value).split('\n')
      buffer=lines.pop()
      for(const line of lines){
        const event=JSON.parse(line)
        if(event.type==='done')return event.group
        if(event.type==='error')throw Error(event.message)
        progress(event)
      }
    }
  }finally{reader.releaseLock()}
}
async function post(path,body,progress){
  let res
  try{
    const headers={'Content-Type':'application/json','X-Local-Token':window.ticket}
    if(progress&&window.TextDecoderStream)headers.Accept='application/x-ndjson'
    res=await fetch('/'+path,{method:'POST',headers,body:JSON.stringify(body)})
  }catch{
    throw Error('本地服务连接中断。请重启工作台并检查已保存的批次。')
  }
  if(res.ok&&progress&&res.headers.get('Content-Type')?.startsWith('application/x-ndjson'))return readBatch(res,progress)
  const data=await res.json().catch(()=>null)
  if(!res.ok||!data){
    const msg={400:'请检查种子、数量和布置编号。',403:'本地校验失败，请刷新页面。',409:'本地正在渲染，请等待当前批次完成。',500:'生成失败，请查看运行日志和 saved 目录。'}
    throw Error((res.status===400&&data?.error)||msg[res.status]||'本地服务响应异常，请刷新后查看已保存的批次。')
  }
  return data
}
function status(){
  $('mode').className=busy?'busy':live&&!stopped?'live':''
  $('mode').textContent=stopped?'服务已关闭':busy?'渲染中':live?('本地 · '+window.outputMode):'离线图册'
  $('options').disabled=!live||busy||stopped
  $('generate').disabled=busy||stopped
  $('actions').hidden=!live||stopped
  $('dice').disabled=busy||stopped
  $('offline').hidden=live&&!stopped
  $('stop').hidden=!live||stopped
  $('stop').disabled=busy
  $('language').disabled=busy||stopped
  actionLabels()
  if(!pair()&&!planning())$('remix').disabled=true
  $('foot').hidden=!pair()
  $('library').hidden=!pair()
  document.body.classList.toggle('vacant',!pair())
  for(const id of ['minus','plus','fit','native','expand','endpoints'])$(id).disabled=!pair()
}
$('stop').onclick=async()=>{
  $('stop').disabled=true
  try{
    await post('stop',{})
    stopPreview()
    planner.finish()
    stopped=true
    $('offline').textContent='本地服务已退出。重新打开工作台即可启动。'
    document.querySelector('main').inert=true
    empty('本地服务已退出','重新打开工作台即可启动。')
    canvas.hidden=true
    $('notice').hidden=true
  }catch(err){note(err.message,true)}
  status()
}
$('form').onsubmit=async e=>{
  e.preventDefault()
  if(!live||busy||stopped)return
  if(!pending&&!fixed)freshSeed()
  const q=params(),index=pending?planner.active:0
  const started=Date.now(),label=$('generate').querySelector('span')
  stopPreview()
  busy=true
  planner.begin(q,false,index)
  $('notice').hidden=true
  status()
  const tick=()=>label.textContent='生成中 · '+Math.floor((Date.now()-started)/1000)+' 秒'
  tick()
  timer=setInterval(tick,1000)
  try{
    const g=await post('generate',q,planner.receive)
    const base=g.entries[planner.active].new
    const compare=pair()&&matching(base).some(x=>x.b===bi&&x.i===idx)
    state.push(g)
    filmstrip()
    if(planning()){
      select(state.length-1,planner.active,'',compare,true)
      if(planner.overlay&&!extension?.overlay?.(planner.overlay)){route=planner.overlay;paint()}
      await $('terrain').decode().catch(()=>{})
      if(matchMedia('(max-width:960px)').matches)$('workspace').scrollIntoView()
    }else{
      // Preserve the player's zoom and inspection if they browsed while rendering.
      cursor=timeline.findIndex(item=>item.b===bi&&item.i===idx)
      $('page').textContent=(cursor+1)+' / '+timeline.length
      $('prev').disabled=$('next').disabled=timeline.length<2
      toggle($('strip').children[cursor],true)
      scrollThumb()
      if(current().file)versions(current())
    }
    pending=false
    frozen=draftTicket=null
    let msg=window.broDesktop?(q.source?'已保留地形。':'')+'已写入 Levels · '+(g.entries.length===1?base.levelName:g.entries.length+' 张地图')
      :(q.source?'原地形已保留。':'')+'已保存 '+g.entries.length+' 张地图'+(!planning()?'，点「全部地图」查看最新。':compare?'，可在布置菜单中对照。':q.sketch?'，按 P 查看手绘路线。':'。')
    if(q.eventMode!=='off'){
      const hits=g.entries.filter(e=>e.new.event?.status==='added').length
      msg+='　'+eventNames[q.eventMode]+(g.entries.length>1?'已添加 '+hits+' / '+g.entries.length:hits?'已添加':'未添加。'+(base.event?.reason||''))
    }
    note(msg)
  }catch(err){
    pending=true
    note(err.message,true)
  }finally{
    if(pending){
      planner.begin(q,true,index)
      $('draftStatus').textContent='未保存'
      if(pair())browse()
    }else planner.finish()
    busy=false
    clearInterval(timer)
    status()
  }
}
let initial=true
function start(){
  const [hash,which,detail]=location.hash.slice(1).split('/')
  const path=hash==='map'?location.hash.slice(5):''
  let target=null
  for(const [b,batch] of state.entries()){
    for(const [i,e] of batch.entries.entries()){
      const key=path&&Object.keys(e).find(k=>e[k]?.png===path||e[k]?.file===path)
      if(key||(/^[-]?\d+$/.test(hash)&&e.new.seed===+hash)){
        target=[b,i,key||'']
        break
      }
    }
    if(target)break
  }
  if(state.length){
    historyPos=[state.findIndex(g=>g.entries[0].new.file),0]
    filmstrip()
    const first=extension?.initial?.(timeline)||timeline.find(x=>x.e.new.file)||timeline[0]
    select(...(target||[first.b,first.i]))
    if(which==='fire')$('lines').click()
    if(which==='W'&&pair().old&&!armed)$('weapon').click()
    if(which==='6'&&pair().gift&&!gift)$('reward').click()
    if(group(which))$('filters').querySelector('[data-k="'+which+'"]')?.click()
  }else{
    if(live)freshSeed()
    empty('还没有地图',live?'输入种子预览，或点击「随机生成」。':'双击 start.cmd 启动本地生成器。')
  }
  status()
  tab(!!pair()&&(!live||!!mode||!current().file))
  initial=false
  if(pair()&&!path)extension?.link(which,detail)
}
extension?.setup({$,toggle,pair,current,show,paint,tab,
  clear(){mode=route='';focus=sel=-1},
  route(profile){mode='';route=profile;paint()},
  frame(points){
    const xs=points.map(p=>p[0]),ys=points.map(p=>p[1])
    const x=Math.min(...xs),y=Math.min(...ys),u=Math.max(...xs),v=Math.max(...ys)
    const px=Math.min(42,stage.clientWidth/(u-x+14),stage.clientHeight/(v-y+12))
    z=Math.max(1,px*current().w/fitWidth())
    dx=(current().w-x-u-1)/2*px;dy=(y+v+1-current().h)/2*px
    position()
  }
})
terminology.setup($,post,()=>{
  if(pair()){filmstrip();show();toggle($('strip').children[cursor],true);scrollThumb()}
  if(pending)revise()
  note('术语设置已保存。')
})
start()
