'use strict'
// All route sources use BFC coordinates. Convert to screen space only at the SVG boundary.
const routeTools=(()=>{
  const ns='http://www.w3.org/2000/svg'
  const colors=['#ffdb88','#83eedc','#e3b4ff']
  const layouts={
    fold:['上下折返','走到另一头，换层后往回走。',[[20,46],[75,46],[75,33],[82,33],[82,16],[20,16]]],
    ridge:['多层要塞','穿过多层据点，也能从下层绕行。',[[5,18],[28,18],[28,29],[55,29],[55,20],[94,20]]],
    branch:['翻越石峰','爬上石峰，再沿峭壁下到另一侧。',[[5,12],[25,19],[41,32],[64,45],[84,18],[95,18]]],
    forma:['穿山隧道','从山腹穿过去，或沿山脊翻过去。',[[4,14],[21,16],[53,34],[76,31],[95,14]]],
    auto:['自动选择','根据种子选择地图结构。']
  }
  const tools=window.stageTools
  Object.assign(layouts,tools?.layouts)
  function add(svg,tag,attrs){
    const el=document.createElementNS(ns,tag)
    for(const k in attrs)el.setAttribute(k,attrs[k])
    svg.append(el)
  }
  function line(svg,ps,color,dotted=false,width=.22,h=svg.viewBox.baseVal.height){
    const points=ps.map(([x,y])=>(x+.5)+','+(h-y-.5)).join(' ')
    for(const j of [0,1])add(svg,'polyline',{points,fill:'none',stroke:j?color:'#101720','stroke-width':j?width:width*1.9,'stroke-dasharray':dotted?'.55 .38':'none','stroke-linejoin':'round','stroke-linecap':'round'})
  }
  function pin(svg,[x,y],color,r){
    add(svg,'circle',{cx:x+.5,cy:svg.viewBox.baseVal.height-.5-y,r,fill:color,stroke:'#091723','stroke-width':r*.33})
  }
  function ends(svg,first,last,r=1.05){
    if(first)pin(svg,first,'#7af585',r)
    if(last)pin(svg,last,'#ff784e',r)
  }
  // A separate, transparent layer keeps the sketch, route SVG and exported art clean.
  function scanner(canvas){
    const ctx=canvas.getContext('2d'),reduce=matchMedia('(prefers-reduced-motion: reduce)')
    let frame=0,last=0,stage='',start=0,source
    function draw(now){
      frame=requestAnimationFrame(draw)
      if(now-last<1000/32)return
      last=now
      const w=canvas.clientWidth,h=canvas.clientHeight
      if(!w||!h)return
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
      else ctx.clearRect(0,0,w,h)
      const hot=stage==='render',v=source
      const t=Math.max(0,now-start)/(hot?2650:3500)
      const trail=Math.min(300,w*.32)
      const x=Math.round((w+trail*.7)*(t%1))
      const glow=hot?'#ffad27':'#5af6ff',edge=hot?'#fff0a4':'#bdffff'
      const beam=ctx.createLinearGradient(x-trail,0,x+18,0)
      beam.addColorStop(0,'#32caff00')
      const core=trail/(trail+18)
      beam.addColorStop(core*.65,'#39dfff22')
      beam.addColorStop(core*.92,glow+'45')
      beam.addColorStop(core,glow+'bc')
      beam.addColorStop(1,glow+'00')
      ctx.fillStyle=beam
      ctx.fillRect(x-trail,0,trail+18,h)
      // Trace exposed edges of this map, including shafts and underground rooms.
      const dx=w/v.w,dy=h/v.h,tiles=v.cells
      const first=Math.max(0,Math.floor((x-trail)/dx)),end=Math.min(v.w,Math.ceil(x/dx))
      // Draw each grid line once. At large sizes, skip minor lines to avoid a solid tint.
      const step=Math.max(1,Math.ceil(7/dx)),grid=ctx.createLinearGradient(x-trail,0,x,0)
      grid.addColorStop(0,'#86ecff00')
      grid.addColorStop(.5,'#86ecff10')
      grid.addColorStop(1,'#86ecff42')
      ctx.fillStyle=grid
      for(let row=0;row<v.h;row+=step)ctx.fillRect(x-trail,Math.round(row*dy),trail,1)
      for(let col=Math.ceil(first/step)*step;col<end;col+=step)ctx.fillRect(Math.round(col*dx),0,1,h)
      for(let col=first;tiles&&col<end;col++){
        const left=Math.round(col*dx),right=Math.min(x,Math.round((col+1)*dx))
        const heat=Math.max(0,1-(x-left)/trail)
        ctx.globalAlpha=heat*heat
        const outline=heat>.87?edge:'#58edff'
        ctx.fillStyle=outline
        for(let row=0;row<v.h;row++){
          const i=(v.h-row-1)*v.w+col
          if(tiles[i]==='0')continue
          const top=Math.round(row*dy),bottom=Math.round((row+1)*dy)
          const surface=row===0||tiles[i+v.w]==='0'
          if(surface)ctx.fillRect(left,top,right-left,2)
          if(!col||tiles[i-1]==='0')ctx.fillRect(left,top,1,bottom-top)
          if(col===v.w-1||tiles[i+1]==='0')ctx.fillRect(right-1,top,1,bottom-top)
          if(row===v.h-1||tiles[i-v.w]==='0')ctx.fillRect(left,bottom-1,right-left,1)
          if(surface&&hot&&heat>.52&&(i*13+row)%3===0){
            const age=1-heat,k=2+i%3
            ctx.fillStyle=glow
            ctx.fillRect(left,Math.round(top-(60+i%67)*age),k,k)
            ctx.fillStyle=outline
          }
        }
      }
      ctx.globalAlpha=1
      ctx.fillStyle=edge
      ctx.fillRect(x-1,0,2,h)
      for(let y=0;y<h;y+=16)ctx.fillRect(x-4,y,y%64===0?11:6,2)
      for(let j=0;j<5;j++){
        ctx.fillStyle=j?glow:edge
        ctx.fillRect(x-15+j*3,j*3,30-j*6,3)
        ctx.fillRect(x-15+j*3,h-j*3-3,30-j*6,3)
      }
    }
    function sync(next,v){
      source=next?v:null
      if(next!==stage){stage=next;start=performance.now()}
      canvas.hidden=!stage||reduce.matches
      if(canvas.hidden){
        cancelAnimationFrame(frame)
        frame=0
      }else if(!frame)frame=requestAnimationFrame(draw)
    }
    reduce.addEventListener('change',()=>sync(stage,source))
    return sync
  }
  function setup($,state,current,choice,toggle,changed){
    let sketch=null,sketchSize=null
    const size=()=>({w:$('width').valueAsNumber,h:$('height').valueAsNumber})
    const sameSize=(a,b)=>a?.w===b.w&&a.h===b.h
    function setGrid(svg,{w,h}){
      svg.setAttribute('viewBox','0 0 '+w+' '+h)
      const grid=svg.parentElement
      grid.style.setProperty('--cols',w)
      grid.style.setProperty('--rows',h)
    }
    const kind=$('kind'),picker=$('structures'),editor=$('editor')
    for(const b of document.querySelectorAll('[data-close]'))b.onclick=()=>b.closest('dialog').close()
    kind.onchange=()=>{
      window.icon($('profile'),kind.value)
      $('structure').querySelector('span').textContent=layouts[kind.value][0]
      $('structure').title=layouts[kind.value][1]+' 点击查看示例。'
    }
    kind.onchange()
    function pick(k){
      kind.value=k
      kind.onchange()
      picker.close()
      changed()
    }
    $('automatic').onclick=()=>pick('auto')
    $('structure').onclick=()=>{
      const samples=$('samples')
      samples.replaceChildren()
      const examples=state.flatMap(g=>g.entries).map(e=>e.new).filter(v=>v.kind&&!v.sketch)
      for(const [k,[name,tip,fallback]] of Object.entries(layouts)){
        if(k==='auto')continue
        const v=examples.find(v=>v.kind===k&&v.theme===choice.theme)||examples.find(v=>v.kind===k)
        const b=document.createElement('button'),figure=document.createElement('div')
        const label=document.createElement('strong'),caption=document.createElement('span')
        const ink=document.createElementNS(ns,'svg')
        ink.setAttribute('viewBox','0 0 '+(v?.w||100)+' '+(v?.h||60))
        if(v){
          const img=new Image()
          img.src=v.png
          img.alt=''
          figure.append(img)
        }
        const routes=v?.design?.length?v.design:[{points:fallback}]
        routes.slice(0,3).forEach((r,i)=>line(ink,r.points,colors[i],false,i?.58:1.05))
        ends(ink,routes[0].points[0],routes[0].points.at(-1),1.7)
        figure.append(ink)
        label.textContent=name
        caption.textContent=tip
        b.append(figure,label,caption)
        b.dataset.kind=k
        toggle(b,kind.value===k)
        b.onclick=()=>pick(k)
        samples.append(b)
      }
      tools?.picker?.(samples)
      toggle($('automatic'),kind.value==='auto')
      picker.showModal()
    }
    function setSketch(points){
      sketch=points||null
      sketchSize=size()
      toggle($('sketch'),!!sketch)
      $('sketch').querySelector('span').textContent=sketch?'编辑路线':'画路线'
      $('sketch').title=sketch?'已启用手绘路线，点击修改或恢复自动':'手绘出生点、目标和行进方向'
    }
    // Project from the accepted input each time. Repeated edits to width/height
    // must not progressively round the user's original coordinates.
    function project(input,from,to){
      if(!input||sameSize(from,to))return input
      return input.map(([x,y])=>[
        3+Math.round((x-3)*(to.w-7)/(from.w-7)),
        4+Math.round((y-4)*(to.h-10)/(from.h-10))
      ]).filter((p,i,a)=>!same(p,a[i-1]))
    }
    setSketch(null)

    // The editor owns a draft. Closing it never changes the applied waypoints.
    const ink=$('strokes'),pad=$('pad'),photo=$('tracing')
    let points=[],undo=[],gesture=null
    const same=(a,b)=>a&&b&&a[0]===b[0]&&a[1]===b[1]
    const distance=([x,y],[u,v])=>Math.hypot(x-u,y-v)
    function simplified(ps){
      if(ps.length<=2)return ps
      const [x,y]=ps[0],[u,v]=ps.at(-1),dx=u-x,dy=v-y
      let best=1.35,at=0
      for(let i=1;i<ps.length-1;i++){
        const [a,b]=ps[i],t=Math.min(1,Math.max(0,((a-x)*dx+(b-y)*dy)/(dx*dx+dy*dy||1)))
        const d=Math.hypot(a-x-t*dx,b-y-t*dy)
        if(d>best){at=i;best=d}
      }
      return at?simplified(ps.slice(0,at+1)).slice(0,-1).concat(simplified(ps.slice(at))):[ps[0],ps.at(-1)]
    }
    function routeLimit(){
      const {width:w,height:h}=ink.viewBox.baseVal
      const base=window.mapOptions?.routeBudget
      return base?Math.floor(base.length*Math.max(w,base.width)*Math.max(h,base.height)/(base.width*base.height)):420
    }
    function draw(ps=points){
      ink.replaceChildren()
      const n=ps.length
      if(n>1)line(ink,ps,colors[0],false,.46)
      if(!tools?.editorNodes?.(kind.value,ink,ps)){
        for(const p of ps.slice(1,-1))pin(ink,p,'#fff3be',.65)
        ends(ink,ps[0],n>1?ps.at(-1):null,1.03)
      }
      const length=ps.slice(1).reduce((d,[x,y],i)=>d+Math.abs(x-ps[i][0])+Math.abs(y-ps[i][1]),0)
      const {width:w,height:h}=ink.viewBox.baseVal
      const limit=routeLimit()
      const outside=ps.findIndex(([x,y])=>x<3||x>w-4||y<4||y>h-6)
      const warn=n<2?(n?'再画到终点':'从出生点开始画'):n>64?'请减少到 64 个节点以内':
        outside>=0?'请把第 '+(outside+1)+' 个节点移到虚线内':
        distance(ps[0],ps.at(-1))<6?'首尾至少相距 6 格':length>limit?'路线不能超过 '+limit+' 格':tools?.checkPoints?.(kind.value,ps)
      $('strokeStatus').textContent=warn||n+' 个节点 · 约 '+length+' 格'
      $('strokeStatus').classList.toggle('invalid',!!warn&&n>1)
      $('applyStroke').disabled=!!warn
      $('undoStroke').disabled=!undo.length
      $('reverseStroke').disabled=n<2
      $('clearStroke').disabled=!n
    }
    function replace(ps){
      ps=ps.filter((p,i)=>!same(p,ps[i-1]))
      if(JSON.stringify(ps)!==JSON.stringify(points)){
        undo.push(points)
        points=ps
      }
      draw()
    }
    function underlay(on){
      photo.hidden=!on
      toggle($('underlay'),on)
      $('underlay').textContent=on?'隐藏当前图':'显示当前图'
      $('underlay').title='只作位置参考，生成时会根据设置重建地形'
    }
    function configureEditor(view,dims){
      tools?.editor?.({kind:kind.value,view,replace:ps=>{
        // Generated routes may contain every step. Only simplify a dense path
        // when it would exceed the editor's waypoint limit.
        replace(project(ps.length>64?simplified(ps):ps,view,dims))
      }})
    }
    $('sketch').onclick=()=>{
      if(!$('width').reportValidity()||!$('height').reportValidity())return
      const dims=size()
      setGrid(ink,dims)
      editor.style.setProperty('--cols',dims.w)
      editor.style.setProperty('--rows',dims.h)
      $('gridSize').textContent=dims.w+' × '+dims.h
      ink.setAttribute('aria-label',$('gridSize').textContent+' 格手绘区')
      points=project(sketch,sketchSize,dims)||[]
      undo=[]
      gesture=null
      const useDraft=!$('blueprint').hidden
      const view=useDraft?queue[active]:current()
      const fit=sameSize(view,dims)
      $('underlay').hidden=!fit||(useDraft?!view?.cells:!view?.file)
      if(!$('underlay').hidden)photo.src=useDraft?c.canvas.toDataURL():view.png
      underlay(false)
      draw()
      configureEditor(view,dims)
      editor.showModal()
    }
    $('underlay').onclick=()=>underlay(photo.hidden)
    $('undoStroke').onclick=()=>{if(undo.length)points=undo.pop();draw()}
    $('reverseStroke').onclick=()=>replace([...points].reverse())
    $('clearStroke').onclick=()=>replace([])
    $('noStroke').onclick=()=>{setSketch(null);editor.close();changed()}
    $('applyStroke').onclick=()=>{setSketch(points);editor.close();changed()}
    editor.onkeydown=e=>{
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){
        e.preventDefault()
        $('undoStroke').click()
      }
    }
    function grid(e){
      const r=ink.getBoundingClientRect()
      const {width:w,height:h}=ink.viewBox.baseVal
      return [Math.max(3,Math.min(w-4,Math.floor(w*(e.clientX-r.left)/r.width))),
        Math.max(4,Math.min(h-6,h-1-Math.floor(h*(e.clientY-r.top)/r.height)))]
    }
    pad.onpointerdown=e=>{
      if(!e.isPrimary||e.button!==0||gesture)return
      const p=grid(e)
      const hit=points.findIndex(q=>distance(p,q)<=(e.pointerType==='touch'?2.4:1.4))
      gesture={id:e.pointerId,hit,stroke:[p],start:p}
      pad.setPointerCapture(e.pointerId)
      if(hit<0)draw([...points,p])
    }
    function adjusted(e){
      const p=grid(e),{hit,stroke,start}=gesture
      if(hit>=0)return points.map((q,i)=>i===hit&&!same(p,start)?p:q)
      if(!same(p,stroke.at(-1))){
        // Keep the current pointer even on long, continuous strokes.
        if(stroke.length>Math.max(1024,routeLimit()))stroke.pop()
        stroke.push(p)
      }
      return points.concat(simplified(stroke))
    }
    pad.onpointermove=e=>{
      if(gesture?.id===e.pointerId)draw(adjusted(e))
    }
    pad.onpointerup=e=>{
      if(gesture?.id!==e.pointerId)return
      replace(adjusted(e))
      gesture=null
    }
    pad.onlostpointercapture=e=>{
      if(gesture?.id===e.pointerId){gesture=null;draw()}
    }


    let queue=[],active=0,way='plan',overlay=false,settings,choosing=false,showUnits=true
    const draft=$('draftInk'),batch=$('draftBatch'),ways=$('draftWays')
    const c=$('relief').getContext('2d')
    const scan=scanner($('renderFx'))
    const panel=$('blueprint')
    function syncScan(){
      scan(panel.hidden?'':panel.dataset.stage,queue[active])
    }
    function block(x,y,w,h,color){
      c.fillStyle=color
      c.fillRect(x,y,w,h)
    }
    function terrain(v){
      const {w,h}=v
      setGrid(draft,v)
      if(c.canvas.width!==10*w||c.canvas.height!==10*h){
        c.canvas.width=10*w
        c.canvas.height=10*h
      }else c.clearRect(0,0,w*10,h*10)
      if(!v.cells)return
      const jungle=settings.theme==='Jungle'
      const colors=window.broThemes?.[settings.theme]?.palette
      c.imageSmoothingEnabled=false
      if(!tools?.background?.(c,v,settings))window.previewSky(c,jungle,settings.theme)
      for(let i=0;i<w*h;i++){
        const cell=v.cells[i],x=i%w*10,y=(h-1-Math.floor(i/w))*10
        if(cell==='0')continue
        if(cell==='2'){
          block(x+1,y,1,10,'#ebbe72')
          block(x+8,y,1,10,'#ebbe72')
          for(const j of [2,7])block(x+2,y+j,6,1,'#ebbe72')
        }else if(cell==='3'){
          block(x,y,10,5,'#392a25')
          block(x,y,9,2,'#e3ac64')
        }else if(cell==='4'){
          block(x,y,10,10,'#141b24')
          block(x+1,y+1,8,7,'#39414b')
          block(x+1,y+1,8,1,'#66737b')
          block(x+2,y+3,6,4,'#252d34')
        }else{
          const top=v.cells[i+w]!=='1'
          const speck=(i*37+Math.floor(i/w)*13)%19
          block(x,y,10,10,colors?.[3]||(jungle?'#242324':'#131e28'))
          if(speck%3===1)block(x+speck%6,y+3,3,2,colors?.[4]||(jungle?'#3b3630':'#203140'))
          if(top){
            block(x,y,10,4,jungle?'#50532f':'#365047')
            block(x,y,10,2,colors?.[5]||(jungle?'#bcc954':'#82bc78'))
            block(x+speck%6,y+2,3,1,'#688954')
          }
          if(v.cells[i-w]!=='1')block(x,y+8,10,2,'#090e15')
        }
      }
      if(!showUnits)return
      for(const [type,variation,u,t] of v.units||[]){
        const x=10*u,y=10*(h-1-t)
        if(type==='HellEnemy'||type==='Miniboss'){
          const boss=type==='Miniboss'||variation>=12
          const air=type==='HellEnemy'&&(variation===8||variation===9)
          const w=boss?18:11
          block(x+5-w/2,y+10-w,w,w,'#171316')
          block(x+7-w/2,y+12-w,w-4,w-4,boss?'#ffd365':air?'#80cfff':'#ff6f49')
          block(x+3,y+10-w/2,5,2,'#2a1915')
        }else if(type==='Mook'){
          const n=variation===6?16:10
          block(x-1,y+8-n,n+2,n+3,'#19151b')
          block(x+1,y+10-n,n-2,n-1,variation===6?'#ffcd47':'#ff6955')
          block(x+1,y+12-n,n-3,2,'#fff2c2')
          block(x+3,y+15-n,n-4,2,'#3e2024')
        }else if(type==='CheckPoint'){
          block(x+4,y-14,2,24,'#fff')
          block(x+6,y-14,12,8,'#64feb7')
        }else if(type==='MookDoor'){
          block(x-4,y-12,17,22,'#080e11')
          block(x-4,y-12,17,3,'#46d7c9')
        }else if(type==='WallOfGuns'){
          block(x,y-20,20,30,'#623e66')
          for(const j of [0,10,20])block(x+2,y-18+j,16,5,'#f8a9ef')
        }else{
          block(x,y,10,10,'#18242a')
          block(x+1,y+1,8,8,type==='Cage'?'#a6d4ff':'#dca552')
        }
      }
    }
    function update(){
      const v=queue[active]
      if(!v)return
      $('draftSeed').textContent='#'+v.seed
      $('draftKind').textContent=layouts[v.kind][0]
      $('draftMeta').textContent=terminology.name(settings.theme)+' · '+v.w+' × '+v.h+' · '+weatherName(v.actualWeather||settings.weather)+' · '+({standard:'标准',quiet:'稀疏',busy:'密集'}[settings.mode])+' · 布置 '+settings.variant
      $('draftMeta').title=$('draftMeta').textContent
      terrain(v)
      syncScan()
      if(editor.open&&v.cells&&!$('blueprint').hidden&&sameSize(v,size())){
        photo.src=c.canvas.toDataURL()
        $('underlay').hidden=false
        configureEditor(v,size())
      }
      const enemies=v.units?.filter(x=>['Mook','HellEnemy','Miniboss'].includes(x[0])).length
      $('showUnits').textContent=enemies==null?'兵位':'兵位 '+enemies
      $('showUnits').disabled=enemies==null
      toggle($('showUnits'),showUnits)
      draft.replaceChildren()
      const selected=v.routes?.find(r=>r.profile===way)
      const custom=tools?.draft?.({draft,v,way,settings,ways})
      if(!custom){
        if(selected)line(draft,selected.points,'#e3ff78',false,.42)
        else v.design?.forEach((r,i)=>line(draft,r.points,colors[i%3],false,i?.3:.46))
        ends(draft,v.start,v.goal)
      }
      for(const btn of ways.children){
        const k=btn.dataset.way
        if(!btn.hasAttribute('data-extra'))btn.disabled=k!=='plan'&&!v.routes?.some(r=>r.profile===k)
        toggle(btn,selected||custom?k===way:k==='plan')
      }
    }
    $('showUnits').onclick=()=>{showUnits=!showUnits;update()}
    batch.onchange=()=>{
      active=+batch.value
      update()
      if(choosing)changed({index:active})
    }
    ways.onclick=e=>{
      const b=e.target.closest('[data-way]')
      if(!b||b.disabled||b.hidden)return
      way=b.dataset.way;overlay=true;update()
    }
    function visible(open){
      panel.hidden=!open
      syncScan()
      $('workspace').classList.toggle('planning',open)
    }
    function begin(q,preview=false,index=0){
      // A preview is tied to the entire set of inputs, including freehand waypoints.
      const keep=queue.length&&JSON.stringify(q)===JSON.stringify(settings)
      const previous=queue[index]
      const sameTerrain=previous?.cells&&q.seed===settings.seed&&q.theme===settings.theme&&q.width===settings.width&&q.height===settings.height&&
        q.kind===settings.kind&&JSON.stringify(q.sketch)===JSON.stringify(settings.sketch)
      settings=q
      choosing=preview
      panel.dataset.stage=preview?'':'plan'
      active=index
      if(!keep){
        overlay=false
        way='plan'
        queue=Array.from({length:q.count},(_,i)=>({seed:q.seed+i,kind:q.kind,w:q.width,h:q.height}))
        if(sameTerrain){
          const {cells,kind,design,start,goal,waypoints,legs}=previous
          Object.assign(queue[index],{cells,kind,design,start,goal,waypoints,legs})
        }
        batch.replaceChildren(...queue.map((v,i)=>new Option('#'+v.seed,i)))
      }
      const v=queue[index]
      if(q.sketch&&!v.design)Object.assign(v,{design:[{points:q.sketch}],start:q.sketch[0],goal:q.sketch.at(-1)})
      for(const [i,opt] of Array.from(batch.options).entries())opt.disabled=!preview&&i!==active&&!queue[i].cells
      batch.value=String(index)
      batch.hidden=q.count===1
      $('draftSeed').hidden=q.count!==1
      $('draftBadge').textContent=preview?'草稿':'生成中'
      $('draftStatus').textContent=preview?'更新预览…':'正在规划路线'
      ways.querySelector('[data-way=plan]').textContent=q.sketch?'手绘路线':'预设路线'
      update()
      visible(true)
      if(!preview&&matchMedia('(max-width:960px)').matches)$('workspace').scrollIntoView()
    }
    function receive(event){
      if(event.type==='render'){
        if(choosing)return
        panel.dataset.stage='render'
        $('draftBadge').textContent='渲染中'
        $('draftStatus').textContent=queue.length>1?'路线已检查 · 共 '+queue.length+' 张':'路线已检查'
        syncScan()
        return
      }
      const i=event.seed-queue[0].seed
      Object.assign(queue[i],event)
      batch.options[i].disabled=false
      $('draftStatus').textContent=choosing?'实时预览 · 未保存':(event.type==='ready'?'路线已检查':'检查路线中')+'  '+(i+1)+' / '+queue.length
      if(i===active)update()
    }
    function finish(){
      panel.dataset.stage=''
      visible(false)
      queue=[]
      active=0
    }
    return {begin,receive,finish,visible,setSketch,get sketch(){return project(sketch,sketchSize,size())},get active(){return active},
      get overlay(){return overlay?ways.querySelector('.on')?.dataset.way:''}}
  }
  return {line,colors,setup,ends,title:v=>layouts[v.kind]?.[0]||v.title}
})()
