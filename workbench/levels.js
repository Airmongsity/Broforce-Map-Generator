'use strict'
// Only the Windows host owns a physical Levels directory and native folder action.
if(window.broDesktop){
  for(const item of $('guide').querySelectorAll('dt')){
    if(item.textContent==='B / W / M'){item.nextElementSibling.remove();item.remove()}
  }
  $('language').insertAdjacentHTML('beforebegin','<button id="openExisting">打开地图</button>')
  $('files').insertAdjacentHTML('beforeend','<button id="levelsFolder" title="打开程序旁的 Levels 文件夹">打开 Levels</button>')
  document.body.insertAdjacentHTML('beforeend', '<dialog id="levelsBrowser" aria-labelledby="levelsTitle">'+
    '<div class="row"><h2 id="levelsTitle">Levels · 本地地图</h2><div class="grow"></div>'+
    '<button id="scanLevels">刷新</button><button id="browseFolder">打开文件夹</button>'+
    '<button id="closeBrowser" aria-label="关闭">×</button></div>'+
    '<div class="levelControls"><select id="levelFile" aria-label="战役"></select>'+
    '<select id="levelNumber" aria-label="关卡"></select><button id="readLevel" disabled>查看地图</button></div>'+
    '<div id="levelInfo" role="status"></div><div id="levelFrame" hidden><img id="filePreview" alt="关卡预览"></div></dialog>')
  const box=$('levelsBrowser'),files=$('levelFile'),levels=$('levelNumber'),open=$('readLevel')
  let currentGroup=null,serial=0
  function folder(){window.chrome.webview.postMessage('levels')}
  $('levelsFolder').onclick=$('browseFolder').onclick=folder
  $('closeBrowser').onclick=()=>box.close()
  function message(msg){$('levelInfo').textContent=msg}
  function clear(){
    $('levelFrame').hidden=true
    $('filePreview').classList.remove('enlarged')
    $('filePreview').removeAttribute('src')
  }
  box.onclose=()=>{serial++;clear()}
  $('filePreview').onclick=()=>$('filePreview').classList.toggle('enlarged')
  async function listLevels(){
    const id=++serial
    currentGroup=null
    levels.replaceChildren()
    open.disabled=true
    clear()
    if(!files.value)return
    message('正在读取关卡…')
    try{
      const result=await post('levels',{id:files.value})
      if(serial!==id)return
      currentGroup=result.group
      const choices=result.levels||[{...currentGroup.entries[0].new,level:1}]
      levels.replaceChildren(...choices.map(v=>new Option('第 '+v.level+' 关 · '+v.theme+' · '+v.w+' × '+v.h,v.level)))
      levels.disabled=choices.length<=1
      open.disabled=false
      open.textContent=currentGroup?'打开地图':'预览关卡'
      message(currentGroup?'已有生成记录，可以查看路线和布置。':'外部战役只读预览，点击图片切换原尺寸。')
    }catch(err){if(serial===id)message(err.message)}
  }
  levels.onchange=clear
  files.onchange=listLevels
  async function scan(){
    const id=++serial
    open.disabled=true
    clear()
    message('正在查找本地战役…')
    const name=files.selectedOptions[0]?.textContent
    try{
      const data=await post('levels',{})
      if(serial!==id)return
      files.replaceChildren(...data.files.map(x=>new Option(x.name,x.id,false,x.name===name)))
      if(!data.files.length){
        levels.replaceChildren()
        message('Levels 里还没有地图。生成一张，或将 .bfc 放入文件夹后点刷新。')
        return
      }
      await listLevels()
    }catch(err){if(serial===id)message(err.message)}
  }
  $('openExisting').onclick=()=>{box.showModal();scan()}
  $('scanLevels').onclick=scan
  open.onclick=async()=>{
    if(currentGroup){
      const file=currentGroup.entries[0].new.file
      if(!timeline.some(x=>x.e.new.file===file)){state.push(currentGroup);filmstrip()}
      box.close()
      go(timeline.findIndex(x=>x.e.new.file===file))
      return
    }
    const id=++serial
    open.disabled=files.disabled=levels.disabled=$('scanLevels').disabled=true
    message('正在渲染关卡…')
    try{
      const v=await post('levels',{id:files.value,level:+levels.value})
      if(id!==serial)return
      if(v.group){await listLevels();return}
      $('filePreview').src=v.png
      $('levelFrame').hidden=false
      message('只读 · '+v.theme+' · '+v.w+' × '+v.h+' · 点击图片切换原尺寸')
    }catch(err){if(id===serial)message(err.message)}
    finally{
      open.disabled=files.disabled=$('scanLevels').disabled=false
      levels.disabled=levels.options.length<=1
    }
  }
}
