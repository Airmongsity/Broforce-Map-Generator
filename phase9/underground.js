'use strict'
// Keep the surface viewer and its A/B/C/T controls intact for all other entries.
window.stageTools=(surface=>{
  let api,$,entry,viewKey='new',layer='',focus=-1,auto
  const cave=e=>e?.engine==='underground'
  const names={waypoints:'输入点',legs:'开挖',plan:'逐点通行',intact:'无破坏',rifle:'常规射击',heavy:'强火力'}
  const keys=Object.keys(names)
  const steps=p=>p.length-1
  const getPath=(v,k)=>k==='plan'?v.design[0].points:v.routes.find(r=>r.profile===k)?.points
  const visits=(v,ps)=>{
    const points=new Set(ps.map(String))
    return v.waypoints.map(p=>points.has(String(p)))
  }
  const count=hits=>hits.filter(Boolean).length+' / '+hits.length
  const controls={new:'新版',prior:'原存档',control:'旧算法'}
  const view=e=>cave(e)?e[viewKey]:surface.view(e)
  const layouts={
    underground:['纯地下图','在岩层中开路，沿竖井和洞室换层。',[[8,12],[44,12],[44,32],[25,32],[25,45],[86,45]]],
    auto:['随机地表','根据种子选择四种地表结构。']
  }
  function setup(ctx){
    api=ctx
    $=ctx.$
    surface.setup(ctx)
    $('kind').value='underground'
    $('kind').onchange()
    auto=$('automatic')
    const icon=auto.querySelector('i')
    auto.innerHTML='<div id="surfaceTiles"></div><strong>随机地表</strong><span>从四种地表结构中随机选择。</span>'
    $('surfaceTiles').append(icon)
    $('structures').querySelector('p').textContent='绿点出发，橙点结束。手绘时按顺序经过各点，点之间的路线会随地形变化。'
    $('editor').querySelector('p').insertAdjacentHTML('afterend',
      '<div id="caveTools" class="row" hidden><button id="reuse">载入图中节点</button></div>')
    $('tabs').insertAdjacentHTML('beforeend','<button id="caveTab" aria-controls="cavePanel" hidden>地下路线</button>')
    $('versions').insertAdjacentHTML('beforeend','<div id="caveViews" class="row" hidden></div>')
    $('intel').insertAdjacentHTML('afterend',`
      <div id="cavePanel" hidden>
        <div class="row"><strong id="caveTitle"></strong><div class="grow"></div><button id="caveClear">清除标记</button></div>
        <div id="compareCave" class="row"></div>
        <h2>按点开路<small id="caveSource"></small></h2>
        <div id="laidRoute" class="row"></div>
        <p id="caveSummary"></p>
        <h2>自由寻路<small>步数　经过点数</small></h2>
        <div id="freeRoutes"></div>
        <p id="caveTip"></p>
        <h2>途经点<small>点击编号定位</small></h2>
        <div id="nodeList"></div><p id="nodeTip"></p>
      </div>`)
    function button(id,text,parent,fn){
      const b=document.createElement('button')
      b.id=id
      b.textContent=text
      b.onclick=fn
      $(parent).append(b)
      return b
    }
    for(const k in controls)button('compare-'+k,controls[k],'compareCave',()=>{
      if(!entry[k])return
      viewKey=k
      if(!view(entry).legs&&layer==='legs')layer='waypoints'
      api.show()
    })
    for(const [i,k] of keys.entries()){
      const title=names[k]+' ('+(i+1)+')'
      const b=button('cave-'+k,names[k],i<3?'laidRoute':'freeRoutes',()=>choose(k))
      b.title=title
      if(i<3)button('quick-'+k,i===2?'逐点':names[k],'caveViews',()=>choose(k)).title=title
      else b.insertAdjacentHTML('beforeend','<span></span><strong></strong>')
    }
    $('draftWays').insertAdjacentHTML('afterbegin','<button data-extra data-way="waypoints" hidden>输入点</button><button data-extra data-way="legs" hidden>开挖</button>')
    $('caveClear').onclick=()=>$('clean').click()
    $('caveTab').onclick=()=>api.tab(false,true)
    const guide=$('guide')
    guide.querySelector('dl').insertAdjacentHTML('afterbegin','<dt>地下图 1 / 2 / 3</dt><dd>输入点 / 开挖走向 / 逐点通行</dd><dt>地下图 4 / 5 / 6</dt><dd>无破坏 / 常规射击 / 强火力</dd>')
    guide.querySelector('dt:last-of-type').textContent='地表 P / 1 / 2 / 3'
    guide.querySelector('p').textContent='拖动画线或依次点选节点，Ctrl+Z 撤销。按 P 查看计划路线。地下图按点依次开路，自由寻路只看首尾，可能抄近路。所有路线都是静态检查。'
  }
  function picker(samples){
    samples.prepend(samples.querySelector('[data-kind=underground]'))
    samples.append(auto)
    const tiles=$('surfaceTiles')
    tiles.replaceChildren(tiles.querySelector('i'),...Array.from(samples.querySelectorAll('button[data-kind]:not([data-kind=underground]) img'),img=>img.cloneNode()))
  }
  function editor({kind,view,replace}){
    const on=kind==='underground'
    $('editor').querySelector('p').textContent=on?'拖动画线或依次加点，拖动节点调整。地下图按顺序通过各点，同列节点之间至少留 2 格。':'拖动画线或依次加点，拖动节点调整。地表按点安排山体和建筑。长直线可以起伏，想固定高度就多加几个点。'
    $('caveTools').hidden=false
    const stored=view?.waypoints||view?.sketch||view?.design?.[0]?.points
    $('reuse').disabled=!stored?.length
    $('reuse').title=stored?.length>64?'主路线超过 64 个点，载入时简化为折线。':'载入当前图的手绘节点或第一条预设路线，生成时会重新规划地形。'
    $('reuse').onclick=()=>replace(stored)

  }
  function checkPoints(kind,ps){
    if(kind!=='underground'){
      for(const [x,y] of [ps[0],ps.at(-1)])
        if(ps.some(([u,v])=>x===u&&y>v&&y-v<3))return '起点和终点下方需有落脚处，请拉开同列的点'
      return
    }
    for(let i=0;i<ps.length;i++){
      const [x,y]=ps[i]
      const j=ps.findIndex(([u,v])=>x===u&&y!==v&&Math.abs(y-v)<3)
      if(j>=0)return '第 '+(i+1)+'、'+(j+1)+' 点太近，纵向至少相距 3 格'
    }
  }
  function background(c,v,settings){
    if(v.kind!=='underground')return false
    const jungle=settings.theme==='Jungle'
    const env=window.broThemes?.[settings.theme]
    const rock=env&&!jungle&&settings.theme!=='Forest'?env.palette:null
    c.fillStyle=rock?.[2]||(jungle?'#795745':'#3e5a69')
    c.fillRect(0,0,c.canvas.width,c.canvas.height)
    c.fillStyle=rock?.[4]||(jungle?'#88664c':'#4a6774')
    for(let y=0;y<v.h;y++)for(let x=0;x<v.w;x++){
      const u=(x*59+y*71+x*y)%23
      if(u<9)c.fillRect(x*10-u,y*10,u+8,3)
    }
    return true
  }
  function mark(svg,ps,numbered,hits){
    const h=svg.viewBox.baseVal.height
    ps.forEach(([x,y],i)=>{
      const end=!i||i===ps.length-1
      const color=!i?'#83ff9d':end?'#ff8859':hits&&!hits[i]?'#bcadb1':'#ffe58b'
      const at=(tag,attr,txt)=>{
        const el=document.createElementNS(svg.namespaceURI,tag)
        for(const k in attr)el.setAttribute(k,attr[k])
        if(txt)el.textContent=txt
        svg.append(el)
      }
      at('circle',{cx:x+.5,cy:h-.5-y,r:numbered?1.14:end?.77:.46,fill:color,stroke:'#11141b','stroke-width':.21})
      if(numbered)at('text',{x:x+.5,y:h-.05-y,'text-anchor':'middle',fill:'#171518','font-size':1.32,'font-family':'Arial','font-weight':900},String(i+1))
    })
  }
  function guides(svg,v,k){
    const marks=k==='waypoints'
    const pts=marks?v.waypoints:v.legs
    if(!pts)return false
    routeTools.line(svg,pts,marks?'#ffe18e':'#74dfff',marks,.4)
    mark(svg,v.waypoints,marks)
    return true
  }
  function draft({draft,v,way,ways,settings}){
    const active=settings.kind==='underground'||!!(settings.sketch&&v.waypoints)
    ways.querySelector('[data-way=legs]').textContent=settings.kind==='underground'?'开挖':'换层'
    for(const b of ways.querySelectorAll('[data-extra]')){
      b.hidden=!active
      b.disabled=!v[b.dataset.way]
    }
    if(!active)return false
    ways.querySelector('[data-way=plan]').textContent='逐点'
    if(['waypoints','legs'].includes(way))return guides(draft,v,way)
    if(!v.waypoints)return false
    const path=way==='plan'?v.design?.[0]?.points:v.routes?.find(r=>r.profile===way)?.points
    if(!path)return false
    routeTools.line(draft,path,way==='plan'?'#ffdb88':'#e3ff78',false,.42)
    mark(draft,v.waypoints,false,visits(v,path))
    return true
  }
  function panel(on){
    const active=on&&cave(api.pair())
    surface.panel(on&&!active)
    $('cavePanel').hidden=!active
    api.toggle($('caveTab'),active)
  }
  function availability(e,planning){
    surface.availability(e,planning)
    $('caveTab').hidden=!cave(e)
    $('caveTab').disabled=planning
    if(!$('cavePanel').hidden&&!cave(e))api.tab(true)
  }
  function enter(e,id){
    surface.enter(e,id)
    entry=e
    viewKey=cave(e)&&e[id]?.png?id:'new'
    focus=-1
    layer=''
  }
  function choose(k){
    if($('cave-'+k).disabled)return
    const was=$('cave-'+k).classList.contains('on')
    api.clear()
    focus=-1
    layer=was||!['waypoints','legs'].includes(k)?'':k
    api.route(layer||was?'':k)
  }
  function update(e,v){
    surface.update(e,v)
    const active=cave(e)
    $('caveViews').hidden=!active
    for(const [i,k] of keys.slice(3).entries())$(k).querySelector('kbd').textContent=i+(active?4:1)
    if(!active)return
    $('old').hidden=$('weapon').hidden=true
    $('plan').firstChild.textContent='逐点通行'
    $('caveTitle').textContent=v.waypoints.length+' 个途经点'
    if(focus>=v.waypoints.length)focus=-1
    $('caveSource').textContent=v.sketch?'手绘路线':'自动规划'
    $('compareCave').hidden=!e.control&&!e.prior
    for(const k in controls){
      $('compare-'+k).hidden=!e[k]
      api.toggle($('compare-'+k),k===viewKey)
    }
    $('compare-control').textContent=v.seed===8603?'直井对照':'旧算法'
    $('cave-legs').disabled=$('quick-legs').disabled=!v.legs
    const m=v.moves
    $('caveSummary').textContent='按顺序走完需 '+steps(getPath(v,'plan'))+' 步，包含 '+(m.climb||0)+' 次攀墙、'+(m.fall||0)+' 次下落。'
    for(const k of keys.slice(3)){
      const b=$('cave-'+k),ps=getPath(v,k)
      b.disabled=!ps
      b.querySelector('span').textContent=ps?steps(ps)+' 步':'无路线'
      b.querySelector('strong').textContent=ps?count(visits(v,ps)):'—'
    }
    $('nodeList').replaceChildren(...v.waypoints.map(([x,y],i)=>{
      const b=document.createElement('button')
      b.textContent=i+1
      b.title='第 '+(i+1)+' 点　('+x+', '+y+')'
      b.onclick=()=>{focus=i;api.frame([[x,y]]);api.paint()}
      return b
    }))
  }
  function paint(ctx){
    if(!cave(entry)){
      const v=entry&&view(entry)
      if(v?.sketch&&ctx.route&&!ctx.mode){
        const ps=getPath(v,ctx.route)
        if(ps)mark($('ink'),v.sketch,false,visits({waypoints:v.sketch},ps))
      }
      return surface.paint(ctx)
    }
    const {draw,route,mode}=ctx,v=view(entry)
    if(route||mode)layer=''
    const active=layer||route
    for(const k of keys){
      api.toggle($('cave-'+k),k===active)
      if($('quick-'+k))api.toggle($('quick-'+k),k===active)
    }
    if(layer)guides($('ink'),v,layer)
    const hits=route?visits(v,getPath(v,route)):null
    if(route&&!mode)mark($('ink'),v.waypoints,false,hits)
    if(focus>=0){
      const [x,y]=v.waypoints[focus]
      draw('circle',{cx:x+.5,cy:v.h-.5-y,r:1.45,fill:'none',stroke:'#fff','stroke-width':.18})
    }
    if(layer||focus>=0)api.toggle($('clean'),false)
    const tip=layer==='waypoints'?'编号表示开路顺序，虚线连接输入点。':
      layer==='legs'?'蓝线表示开挖时预留的空间。按 3 查看实际走法。':
      route==='plan'?'无破坏走法，按顺序经过全部 '+v.waypoints.length+' 个点。':
      hits?'只指定首尾时经过 '+count(hits)+' 个点。灰色点被绕过。':'只指定起终点，比较三种走法能经过多少个点。'
    if(active&&!mode)$('info').textContent=tip
    $('caveTip').textContent=tip
    for(const [i,b] of Array.from($('nodeList').children).entries()){
      b.classList.toggle('missed',!!hits&&!hits[i])
      api.toggle(b,i===focus)
    }
    $('nodeTip').textContent=focus<0?'绿点出发，橙点结束。':'第 '+(focus+1)+' 点　('+v.waypoints[focus].join(', ')+')　Esc 恢复全图'
  }
  function shortcut(k){
    if(!cave(entry))return surface.shortcut(k)
    if(!/^[1-6]$/.test(k))return false
    choose(keys[+k-1])
    return true
  }
  return {...surface,setup,editor,picker,checkPoints,layouts,background,draft,panel,availability,enter,view,update,paint,shortcut,
    initial:timeline=>timeline.find(x=>x.e.new.file?.startsWith('saved/'))||timeline.find(x=>cave(x.e)),
    editorNodes(kind,ink,points){
      if(kind!=='underground')return false
      mark(ink,points,true)
      return true
    },
    draftKey:k=>$('kind').value==='underground'&&keys[+k-1],
    overlay(k){
      if(!cave(entry)&&['legs','waypoints'].includes(k)){
        api.clear()
        api.paint()
        return true
      }
      if(!cave(entry)||!['legs','waypoints'].includes(k))return false
      api.clear()
      layer=k
      api.paint()
      return true
    },
    link(k,detail){
      if(!cave(entry))return surface.link(k,detail)
      if(keys.includes(k)){api.tab(false,true);choose(k)}
    },
    badge:e=>cave(e)?'地下 · ':e.new.surfacePlan?'手绘 · ':surface.badge(e),
    caption:v=>cave(v)?' · '+(viewKey==='new'?'地下':$('compare-'+viewKey).textContent):surface.caption(v),
    isOpen:()=>!$('cavePanel').hidden||surface.isOpen(),
    key:()=>cave(entry)?viewKey:surface.key(),
    clear(){layer='';focus=-1;surface.clear()},
    snapshot:()=>cave(entry)?{layer,focus}:surface.snapshot(),
    restore(s){if(cave(entry)){layer=s.layer;focus=s.focus}else surface.restore(s)}
  }
})(window.stageTools)
