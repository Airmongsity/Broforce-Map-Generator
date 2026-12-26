'use strict'
// Stage-specific controls live here. The shared viewer owns navigation, transforms,
// input, download links and history. "new" is the default B view.
window.stageTools=(()=>{
  let api,$,key='new',profile='intact',target=null,now,entry
  const profiles={intact:'无破坏',rifle:'常规射击',heavy:'强火力'}
  const codes={a:'a',b:'new',c:'c',t:'t'}
  const red='#ff7766',gold='#ffd45e',green='#78f0b0',blue='#7adfff'
  const available=e=>e?.engine==='pacing'
  const view=e=>available(e)?e[key]:null
  const fmt=p=>'('+p.join(', ')+')'
  const isOpen=()=>!$('pacingPanel').hidden
  function button(text,action){
    const b=document.createElement('button')
    b.textContent=text
    b.onclick=action
    return b
  }
  function setup(context){
    api=context
    $=api.$
    $('tabs').insertAdjacentHTML('beforeend','<button id="pacingTab" aria-controls="pacingPanel">战斗节奏</button>')
    $('intel').insertAdjacentHTML('afterend',`
      <div id="pacingPanel" hidden>
        <div class="row"><strong id="pacingTitle"></strong><div class="grow"></div><button id="paceClear">清除标记</button></div>
        <p id="paceSummary"></p>
        <h2>沿途威胁<small>点击色带定位</small></h2>
        <div id="paceProfiles" class="row"></div>
        <div id="paceBars"></div>
        <div class="paceLegend"><b>可能受火</b><b>邻近敌人</b><b>可停脚</b></div>
        <p id="pacePoint"></p>
        <h2>交战位置<small></small></h2>
        <div id="paceEvents"></div>
        <div id="paceFixes"><h2>地形修订</h2><div id="paceRepairs"></div></div>
        <p id="paceDetail"></p>
      </div>`)
    $('versions').insertAdjacentHTML('beforeend','<div id="paceViews" class="row" hidden></div>')
    if(!window.broDesktop)for(const [id,label] of Object.entries({a:'A 原布置',new:'B 节奏',c:'C 机甲',t:'T 旧地形'})){
      const b=button(label,()=>switchTo(id))
      b.id='view-'+id
      b.title={a:'修订后的地形与原布置 (A)',new:'按战斗节奏重排兵位 (B)',c:'额外改动 (C)',t:'在修订前后切换，保持兵位相同 (T)'}[id]
      $('paceViews').append(b)
    }
    for(const [id,label] of Object.entries(profiles)){
      const b=button(label,()=>{profile=id;target=null;api.route(id);update(entry,now)})
      b.id='pace-'+id
      $('paceProfiles').append(b)
    }
    if(!window.broDesktop)$('guide').querySelector('dl').insertAdjacentHTML('afterbegin','<dt>A / B / C / T</dt><dd>初始布置 / 重排兵位 / 机甲或货箱 / 地形对照</dd>')
    if(!window.broDesktop)$('guide').insertAdjacentHTML('beforeend','<p>地表图有多个版本时，默认显示重排兵位的版本。导出的 BFC 对应当前画面。战斗节奏里的色带按各路线采样点排列，不能推断经过时间或实际伤害。</p>')
    $('pacingTab').onclick=()=>api.tab(false,true)
    $('paceClear').onclick=()=>$('clean').click()
  }
  function panel(on){
    $('pacingPanel').hidden=!on
    api.toggle($('pacingTab'),on)
  }
  function availability(e,planning){
    $('pacingTab').hidden=!available(e)
    $('pacingTab').disabled=planning
    if(isOpen()&&!available(e))api.tab(true)
  }
  function enter(e,id){
    key=available(e)&&e[id]?.png?id:'new'
    target=null
    profile=e[key]?.routes[0]?.profile||'intact'
  }
  function switchTo(id){
    if(id==='t'&&key==='t')id='a'
    if(!entry?.[id]?.png)return
    if(id==='t'||key==='t')target=null
    key=id
    api.show()
  }
  function location(t,pts){
    target=t
    api.clear()
    api.tab(false,true)
    api.frame(pts)
    api.show()
  }
  function entrance(e){
    const b=entry.new
    const gun=b.stats[e.profile].encounters.find(u=>u.type==='Mook'&&String(u.gun)===String(e.at))
    return gun?b.routes.find(u=>u.profile===e.profile).points[gun.at[0][0]]:e.gate
  }
  function ribbon(){
    $('paceBars').replaceChildren()
    for(const [id,label] of [['t','旧'],['a','A'],['new','B'],['c','C']]){
      if((id==='t'&&key!=='t')||!entry[id]?.stats[profile])continue
      const v=entry[id],stats=v.stats[profile],path=v.routes.find(r=>r.profile===profile)
      const btn=button(window.broDesktop?'路线':label,()=>switchTo(id)),bar=document.createElement('canvas')
      api.toggle(btn,id===key)
      bar.width=960;bar.height=39
      const ctx=bar.getContext('2d'),n=path.points.length
      for(const [k,color,y] of [['fire',red,0],['near',gold,13],['stop',green,26]]){
        ctx.fillStyle=color
        for(const i of stats[k])ctx.fillRect(i*960/n,y,Math.ceil(960/n),11)
      }
      if(target?.point&&key===id&&target.id===id){
        ctx.fillStyle='white'
        ctx.fillRect(target.index*960/n,0,4,39)
      }
      bar.onclick=ev=>{
        ev.stopPropagation()
        const i=Math.min(n-1,Math.floor(n*ev.offsetX/bar.clientWidth))
        key=id
        location({point:path.points[i],index:i,id},[path.points[i]])
      }
      btn.append(bar)
      $('paceBars').append(btn)
    }
    $('pacePoint').textContent=target?.point?'采样点 '+(target.index+1)+'　'+fmt(target.point):'起点 → 终点　按各自的路线采样'
  }
  function update(e,v){
    entry=e
    now=v
    const active=available(e)
    $('paceViews').hidden=!active
    $('old').hidden=$('weapon').hidden=active
    if(!active)return
    if(window.broDesktop)$('paceViews').hidden=true
    else{
      for(const id of ['a','new','c','t']){
        const btn=$('view-'+id)
        btn.hidden=!e[id]
        api.toggle(btn,key===id)
      }
      if(e.c)$('view-c').textContent=e.c.tag==='crate'?'C 货箱':'C 机甲'
      $('view-t').textContent=key==='t'?'T 修订后':'T 旧地形'
    }
    if(!v.stats[profile])profile=v.routes[0]?.profile
    for(const id in profiles){
      $('pace-'+id).disabled=!v.stats[id]
      api.toggle($('pace-'+id),profile===id)
    }
    $('pacingTitle').textContent={a:'A · 初始布置',new:'B · 重排兵位',c:v.tag==='crate'?'C · 移动低箱':'C · 机甲奖励',t:'修订前的地形'}[key]
    $('paceSummary').textContent='A → B 移动 '+e.changes.length+' 名敌人。'+(e.c?(e.c.tag==='crate'?'C 再移动一个低箱。':'C 把一名敌人换成机甲。'):'')
    if(window.broDesktop){
      $('pacingTitle').textContent='沿途交战'
      $('paceSummary').textContent='色带按路线位置排列，表示可能受火、附近敌人和可停脚处。'
    }
    if(v.theme==='Hell'&&!e.a){
      $('pacingTitle').textContent='地狱敌人分布'
      $('paceSummary').textContent='黄带仅表示邻近敌人。未模拟追击、召唤或空中攻击。'
    }
    ribbon()
    const events=$('paceEvents')
    events.replaceChildren()
    for(const [i,event] of e.events.entries()){
      const prev=e.new.stats[event.profile].fire.filter(p=>p<event.j).at(-1)
      const b=button((i+1)+(prev==null?'　初次接战 ':'　火力间歇 ')+fmt(event.rest)+' → '+fmt(event.at),()=>{
        if(key==='t')key='new'
        profile=event.profile
        location({event},[event.rest,event.at,entrance(event)])
      })
      api.toggle(b,event===target?.event)
      events.append(b)
    }
    const mech=v.mech||e.c?.mech
    if(mech){
      const b=button('机甲　'+fmt(mech.lip)+' → '+fmt(mech.mech),()=>{
        if(!v.mech&&e.c)key='c'
        location({mech:true},[mech.lip,mech.mech,mech.target])
      })
      b.id='paceReward'
      api.toggle(b,!!target?.mech)
      events.append(b)
    }
    if(!events.children.length)events.textContent=window.broDesktop?'可点击上方色带查看路线位置。':'本图未发现合适的停脚点。'
    const edits=[]
    for(const r of e.repairs){
      const ladder=r.reason.startsWith('ladder_'),last=edits.at(-1)
      if(ladder&&last?.ladder&&Math.abs(last.x-r.x)<=4&&Math.abs(last.y-r.y)<=2)last.pts.push([r.x,r.y])
      else edits.push({x:r.x,y:r.y,ladder,pts:[[r.x,r.y]]})
    }
    $('paceFixes').hidden=!edits.length
    $('paceRepairs').replaceChildren(...edits.map(r=>button((r.ladder?'梯子 ':'桥面 ')+fmt(r.pts[0]),()=>{
      key=e.a?'a':'new'
      location({repair:r},r.pts)
    })))
    let desc=window.broDesktop?'点击交战位置可放大查看。':'点交战位置放大。按 A / B 可在同一视角对照兵位。'
    if(target?.repair)desc=e.t?'按 T 对比同一位置修订前后的地形。':'已定位到修订处。此图只保存了修订后的地形。'
    if(target?.mech&&mech){
      desc=(v.mech?'从 '+fmt(mech.lip)+(mech.cut.length?' 打开薄顶':'')+' 下落，目标 '+fmt(mech.target)+'。':'切到 C 查看机甲路线。')
      if(mech.pre.length)desc+='接近途中已进入目标射界。'
      if(mech.crossing.length)desc+='入口有兵。'
      if(mech.detour>mech.fast)desc+='这条路比直达终点更远。'
      if(v.tag==='crate')desc+='低箱破坏后可能失效。'
    }
    if(target?.event){
      const ev=target.event
      desc='B 的'+profiles[ev.profile]+'路线从 '+fmt(entrance(ev))+' 进入枪线。'+(ev.before?'A 已有停脚处。':'A 在此缺少连续停脚位置。')
      if(ev.weak.length)desc+='打穿 '+fmt(ev.weak[0])+' 会暴露这里。'
      if(ev.off.length)desc+=ev.off.map(p=>profiles[p]).join('、')+'可绕开此枪线。'
    }
    $('paceDetail').textContent=desc
  }

  function paint({draw,path,route,mode}){
    if(!available(entry)||mode)return
    const ring=([x,y],color,r=.83)=>{
      for(const j of [0,1])draw('circle',{cx:x+.5,cy:now.h-.5-y,r,fill:'none',stroke:j?color:'#111b23','stroke-width':j?.19:.34})
    }
    const cell=([x,y],color)=>draw('rect',{x,y:now.h-1-y,width:1,height:1,fill:color,opacity:.65})
    if(route&&now.stats[route]){
      const pts=now.routes.find(r=>r.profile===route).points
      for(const i of now.stats[route].fire)cell(pts[i],red)
      for(const i of now.stats[route].stop)cell(pts[i],green)
    }
    if(target?.point)ring(target.point,'white',1.1)
    const ev=target?.event
    if(ev){
      ring(ev.rest,green)
      if(key!=='a'&&key!=='t'){
        ring(ev.at,red)
        ring(entrance(ev),gold,.56)
        ev.weak.forEach(p=>cell(p,red))
      }
    }
    if(target?.mech&&now.mech){
      const m=now.mech
      path(m.via,blue)
      path(m.drop,gold,true)
      ring(m.mech,gold)
      ring(m.target,red)
      m.cut.forEach(p=>cell(p,red))
      m.pre.forEach(p=>ring(p,red,.5))
      if(now.tag==='crate')ring(entry.extra[0].new,green)
    }
  }
  function shortcut(k){
    if(!available(entry))return false
    if(!window.broDesktop&&codes[k]){
      switchTo(codes[k])
      return true
    }
    if(k==='r'&&isOpen()){
      api.route(profile)
      return true
    }
    return false
  }
  function link(id,detail){
    if(!available(entry)||!codes[id])return
    switchTo(codes[id])
    if(detail==='reward')$('paceReward')?.click()
    else if(detail?.startsWith('fix'))$('paceRepairs').children[+detail.slice(3)-1]?.click()
    else if(+detail>0)$('paceEvents').children[+detail-1]?.click()
  }
  return {setup,panel,availability,enter,view,update,paint,shortcut,link,isOpen,
    badge:e=>available(e)?'地表 · ':e.new.file?'':'',
    snapshot:()=>({target,profile}),
    restore:s=>{if(s){target=s.target;profile=s.profile}},
    key:()=>key,clear(){target=null;if(available(entry))update(entry,now)},
    caption:v=>v.engine==='pacing'?' · '+({new:'B',a:'A',c:'C',t:'T'}[key]):v.file?'':''}
})()
