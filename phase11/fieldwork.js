'use strict'
// Compose the two experiments with the existing sketch and combat panels.
window.stageTools=(previous=>{
  let api,$,entry,key='new',armed=false,highlight=false,branch='',centers=[],frame=0,opening=0,track='main'
  const mountain=e=>e?.engine==='section'
  const view=e=>mountain(e)?e[key]:previous.view(e)
  const labels={first:'原山体',open:'开通',shut:'封口'}
  const title=v=>v.role==='fixed'?'保留地形':v.tag.toUpperCase()+' '+labels[v.role]
  const variants=['first','new','shut']
  const modes={main:'正面',before:'装饰前',bare:'只开洞',along:'沿路线',sweep:'横移'}
  const pictures=''
  const blind=''
  function setup(ctx){
    previous.setup(ctx)
    api=ctx
    $=ctx.$
    if(!window.groups.length){
      $('kind').value='section'
      $('kind').onchange()
      $('sketch').hidden=true
    }
    $('tabs').insertAdjacentHTML('beforeend','<button id="hillTab" aria-controls="hillPanel" hidden>通路对照</button>')
    $('versions').insertAdjacentHTML('beforeend','<div id="hillViews" class="row" hidden></div><button id="camera" hidden>镜头</button>')
    $('camera').prepend(document.createElement('i'))
    window.icon($('camera').firstChild,'photo')
    $('sketch').insertAdjacentHTML('afterend','<span id="autoLinks" hidden title="切回其他结构可继续手绘">自动开路</span>')
    $('caveTitle').parentElement.insertAdjacentHTML('afterend','<div id="depthRow" class="row" hidden><button id="depthWatch">局部镜头</button><span id="depthCount"></span></div>')
    $('autoLinks').hidden=$('kind').value!=='section'
    $('guide').insertAdjacentHTML('beforeend','<p>山地通路按 A / B / C 切换，可查看原山体、开通或封口版本。各主题纯地下图有合适的洞口时可看局部镜头。结构预览省略视差，启用 BfcRender 可查看游戏美术。</p><div class="row">'+pictures+blind+'</div>')
    $('intel').insertAdjacentHTML('afterend',`
      <div id="hillPanel" hidden>
        <div class="row"><strong id="hillTitle"></strong><div class="grow"></div><button id="hillClear">清除标记</button></div>
        <div id="hillSwitch" class="row"></div>
        <p id="linkNote"></p>
        <button id="locateLink">定位通路</button>
        <h2>路线对照<small>点击数字查看走法</small></h2>
        <div id="walkTable">
          <span></span><b>直接到终点</b><b id="viaLabel">经过笼旁</b>
          <span>无破坏</span><button id="go-intact"></button><button id="go-plan"></button>
          <span>允许射击</span><button id="go-rifle"></button><button id="go-armed"></button>
        </div>
        <p id="walkNote"></p>
        <div id="branchWays" hidden>
          <h2>楼间通路<small>已计入固定障碍 · 无破坏</small></h2>
          <div class="row"><button id="upper">走桥面</button><button id="lower">走桥下</button><button id="both">同时显示</button></div>
        </div>
        <h2>同图换通路<small>无破坏 · 步数</small></h2>
        <div id="walkBars"></div>
        <p>只改变通路，保留所有兵位和奖励。步数按路线相邻采样点计，未模拟倒塌和实际战斗。</p>
        ${blind}
      </div>`)
    document.body.insertAdjacentHTML('beforeend',`
      <dialog id="lens" aria-labelledby="lensTitle">
        <div class="row"><h2 id="lensTitle">局部镜头</h2><select id="opening" aria-label="选择洞口"></select><div class="grow"></div><button id="lensClose" aria-label="关闭">×</button></div>
        <div id="tracks" class="row"></div>
        <img id="shot" alt="局部镜头">
        <div id="scrub" class="row"><button id="backShot" aria-label="上一帧">‹</button><input id="frame" type="range" min="0" aria-label="切换机位"><button id="nextShot" aria-label="下一帧">›</button></div>
        <div class="row"><span id="frameInfo"></span><div class="grow"></div><a id="frameFile" download>PNG</a></div>
      </dialog>`)
    $('hillTab').onclick=()=>api.tab(false,true)
    $('hillClear').onclick=()=>$('clean').click()
    for(const id of ['upper','lower','both'])$(id).onclick=()=>{
      const next=branch===id?'':id
      api.clear()
      highlight=armed=false
      branch=next
      api.paint()
    }
    $('locateLink').onclick=()=>{
      api.clear()
      armed=false
      highlight=true
      api.frame(entry.link.change)
      api.paint()
    }
    for(const id of variants){
      for(const area of ['hillViews','hillSwitch']){
        const b=document.createElement('button')
        b.dataset.version=id
        b.onclick=()=>switchVersion(id)
        $(area).append(b)
      }
    }
    for(const id of ['plan','intact','rifle','armed']){
      $('go-'+id).onclick=()=>{
        const on=$('go-'+id).classList.contains('on')
        api.clear()
        armed=!on&&id==='armed'
        highlight=false
        api.route(on||armed?'':id)
      }
    }
    for(const [id,name] of Object.entries(modes)){
      const b=document.createElement('button')
      b.textContent=name
      b.dataset.track=id
      b.onclick=()=>play(id)
      $('tracks').append(b)
    }
    $('lensClose').onclick=()=>$('lens').close()
    $('camera').onclick=$('depthWatch').onclick=()=>{
      $('opening').replaceChildren(...entry.frames.map((f,i)=>new Option('洞口 '+(i+1),i)))
      opening=0
      play(previous.key()==='control'&&entry.frames[0].before?'before':'main')
      $('lens').showModal()
    }
    $('opening').onchange=()=>{opening=+$('opening').value;play(track)}
    $('frame').oninput=()=>seek(+$('frame').value)
    $('backShot').onclick=()=>seek(frame-1)
    $('nextShot').onclick=()=>seek(frame+1)
    $('lens').onkeydown=e=>{
      if(e.target.tagName==='SELECT'||!['ArrowLeft','ArrowRight'].includes(e.key))return
      e.preventDefault()
      seek(frame+(e.key==='ArrowLeft'?-1:1))
    }
  }
  function play(k){
    const group=entry.frames[opening]
    track=group[k]?k:'main'
    centers=group[track]
    for(const b of $('tracks').children){
      b.hidden=!group[b.dataset.track]
      api.toggle(b,b.dataset.track===track)
    }
    $('scrub').hidden=centers.length===1
    $('frame').max=centers.length-1
    seek(track==='sweep'?Math.floor(centers.length/2):0)
  }
  function seek(i){
    frame=Math.max(0,Math.min(centers.length-1,i))
    const p=centers[frame]
    $('frame').value=frame
    $('backShot').disabled=frame===0
    $('nextShot').disabled=frame===centers.length-1
    $('shot').src=$('frameFile').href=p.file
    $('frameInfo').textContent='#'+entry.new.seed+'　机位 ('+p.center.join(', ')+')　'+(frame+1)+' / '+centers.length
  }
  function picker(samples){
    previous.picker(samples)
    const hill=samples.querySelector('[data-kind=section]')
    samples.children[0].after(hill)
    const image=hill.querySelector('img')
    for(const img of $('surfaceTiles').querySelectorAll('img'))if(img.src===image?.src)img.remove()
  }
  function background(c,v,settings){
    if(!previous.background(c,v,settings))return false
    // The light edge marks actual background cuts. Native camera frames come from the renderer.
    for(const w of v.windows||[]){
      for(const [x,y] of w.cells){
        c.fillStyle=(x*13+y*5)%7<3?'#1e3040':'#253849'
        c.fillRect(x*10,(v.h-1-y)*10,10,10)
        if(!w.cells.some(([a,b])=>x===a&&b===y+1)){
          c.fillStyle='#9ca799'
          c.fillRect(x*10,(v.h-1-y)*10,10,2)
        }
      }
    }
    return true
  }
  function draft(ctx){
    const {v,ways,settings}=ctx
    const result=previous.draft(ctx)
    const hill=settings.kind==='section'
    ways.querySelector('[data-way=heavy]').hidden=hill
    if(hill)ways.querySelector('[data-way=plan]').textContent='目标路线'
    if(v.windows)$('draftMeta').textContent+=v.windows.length?' · '+v.windows.length+' 处视差':' · 原背景'
    return result
  }
  function panel(on){
    const active=on&&mountain(api.pair())
    previous.panel(on&&!active)
    $('hillPanel').hidden=!active
    api.toggle($('hillTab'),active)
  }
  function availability(e,planning){
    previous.availability(e,planning)
    $('hillTab').hidden=!mountain(e)
    $('hillTab').disabled=planning
    if(!$('hillPanel').hidden&&!mountain(e))api.tab(true)
    $('sketch').hidden=$('kind').value==='section'
    $('autoLinks').hidden=!$('sketch').hidden
  }
  function enter(e,id){
    previous.enter(e,id)
    entry=e
    key=mountain(e)&&e[id]?.png?id:'new'
    branch=''
    armed=highlight=false
  }
  function switchVersion(id){
    if(!entry[id]?.png)return
    branch=''
    key=id
    if(!entry[id].armedVia)armed=false
    api.show()
  }
  function update(e,v){
    previous.update(e,v)
    const active=mountain(e)
    $('hillViews').hidden=!active||window.broDesktop===true
    $('camera').hidden=!e.frames?.length
    $('depthRow').hidden=!e.depth
    if(e.depth){
      if(e.frames.length){
        const tag=v===e.new?'depth':'base'
        for(const id of ['png','bfc','record']){
          const link=$(id)
          if(!link.download.includes('-depth.'))link.download=link.download.replace(/\.(png|bfc|scene\.json)$/,'-'+tag+'.$1')
        }
      }
      $('compare-new').textContent='视差版'
      $('compare-control').textContent='原背景'
      $('depthWatch').hidden=!e.frames.length
      $('depthCount').textContent=e.frames.length?e.frames.length+' 个洞口 · 固定机位':'没有合适的洞口，已保留原背景。'
      $('source').textContent=e.frames.length?(v===e.new?'视差版':'原背景'):'保留原背景'
    }else $('compare-new').textContent='新版'
    if(!active)return
    $('old').hidden=$('weapon').hidden=true
    $('plan').firstChild.textContent='目标路线'
    for(const b of document.querySelectorAll('[data-version]')){
      const id=b.dataset.version
      b.hidden=!e[id]
      if(!e[id])continue
      b.textContent=title(e[id])
      api.toggle(b,id===key)
    }
    const link=e.link,hasCage=e.objective==='Cage',hasFlag=e.objective==='CheckPoint'
    $('hillTitle').textContent=link?({roof:'梯井',bend:'转弯通路',wall:'侧洞'}[link.kind]||'山地通路'):'原山体'
    $('linkNote').textContent=link?'通路连接 ('+link.p.join(', ')+') 和 ('+link.q.join(', ')+')。封口版只封回 '+link.cap.length+' 格。':'已保留原山体，没有额外开洞。'
    if(v.role==='fixed'){
      $('hillTitle').textContent='保留地形'
      $('linkNote').textContent='保留所选地图的前景和背景，按新布置重新计算路线。'
    }
    $('locateLink').disabled=!link
    $('viaLabel').textContent=hasCage?'经过笼旁':hasFlag?'经过旗点':'终点'
    const via=v.design[0],routes=v.routes
    $('branchWays').hidden=!v.branches
    for(const id of ['upper','lower']){
      const way=v.branches?.[id]
      $(id).disabled=!way
      $(id).textContent=(id==='upper'?'走桥面':'走桥下')+(way?' · '+(way.points.length-1)+' 步':' · 未找到')
    }
    $('both').disabled=!v.branches?.upper||!v.branches?.lower
    const paths={plan:via,intact:routes[0],rifle:routes[1],armed:v.armedVia}
    for(const [id,p] of Object.entries(paths)){
      const b=$('go-'+id)
      b.disabled=!p
      b.textContent=p?(p.points.length-1)+' 步':'无走法'
      if(p){
        const t=document.createElement('small')
        t.textContent=['rifle','armed'].includes(id)?'破坏 '+p.breaks.length+' 格':'重复 '+p.repeat+' 格'
        b.append(t)
      }
    }
    $('walkNote').textContent=hasCage?'目标笼子位于 ('+e.target.join(', ')+')，路线经过笼旁的落脚处。':hasFlag?'经过旗点 ('+e.target.join(', ')+') 后到达终点。':'本组以终点为目标，两列走法相同。'
    const rows=variants.filter(k=>e[k])
    const max=Math.max(...rows.map(k=>e[k].design[0].points.length-1))
    $('walkBars').replaceChildren(...rows.map(id=>{
      const other=e[id],steps=other.design[0].points.length-1
      const b=document.createElement('button')
      b.textContent=title(other)
      const bar=document.createElement('span')
      bar.style.setProperty('--width',steps/max*100+'%')
      b.append(bar,document.createTextNode(steps+' 步'))
      b.onclick=()=>{switchVersion(id);armed=false;api.route('plan')}
      api.toggle(b,key===id)
      return b
    }))
  }
  function paint(ctx){
    if(!mountain(entry))return previous.paint(ctx)
    const {draw,path,mode,route}=ctx,v=entry[key]
    if(mode||route)armed=false
    if(mode||route||armed||highlight)branch=''
    for(const id of ['upper','lower','both'])api.toggle($(id),branch===id)
    if(branch&&v.branches){
      api.toggle($('clean'),false)
      if(branch!=='upper')path(v.branches.lower.points,'#6debd3')
      if(branch!=='lower')path(v.branches.upper.points,'#ffc961')
      $('info').textContent='黄色经桥面，青色从桥下通过。按当前布置重新寻路。'
    }
    const active=armed?'armed':route
    for(const id of ['intact','plan','rifle','armed'])api.toggle($('go-'+id),active===id)
    api.toggle($('locateLink'),highlight)
    if(highlight||armed)api.toggle($('clean'),false)
    if(mode)return
    function cell([x,y],color){
      draw('rect',{x,y:v.h-1-y,width:1,height:1,stroke:color,'stroke-width':.12,fill:color,'fill-opacity':.35})
    }
    if(highlight&&entry.link){
      entry.link.change.forEach(p=>cell(p,'#74cfee'))
      entry.link.cap.forEach(p=>cell(p,'#ff6e47'))
    }
    if(armed&&v.armedVia)path(v.armedVia.points,'#fdb653')
    const cuts=armed?v.armedVia?.breaks:route==='rifle'?v.routes[1]?.breaks:null
    cuts?.forEach(p=>cell(p,'#ff8157'))
    if((armed||route==='plan'||highlight)&&['Cage','CheckPoint'].includes(entry.objective)){
      const [x,y]=entry.target,offset=entry.objective==='Cage'?1:.5
      draw('circle',{cx:x+offset,cy:v.h-y-offset,r:1.8,fill:'none',stroke:'#ffce53','stroke-width':.23})
    }
    if(highlight)$('info').textContent='蓝色显示通路范围，橙色显示封口位置。切换版本会保留视角。'
  }
  function shortcut(k){
    if(!mountain(entry))return previous.shortcut(k)
    if(!['a','b','c'].includes(k))return false
    const id=variants.find(id=>entry[id]?.tag===k)
    if(id)switchVersion(id)
    return true
  }
  return {...previous,setup,picker,background,draft,panel,availability,enter,view,update,paint,shortcut,
    layouts:{...previous.layouts,section:['山地通路','自动开侧洞、梯井或弯道，对照开通前后。',[[4,15],[39,24],[54,18],[95,14]]]},
    canSketch:k=>k!=='section',
    initial:items=>items.find(x=>x.e.new.levelName||x.e.new.file?.startsWith('saved/'))||items.find(x=>x.e.depth&&!x.e.new.sketch),
    isOpen:()=>!$('hillPanel').hidden||previous.isOpen(),
    key:()=>mountain(entry)?key:previous.key(),
    badge:e=>mountain(e)?'山地 · ':previous.badge(e),
    caption:v=>v.role==='fixed'?' · 保留地形':mountain(v)?' · '+title(v):entry?.depth?' · 洞景':previous.caption(v),
    clear(){armed=highlight=false;branch='';previous.clear()},
    snapshot:()=>mountain(entry)?{armed,highlight}:previous.snapshot(),
    restore(s){if(mountain(entry)){armed=s.armed;highlight=s.highlight}else previous.restore(s)},
    link(k,detail){
      if(mountain(entry)){
        if(k==='link'){api.tab(false,true);$('locateLink').click()}
        else if(k)shortcut(k)
      }else if(entry?.frames?.length&&k==='camera')$('camera').click()
      else previous.link(k,detail)
    }
  }
})(window.stageTools)
