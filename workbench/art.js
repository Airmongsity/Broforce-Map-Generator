// Pixel glyphs for controls with no direct counterpart in the level editor.
'use strict';
(() => {
  const icons = {
    history:'M0 3H2V8H7V6H4V4H6V3H12V5H14V11H12V13H6V11H4V10H2V12H4V14H6V15H12V14H14V12H16V4H14V2H12V1H6V2H4V4H2V3ZM8 4H10V8H12V10H8Z',
    lock:'M2 6H4V2H6V0H10V2H12V6H14V15H2ZM6 6H10V2H6ZM7 9H9V12H7Z',
    unlock:'M1 6H8V2H10V0H14V2H16V5H14V2H10V6H13V15H1ZM6 9H8V12H6Z',
    pen:'M1 11L10 2L14 6L5 15H1ZM3 12V13H5ZM11 1L12 0H14L16 2V4L15 5Z',
    lang:'M0 2H5V0H7V2H12V4H10L9 7L7 10L9 12L8 14L6 12L3 15H0L5 10L2 6H4L6 8L8 4H0ZM12 7H14L17 16H15L14 14H11L10 16H8ZM12 12H14L13 9Z',
    power:'M7 1h2v7H7zM4 3h2v2H4v2H3v5h2v1h6v-1h2V7h-1V5h-2V3h2v1h2v2h1v7h-2v1h-2v1H5v-1H3v-1H1V6h1V4h2z',
    keys:'M0 3h16v11H0zM2 5v2h2V5zM5 5v2h2V5zM8 5v2h2V5zM11 5v2h3V5zM2 8v2h2V8zM5 8v2h2V8zM8 8v2h2V8zM11 8v2h3V8zM4 11v1h8v-1z',
    sliders:'M0 3h3V1h4v2h9v2H7v2H3V5H0zM0 11h9V9h4v2h3v2h-3v2H9v-2H0z',
    target:'M7 0h2v2h3v2h2v3h2v2h-2v3h-2v2H9v2H7v-2H4v-2H2V9H0V7h2V4h2V2h3zM4 4v8h8V4zM6 6h4v4H6z',
    dice:'M1 2h1V1h12v1h1v12h-1v1H2v-1H1zM3 3v2h2V3zM11 3v2h2V3zM7 7v2h2V7zM3 11v2h2v-2zM11 11v2h2v-2z',
    check:'M0 7h3v2h2v2h2V9h2V7h2V5h2V3h3v3h-2v2h-2v2h-2v2H8v2H4v-2H2v-2H0z',
    shuffle:'M0 3h4v1h2v2H3V5H0zM0 11h4V9h2V7h2V5h2V3h2V1h1v1h1v1h1v1h1v1h-1v1h-1v1h-1v1h-1V6h-2v2H8v2H6v2H4v1H0zM8 10h2v1h2V9h1v1h1v1h1v1h1v1h-1v1h-1v1h-1v1h-1v-2h-2v-1H8z',
    bolt:'M8 0h6L9 6h5L4 16l2-6H1z',
    map:'M0 4h2V3h2V2h2v1h3v1h2V3h2V2h3v11h-2v1h-2v1h-2v-1H7v-1H5v1H3v1H0zM2 5v8l3-1V4zM7 5v7l3 1V6zM12 6v7l2-1V5z',
    expand:'M1 1h6v2H3v4H1zM9 1h6v6h-2V3H9zM1 9h2v4h4v2H1zM13 9h2v6H9v-2h4z',
    compare:'M0 2h6v2H2v8h4v2H0zM7 0h2v16H7zM10 2h6v12h-6z',
    photo:'M0 2h16v12H0zM2 4v8l4-5 3 3 2-2 3 4V4zM10 5h2v2h-2z',
    code:'M0 7l4-4 2 2-3 3 3 3-2 2-4-4zM7 15H5L9 1h2zM10 5l2-2 4 4v2l-4 4-2-2 3-3z',
    folder:'M0 3h6v1h2v1h8v2H2v1h14l-2 6H0z',
    download:'M6 0h4v6h4l-6 6-6-6h4zM1 11h2v2h10v-2h2v4H1z',
    left:'M3 7h2V5h2V3h2V1h3v3h-2v2H8v4h2v2h2v3H9v-2H7v-2H5V9H3z',
    right:'M13 7h-2V5H9V3H7V1H4v3h2v2h2v4H6v2H4v3h3v-2h2v-2h2V9h2z',
    auto:'M0 11h2V7h2V5h3v3h3V3h4v7h2v4H0z',
    ridge:'M0 12h3V8h3V5h2V2h4v4h2v4h2v4H0z',
    section:'M0 14V8h2V5h3V2h4V5h2V7h2V5h3V14H11V11H6V14ZM1 9v2h5V9zm8-2v2H6V7Z',
    branch:'M0 14V7h3v7zM6 14V2h4v12zM12 14V5h4v9z',
    forma:'M0 14V7h2V5h2V3h8v2h2v2h2v7h-5V9H5v5z',
    underground:'M0 1H16V15H0ZM2 4V7H10V10H4V13H13V5H8V4Z',
    fold:'M0 2h13v2H0zM3 7h13v2H3zM0 12h13v2H0z',
  }
  for(let n=1;n<=3;n++){
    icons['rank'+n]=Array.from({length:n},(_,i)=>'M2 '+(5+2*n-i*4)+'l6-3 6 3v3l-6-3-6 3z').join('')
  }
  window.icon = (el, name) => {
    el.dataset.icon=name
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
    const path=document.createElementNS(svg.namespaceURI,'path')
    svg.setAttribute('viewBox','0 0 16 16')
    path.setAttribute('d',icons[name])
    svg.append(path)
    el.setAttribute('aria-hidden','true')
    el.replaceChildren(svg)
  }
  document.querySelectorAll('[data-icon]').forEach(el=>window.icon(el,el.dataset.icon))

  const ctx=id=>document.getElementById(id).getContext('2d')
  function rect(c,col,x,y,w,h){
    c.fillStyle=col
    c.fillRect(Math.floor(x),Math.floor(y),Math.ceil(w),Math.ceil(h))
  }
  function trees(c,x,y,h,col){
    rect(c,col,x,y-h,1,h)
    for(let j=0;j<h-2;j++){
      const a=Math.floor(j*.23*(1-j%4*.09))
      rect(c,col,x-a,y-h+j,1+a*2,1)
    }
  }
  function panorama(c,sky,cold,near,sun){
    const {width:w,height:h}=c.canvas
    c.imageSmoothingEnabled=false
    for(let y=0;y<h;y++)rect(c,sky[Math.floor(y/h*sky.length)],0,y,w,1)
    if(sun){
      const sx=w*.54
      for(let y=-13;y<14;y++){
        const d=Math.sqrt(175-y*y)
        rect(c,'#ffec9f',sx-d,23+y,2*d,1)
      }
      for(let j=0;j<38;j++){
        const x=(j*37)%w, y=(j*13)%20
        rect(c,y>10?'#f28c46':'#b84938',x,y,6+j%17,1+j%2)
      }
    }
    for(let i=0;i<2;i++)for(let x=0;x<w;x++){
      const y=h*(.55+.19*i)+5*Math.sin(.044*x+2*i)+3*Math.sin(.134*x+2*i)+Math.sin(.323*x)+Math.cos(1.63*x)
      rect(c,i?near:cold,x,y,1,h)
      if(i&&x%3===0)trees(c,x,y+4,6+Math.floor(3*Math.sin(x)),near)
    }
  }
  const art={}
  function silhouette(c,id,pal){
    const [sky,haze,far,near]=pal
    c.fillStyle=sky;c.fillRect(0,0,96,44)
    for(let j=0;j<15;j++){
      c.globalAlpha=(j+1)/15
      rect(c,haze,0,2+2*j,96,44)
    }
    c.globalAlpha=1
    if(id!=='City')for(let y=-6;y<=6;y++){
      const r=Math.round(Math.sqrt(36-y*y))
      rect(c,'#ffedaa',62-r,12+y,1+2*r,1)
    }
    for(let j=0;j<2;j++){
      const ink=j?near:far
      if(id==='City'){
        for(let i=0;i<13;i++){
          const x=8*i-3*j,y=4+(i*19+5*j)%17+j*12
          rect(c,ink,x,y,7,44-y);rect(c,ink,x+2,y-3,1,3)
          for(let t=y+2;t<35;t+=4)rect(c,haze,x+2,t,2,1)
        }
      }else for(let x=0;x<96;x++){
        let y=20+9*j+6*Math.sin(x*.11-j)+2*Math.cos(x*.23)
        if(id==='Desert')y=Math.round(y/4)*4
        if(id==='Hell')y-=Math.pow(.5+.5*Math.sin(x*.29+j),5)*18
        rect(c,ink,x,y,1,44)
        if(id==='BurningJungle'&&x%8===0)trees(c,x,y+5,11+(x*3)%13,ink)
      }
    }
  }
  window.themeButtons=(parent,options)=>{
    const defaults=new Map(Array.from(parent.children,b=>[b.dataset.value,b]))
    parent.classList.add('biomes')
    const buttons=[]
    for(const [id,entry]of Object.entries(options)){
      let b=defaults.get(id)
      if(!b){
        b=defaults.get('Forest').cloneNode(true)
        b.title=b.dataset.value=id
        const tile=b.querySelector('canvas')
        tile.id=id.toLowerCase()
        silhouette(tile.getContext('2d'),id,entry.palette)
      }
      b.querySelector('span').textContent=entry.label
      buttons.push(b)
    }
    parent.replaceChildren(...buttons)
  }
  window.previewSky=(c,jungle,id)=>{
    const palette=window.broThemes?.[id]?.palette
    const {width,height}=c.canvas
    if(palette&&id!=='Forest'&&id!=='Jungle'){
      c.drawImage(document.getElementById(id.toLowerCase()),0,0,width,height)
      return
    }
    const sky=c.createLinearGradient(0,0,0,height)
    sky.addColorStop(0,jungle?'#b15734':'#23648c')
    sky.addColorStop(.73,jungle?'#f5b969':'#77c8e1')
    sky.addColorStop(1,jungle?'#857154':'#286481')
    c.save()
    c.fillStyle=sky
    c.fillRect(0,0,width,height)
    // Faint parallax behind the routes, in the same palette as the theme choices.
    if(!jungle&&art.pines?.naturalWidth){
      c.globalAlpha=.44
      c.drawImage(art.pines,0,height*.1,width,height*.9)
    }
    for(let j=0;j<2;j++){
      c.globalAlpha=j?.46:.28
      const color=jungle?'#40382e':'#174561'
      for(let x=0;x<width;x+=4){
        const y=Math.round(height*(.56+.175*j)+52*Math.sin(x*.011+2*j)+34*Math.cos(.024*x)+9*Math.cos(x*.345))
        rect(c,color,x,y,4,height-y)
        if(x%24===0){
          const h=54+31*Math.sin(x*7)+11*Math.cos(x*.05)
          if(jungle&&art.palm?.naturalWidth)c.drawImage(art.palm,x-15,y-h,Math.round(h*.56),h+30)
          else if(!jungle)trees(c,x,y+9,h,color)
        }
      }
    }
    c.restore()
  }
  function landscapes(){
    const header=ctx('horizon'), forest=ctx('forest'), jungle=ctx('jungle')
    panorama(header,['#773042','#ac4041','#de5835','#fc8236','#ffa847','#ffbf58','#ffd66a','#ffe28c'],'#a23d35','#492638',true)
    for(let x=0;x<560;x+=4)trees(header,x,43,10+7*Math.cos(.062*x)+3*Math.sin(x),'#131922')
    for(let x=0;x<560;x++)rect(header,'#131922',x,39+3*Math.cos(.062*x+3),1,8)
    if(art.heli){
      header.drawImage(art.heli,275,8,54,24)
      rect(header,'#1a1b20',283,8,55,1)
      rect(header,'#1a1b20',306,8,3,3)
    }
    panorama(forest,['#54b9ea','#6cd5fa','#93e4ff','#acf6ff'],'#4d9ec2','#33769b')
    if(art.pines)forest.drawImage(art.pines,0,2,96,45)
    for(const x of [2,10,14,73,80,90])trees(forest,x,45,25+12*Math.sin(x),'#163947')
    panorama(jungle,['#e9904e','#ffc05d','#ffe07f','#fdec98'],'#ab7c40','#456644')
    for(let i=0;i<25;i++){
      const x=(i*31)%96, y=27+Math.sin(i*2)*5
      rect(jungle,'#214837',x,y,7,26)
      rect(jungle,'#326034',x+1,y-2,5,4)
    }
    if(art.palm)for(const [x,y,w,h] of [[4,2,23,42],[66,10,18,33],[78,0,26,45],[24,14,18,32]])jungle.drawImage(art.palm,x,y,w,h)
  }
  landscapes()
  if(location.protocol==='http:'){
    fetch('skin.json').then(res=>res.json()).then(async frames=>{
      const root=document.documentElement
      for(const [key,url] of Object.entries(frames)){
        if(['Hudson','Grotesk','BroHan'].includes(key)){
          const bytes=Uint8Array.from(atob(url),ch=>ch.charCodeAt(0))
          const face=new FontFace(key,bytes,{weight:'700'})
          face.load().then(font=>document.fonts.add(font)).catch(()=>{})
          continue
        }
        root.style.setProperty('--bf-'+key,'url("'+url+'")')
        if(['heli','pines','palm'].includes(key)){
          art[key]=new Image()
          art[key].src=url
        }
      }
      if(frames.selector)root.classList.add('selector')
      if(frames.fist)root.classList.add('fist')
      if(frames.wall&&frames.mech)root.classList.add('sprites')
      await Promise.all(Object.values(art).map(i=>i.decode()))
      landscapes()
    }).catch(()=>{/* Local skin is optional. */})
  }
})()
