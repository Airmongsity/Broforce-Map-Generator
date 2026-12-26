'use strict'
// Only display names change. Never translate identifiers or saved parameters.
const terminology=(()=>{
  const defaults={theme:'both',objects:'en',units:'both'}
  const names={Forest:'森林',Jungle:'丛林',Desert:'沙漠',City:'城市',Hell:'地狱',
    MookDoor:'出兵门',WallOfGuns:'枪墙',Mook:'兵位'}
  const soldiers={0:'步兵',1:'自爆兵',2:'盾兵',3:'机枪兵',4:'侦察兵',5:'军犬',6:'机甲',7:'掷弹兵',8:'火箭兵',9:'忍者',10:'喷气兵',11:'异形寄生兵',12:'剥皮兵',13:'固定机枪',14:'喷气火箭兵',15:'蛇',16:'警戒员',17:'强化步兵',18:'宝藏兵',19:'强化重兵',20:'精英重兵',21:'科学家',22:'棕色机甲',23:'重型自爆兵','-1':'随机点'}
  const categories={theme:['环境主题','Forest','森林'],objects:['战斗装置','WallOfGuns','枪墙'],units:['兵种与编号','Mook [6]','机甲']}
  for(const [id,item] of Object.entries(window.broThemes||{}))names[id]=item.label
  const choices={en:'原文',both:'双语',zh:'中文'}
  const storage='brogen.terms.v1'
  let stored=window.termOptions
  if(!window.ticket){
    try{stored=JSON.parse(localStorage.getItem(storage))}catch{}
  }
  let options={...defaults},draft
  for(const k of Object.keys(defaults))if(Object.hasOwn(choices,stored?.[k]))options[k]=stored[k]
  const format=(how,en,zh)=>!zh||how==='en'?en:how==='zh'?zh:en+' '+zh
  function name(en){
    const k=en==='Mook'?'units':['MookDoor','WallOfGuns'].includes(en)?'objects':'theme'
    return format(options[k],en,names[en])
  }
  function unit(n){
    const en='Mook ['+n+']',zh=soldiers[n]
    return options.units==='zh'&&zh?zh+' ['+n+']':format(options.units,en,zh)
  }
  function batch(s){
    const prefix=s.split(' · ')[0]
    const key=Object.keys(window.broThemes||{Forest:1,Jungle:1}).find(t=>names[t]===prefix)
    return key?name(key)+s.slice(prefix.length):s
  }
  function apply(){
    for(const el of document.querySelectorAll('[data-term]'))el.textContent=name(el.dataset.term)
    for(const el of document.querySelectorAll('#theme button'))el.querySelector('span').textContent=name(el.dataset.value)
    document.body.dataset.objects=options.objects
  }
  function setup($,save,refresh){
    const dialog=$('terms')
    const rows=[]
    function render(){
      for(const {id,example,buttons} of rows){
        const [,en,zh]=categories[id]
        example.textContent=format(draft[id],en,zh)+(id==='units'&&draft[id]==='zh'?' [6]':'')
        for(const b of buttons.children){
          const active=draft[id]===b.value
          b.classList.toggle('on',active)
          b.setAttribute('aria-pressed',String(active))
        }
      }
    }
    for(const [id,[title]] of Object.entries(categories)){
      const row=document.createElement('section'),heading=document.createElement('h2')
      const example=document.createElement('small'),buttons=document.createElement('div')
      buttons.className='row'
      buttons.setAttribute('role','group')
      buttons.setAttribute('aria-label',title)
      heading.append(title,example)
      for(const [key,value] of Object.entries(choices)){
        const b=document.createElement('button')
        b.value=key
        b.textContent=value
        b.onclick=()=>{draft[id]=key;render()}
        buttons.append(b)
      }
      rows.push({id,example,buttons})
      row.append(heading,buttons)
      $('termChoices').append(row)
    }
    $('language').onclick=()=>{
      draft={...options}
      $('termError').textContent=''
      render()
      dialog.showModal()
    }
    $('cancelTerms').onclick=()=>dialog.close()
    $('defaults').onclick=()=>{draft={...defaults};render()}
    $('saveTerms').onclick=async()=>{
      const next={...draft}
      $('saveTerms').disabled=true
      try{
        if(window.ticket)await save('preferences',next)
        else localStorage.setItem(storage,JSON.stringify(next))
        options=next
        apply()
        refresh()
        dialog.close()
      }catch{
        $('termError').textContent='未保存。请等渲染结束后重试，并检查本地存储权限。'
      }finally{$('saveTerms').disabled=false}
    }
    apply()
  }
  return {name,unit,batch,setup}
})()
