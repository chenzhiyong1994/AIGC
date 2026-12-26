'use strict'
const $ = id => document.getElementById(id)
const clone = value => JSON.parse(JSON.stringify(value))
const bound = (x,a,b) => Math.min(b,Math.max(a,x))
const round = x => Math.round(x*10)/10
const ratio = rate => {const [n,d=1]=rate.split('/');return Number(n)/Number(d)}
const fps=ratio(model.rate)
const assets=new Map(model.assets.map(a=>[a.id,{...a,fps:ratio(a.rate)}]))
const base=new Map(model.shots.map(s=>[s.id,s]))
const defaults={x:50,y:87,size:4.8}
const available = s => Math.floor((assets.get(s.asset).frames-s.sourceStart)*fps/assets.get(s.asset).fps+1e-8)
const needed = s => Math.ceil(s.length*assets.get(s.asset).fps/fps-1e-8)
const sourceFrame = (s,i) => s.sourceStart+Math.floor(i*assets.get(s.asset).fps/fps+1e-8)
const at = (items,i) => items.slice(0,i).reduce((n,s)=>n+s.length,0)
const format = f => new Date(f/fps*1000).toISOString().slice(14,23)
// JSON key order is incidental. Array indices still encode shot order.
function equals(a,b){
  if(a===b)return true
  if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false
  const keys=Object.keys(a)
  return keys.length===Object.keys(b).length && keys.every(k=>Object.hasOwn(b,k)&&equals(a[k],b[k]))
}
const toggle = (id,enabled)=>$(id).setAttribute('aria-pressed',String(enabled))
const note = (msg='')=>$('message').textContent=msg
const query = new URLSearchParams(location.hash.slice(1))
let draft=clone(model.initial), selected=base.has(query.get('shot'))?query.get('shot'):draft.shots[0].id
let local=0, original=false, playing=false, looping=false, guides=false, dragging=false
let pending=null, exportBusy=false, raf=0, currentAsset=null, focusBefore=null
const undo=[], redo=[]
const rows=()=>original?model.shots:draft.shots
const idx=()=>rows().findIndex(s=>s.id===selected)
const shot=()=>rows()[idx()]
const video=$('film')
const title=model.title
document.title=title+' · 镜头工作台'
$('title').textContent=title
$('meta').textContent=model.width+' × '+model.height+'　'+Number(fps.toFixed(3))+' fps'
$('tip').textContent=model.font?'拖动画面中的字幕，或输入中心坐标。导出字体 '+model.font:'该工程未设置字体。请用 --font 指定后再加字幕。'
$('offline').hidden=model.live
$('launch').textContent=model.live?'已连接本机渲染。点击「导出 MP4」，结果放在本工程的 exports 子目录中。':'在工程目录双击「启动渲染.cmd」，或从仓库执行 shot_lab.py serve 编辑器目录 --open。'
$('export').textContent=model.live?'导出 MP4':'导出方式'
function btn(id,click){$(id).addEventListener('click',click)}
function checked(data) {
  if(!data || data.version!==1 || data.base!==model.base || !Array.isArray(data.shots) ||
     data.shots.length!==base.size || Object.keys(data).length!==3) throw Error('修改单与当前工程不符')
  const remaining=new Set(base.keys())
  for(const s of data.shots) {
    if(!s || !remaining.delete(s.id) || !assets.has(s.asset) ||
       Object.keys(s).some(k=>!['id','asset','length','sourceStart','caption','captionStyle'].includes(k)))
      throw Error('镜头或素材标识无效')
    if(!Number.isSafeInteger(s.sourceStart)||s.sourceStart<0 || !Number.isSafeInteger(s.length)||s.length<1||s.length>available(s))
      throw Error(s.id+' 的取材范围无效')
    if(typeof s.caption!=='string' || s.caption.length>512 || s.caption.split('\n').length>6 ||
       (s.caption && (!model.font || !s.caption.trim() || /[\x00-\x09\x0b-\x1f]/.test(s.caption)))) throw Error('请检查 '+s.id+' 的字幕和字体')
    if('captionStyle' in s){
      const a=s.captionStyle
      if(!a || typeof a!=='object' || Array.isArray(a) || Object.keys(a).some(k=>!Object.hasOwn(defaults,k)||!Number.isFinite(a[k])||
         (k==='size' ? a[k]<1||a[k]>15 : a[k]<0||a[k]>100))) throw Error('请检查 '+s.id+' 的字幕位置和字号')
    }
  }
  return data
}

function capture(){return {draft:clone(draft),selected,local}}
function saveStep(previous) {
  if(equals(previous.draft,draft))return
  undo.push(previous)
  if(undo.length>80)undo.shift()
  redo.length=0
  historyState()
}
function historyState() {
  $('undo').disabled=!undo.length
  $('redo').disabled=!redo.length
  $('revert').disabled=equals(draft.shots,model.shots)
}
function restore(record) {
  pause()
  original=false
  draft=record.draft
  selected=record.selected
  local=record.local
  refresh()
}
function edit(fn){
  if(original)return
  pause()
  const previous=capture()
  try{
    fn(shot())
    checked(draft)
    saveStep(previous)
    note()
  }catch(e){
    draft=previous.draft
    note(e.message)
  }
  refresh()
}
btn('undo',()=>{if(undo.length){redo.push(capture());restore(undo.pop())}})
btn('redo',()=>{if(redo.length){undo.push(capture());restore(redo.pop())}})
btn('reset',()=>edit(()=>{draft.shots[idx()]=clone(base.get(selected))}))
btn('revert',()=>{original=false; edit(()=>{draft.shots=clone(model.shots)})})
btn('load',()=>$('file').click())
$('file').onchange=async e=>{
  try {
    const file=e.target.files[0]
    if(!file)return
    if(file.size>1048576)throw Error('修改单过大')
    const obj=checked(JSON.parse((await file.text()).replace(/^\uFEFF/,'')))
    const previous=capture()
    restore({draft:obj,selected:obj.shots.find(s=>!equals(s,base.get(s.id)))?.id??obj.shots[0].id,local:0})
    saveStep(previous)
    note('修改单已读入，可撤销。')
  }catch(err){note('载入失败　'+err.message)}
  e.target.value=''
}
btn('save',()=>{
  try{
    const data=JSON.stringify(checked(draft),null,2)
    const a=document.createElement('a')
    a.download='shots-'+model.base.slice(0,8)+'.json'
    a.href=URL.createObjectURL(new Blob([data],{type:'application/json'}))
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }catch(e){note(e.message)}
})
function help(){
  $('help').hidden=!$('help').hidden
  if(!$('help').hidden)$('help').scrollIntoView({block:'nearest'})
}
btn('instructions',help)
btn('export',async()=>{
  if(!model.live)return help()
  if(original||exportBusy)return
  exportBusy=true
  pause()
  $('export').disabled=true
  $('export').textContent='导出中…'
  note('正在从原素材渲染并解码核验。请保持本机服务运行。')
  try {
    const submitted=JSON.stringify(checked(draft))
    const res=await fetch('export',{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'1'},body:submitted})
    const body=await res.json()
    if(!res.ok)throw Error(body.error || '请核对修改单')
    note((submitted!==JSON.stringify(draft)?'已导出点击时的版本，之后的改动未包含。':'')+
      '已导出 '+body.frames+' 帧，复用 '+body.reused.length+' / '+draft.shots.length+' 镜。保存于 exports/'+body.revision+'　')
    const a=document.createElement('a')
    a.href=body.url
    a.textContent='打开 MP4 ↗'
    a.target='_blank'
    a.rel='noopener'
    $('message').append(a)
  } catch(e) {note('导出未确认，请检查 exports 目录和本机窗口。'+e.message)}
  finally {exportBusy=false;$('export').disabled=original;$('export').textContent='导出 MP4'}
})

function paintCaption() {
  const s=shot(), style={...defaults,...s.captionStyle}, el=$('subtitle')
  el.hidden=!s.caption
  el.textContent=s.caption
  el.style.left=style.x+'%'
  el.style.top=style.y+'%'
  el.style.fontSize=$('scene').clientHeight*style.size/100+'px'
  el.style.pointerEvents=original?'none':'auto'
  el.tabIndex=original?-1:0
  $('guides').hidden=!guides && !dragging
  const rect=$('scene').getBoundingClientRect(), b=el.getBoundingClientRect()
  const mx=rect.width*.04,my=rect.height*.04
  const danger=b.left<rect.left+mx||b.right>rect.right-mx||b.top<rect.top+my||b.bottom>rect.bottom-my||b.height>rect.height*.30
  $('risk').textContent=s.caption&&danger?'字幕可能越出安全区，建议移入虚线框、分行或调小字号。':''
}
function resize(){
  const width=Math.min($('canvas').clientWidth,Math.max(270,Math.min(620,innerHeight*.56))*model.width/model.height)
  Object.assign($('scene').style,{width:width+'px',aspectRatio:model.width+'/'+model.height})
  paintCaption()
}
new ResizeObserver(resize).observe($('canvas'))
window.addEventListener('resize',resize)
function summary(){
  const changed=[], affected=new Set(), overlaps=[]
  draft.shots.forEach((s,i)=>{
    if(!equals(s,model.shots[i])){
      changed.push(s.id)
      if(i)affected.add(draft.shots[i-1].id)
      if(i+1<draft.shots.length)affected.add(draft.shots[i+1].id)
    }
    for(const prev of draft.shots.slice(0,i)) if(prev.asset===s.asset){
      const span=Math.min(prev.sourceStart+needed(prev),s.sourceStart+needed(s))-Math.max(prev.sourceStart,s.sourceStart)
      if(span>0)overlaps.push(prev.id+' 与 '+s.id+' 重叠 '+span+' 源帧')
    }
  })
  const neighbors=[...affected].filter(id=>!changed.includes(id))
  const delta=at(draft.shots)-at(model.shots)
  const parts=[changed.length?'已改 '+changed.length+' 镜':'尚未改动',delta?'总长 '+(delta>0?'+':'')+delta+' 帧':'总长不变']
  if(neighbors.length)parts.push('复看相邻镜头 '+neighbors.join('、'))
  if(overlaps.length)parts.push('同源取材　'+overlaps.join('，'))
  if(model.audio)parts.push('预览静音，导出沿用原音轨，请复听同步')
  $('summary').textContent=parts.join('　·　')
  $('summary').className=overlaps.length?'warn':'dim'
}
let dragKey=null
function moveTo(i){
  edit(()=>{
    const a=draft.shots
    if(i>=0 && i<a.length && i!==idx())a.splice(i,0,a.splice(idx(),1)[0])
  })
}
function timeline(){
  const strip=$('strip')
  const list=rows()
  // Input change/blur fires between pointerdown and click. Keep the target
  // button and its children mounted when editing a field on another shot.
  const buttons=Array.from(strip.querySelectorAll('button'))
  const keep=buttons.length===list.length && list.every((s,i)=>s.id===buttons[i].dataset.id)
  if(!keep)strip.replaceChildren()
  const total=at(list)
  $('seek').max=total-1
  $('total').textContent=list.length+' 镜　'+total+' 帧　'+format(total)
  list.forEach((s,i)=>{
    const meta=model.meta[s.id],button=keep?buttons[i]:document.createElement('button')
    button.className='shot'+(!original&&!equals(s,model.shots[i])?' modified':'')
    button.style.width=bound(40+60*s.length/fps,87,250)+'px'
    button.title=meta.label+'　'+s.length+' 帧'
    button.dataset.id=s.id
    button.draggable=!original
    const img=button.querySelector('img') || document.createElement('img')
    img.alt=''
    const source=base.get(s.id).asset===s.asset?s:model.shots.find(r=>r.asset===s.asset)
    const src=model.media+model.meta[source.id].thumb
    if(img.getAttribute('src')!==src)img.src=src
    const label=button.querySelector('b') || document.createElement('b')
    label.textContent=s.id
    const duration=button.querySelector('i') || document.createElement('i')
    duration.textContent=(s.length/fps).toFixed(2)+'s'
    if(keep)return
    button.append(img,label,duration)
    button.onclick=()=>choose(i)
    button.ondragstart=e=>{
      pause()
      dragKey=s.id
      e.dataTransfer.setData('text/plain',s.id)
      e.dataTransfer.effectAllowed='move'
    }
    button.ondragover=e=>{if(dragKey){e.preventDefault();button.classList.add('drop')}}
    button.ondragleave=()=>button.classList.remove('drop')
    button.ondragend=()=>{dragKey=null;strip.querySelectorAll('.drop').forEach(el=>el.classList.remove('drop'))}
    button.ondrop=e=>{
      e.preventDefault()
      if(!dragKey || original)return
      selected=dragKey
      local=0
      dragKey=null
      moveTo(i)
    }
    strip.append(button)
  })
  if(keep)return
  const head=document.createElement('div')
  head.id='head'
  strip.append(head)
}
function fields(){
  const s=shot(), i=idx(), a=assets.get(s.asset)
  $('key').textContent=s.id+'　·　第 '+(i+1)+' / '+rows().length+' 镜'
  $('label').textContent=model.meta[s.id].label
  $('in').value=s.sourceStart
  $('length').value=s.length
  $('caption').value=s.caption
  $('asset').value=s.asset
  for(const el of document.querySelectorAll('aside input,aside textarea,aside button:not(#guide),aside select'))el.disabled=original
  for(const key of ['x','y','size']){
    $(key).value=s.captionStyle?.[key]??defaults[key]
    $(key).disabled=original || !s.caption
  }
  $('caption').disabled=original || !model.font
  $('reset').disabled=original || equals(s,base.get(s.id))
  $('range').textContent='取 '+s.sourceStart+'–'+(s.sourceStart+needed(s)-1)+' / '+a.frames+' 帧　·　'+(s.length/fps).toFixed(3)+' 秒'
  $('prev').disabled=i===0
  $('next').disabled=i===rows().length-1
  $('earlier').disabled=original||i===0
  $('later').disabled=original||i===rows().length-1
  $('export').disabled=exportBusy||original
  toggle('baseView',original)
  toggle('editView',!original)
  const buttons=$('strip').querySelectorAll('button')
  buttons.forEach((b,j)=>b.setAttribute('aria-pressed',String(j===i)))
  const b=buttons[i], rail=$('rail')
  if(b.offsetLeft<rail.scrollLeft||b.offsetLeft+b.offsetWidth>rail.scrollLeft+rail.clientWidth){
    rail.scrollLeft=b.offsetLeft-rail.clientWidth*.38
  }
  paintCaption()
  historyState()
}
function playhead(){
  const s=shot(), i=idx(), n=at(rows(),i)+local
  $('clock').textContent=(original?'原剪':'试剪')+'　源帧 '+sourceFrame(s,local)+'　·　静音代理'
  $('seek').value=n
  $('time').textContent=format(n)+'　F'+n
  const b=$('strip').children[i]
  $('head').style.left=(b.offsetLeft+b.offsetWidth*local/s.length)+'px'
}
function pause(){
  playing=false
  video.pause()
  cancelAnimationFrame(raf)
  $('play').textContent='▶ 播放'
}
function sync(){
  const s=shot(), a=assets.get(s.asset)
  local=bound(local,0,s.length-1)
  playhead()
  if(currentAsset!==a.id){
    currentAsset=a.id
    $('loadError').hidden=true
    video.src=model.media+a.src
  }
  pending=(sourceFrame(s,local)+.35)/a.fps
  if(video.readyState>=1)seekMedia()
}
function seekMedia(){
  if(pending===null)return
  video.currentTime=pending
  pending=null
  if(playing)resume()
}
video.onloadedmetadata=seekMedia
video.onerror=()=>{pause();$('loadError').hidden=false}
video.onended=()=>{if(playing)advance()}
function advance(){
  if(looping){local=0}
  else if(idx()===rows().length-1){pause();local=shot().length-1}
  else {selected=rows()[idx()+1].id;local=0;fields()}
  sync()
}
function tick(){
  if(!playing || video.ended)return
  if(video.readyState>=2 && !video.seeking && pending===null){
    const s=shot(), a=assets.get(s.asset)
    const f=Math.floor((video.currentTime-s.sourceStart/a.fps)*fps+1e-5)
    if(f>=s.length){advance();return}
    local=bound(f,0,s.length-1)
    playhead()
  }
  raf=requestAnimationFrame(tick)
}
function resume(){
  video.playbackRate=Number($('speed').value)
  video.play().catch(e=>{if(e.name!=='AbortError'){pause();note('播放失败，请检查媒体文件。')}})
  cancelAnimationFrame(raf)
  raf=requestAnimationFrame(tick)
}
function play(){
  if(playing){pause();sync();return}
  if(local===shot().length-1 && (looping||idx()===rows().length-1)){
    if(!looping)selected=rows()[0].id
    local=0
    fields()
  }
  playing=true
  $('play').textContent='Ⅱ 暂停'
  sync()
}
function choose(i,position=0){
  if(i<0||i>=rows().length)return
  pause()
  selected=rows()[i].id
  local=position
  fields()
  sync()
}
function seek(frame){
  const list=rows()
  let t=bound(frame,0,at(list)-1), i=0
  while(t>=list[i].length)t-=list[i++].length
  choose(i,t)
}
function refresh(){
  timeline()
  fields()
  summary()
  sync()
}
function compare(flag){
  pause()
  const moment=at(rows(),idx())+local
  original=flag
  timeline()
  seek(moment)
  summary()
}
btn('play',play)
btn('back',()=>seek(at(rows(),idx())+local-1))
btn('forth',()=>seek(at(rows(),idx())+local+1))
btn('prev',()=>choose(idx()-1))
btn('next',()=>choose(idx()+1))
btn('earlier',()=>moveTo(idx()-1))
btn('later',()=>moveTo(idx()+1))
btn('baseView',()=>compare(true))
btn('editView',()=>compare(false))
btn('guide',()=>{guides=!guides;toggle('guide',guides);paintCaption()})
btn('loop',()=>{looping=!looping;toggle('loop',looping)})
$('seek').oninput=e=>seek(e.target.valueAsNumber)
$('speed').onchange=()=>video.playbackRate=Number($('speed').value)
for(const a of assets.values())$('asset').append(new Option(a.id+' · '+a.name,a.id))
$('asset').onchange=e=>edit(s=>{s.asset=e.target.value;s.sourceStart=0})
function setFrames(key,number){
  const field=key==='in'?'sourceStart':'length'
  edit(s=>{s[field]=number})
}
for(const key of ['in','length']) $(key).onchange=e=>setFrames(key,e.target.valueAsNumber)
for(const b of document.querySelectorAll('[data-nudge]')){
  const [k,by]=b.dataset.nudge.split(',')
  b.onclick=()=>setFrames(k,$(k).valueAsNumber+Number(by))
}
function style(s,key,value){
  s.captionStyle={...defaults,...s.captionStyle,[key]:value}
}
for(const key of ['x','y','size']) $(key).onchange=e=>edit(s=>style(s,key,e.target.valueAsNumber))
const text=$('caption')
text.onfocus=()=>{pause();focusBefore=capture()}
text.oninput=()=>{
  const s=shot()
  s.caption=text.value
  if(s.caption && !s.captionStyle) s.captionStyle={...defaults}
  if(!s.caption)delete s.captionStyle
  paintCaption()
}
text.onblur=()=>{
  if(!focusBefore)return
  try{
    checked(draft)
    saveStep(focusBefore)
  }catch(e){
    draft=focusBefore.draft
    note(e.message)
  }
  focusBefore=null
  refresh()
}
const sub=$('subtitle')
function place(x,y){
  const s=shot(), rect=$('scene').getBoundingClientRect(),box=sub.getBoundingClientRect()
  const mx=Math.min(50,5+50*box.width/rect.width),my=Math.min(50,5+50*box.height/rect.height)
  s.captionStyle={...defaults,...s.captionStyle,x:round(bound(x,mx,100-mx)),y:round(bound(y,my,100-my))}
  $('x').value=s.captionStyle.x
  $('y').value=s.captionStyle.y
  paintCaption()
}
sub.onpointerdown=e=>{
  if(original || dragging || e.button!==0)return
  pause()
  sub.setPointerCapture(e.pointerId)
  sub.classList.add('drag')
  const before=capture(), pos={...defaults,...shot().captionStyle}, rect=$('scene').getBoundingClientRect()
  dragging=true
  function move(v){
    if(dragging && e.pointerId===v.pointerId)place(pos.x+100*(v.clientX-e.clientX)/rect.width,pos.y+100*(v.clientY-e.clientY)/rect.height)
  }
  function end(v){
    if(!dragging||v.pointerId!==e.pointerId)return
    if(v.type==='pointerup')move(v)
    dragging=false
    sub.classList.remove('drag')
    saveStep(before)
    refresh()
  }
  sub.onpointermove=move
  sub.onpointerup=end
  sub.onlostpointercapture=end
}
sub.onkeydown=e=>{
  if(original)return
  if(e.key==='Enter'){text.focus();return}
  const by=e.shiftKey?2:.5
  const dx=({ArrowLeft:-by,ArrowRight:by})[e.key]||0,dy=({ArrowUp:-by,ArrowDown:by})[e.key]||0
  if(dx||dy){
    e.preventDefault()
    e.stopPropagation()
    edit(s=>{const p={...defaults,...s.captionStyle};place(p.x+dx,p.y+dy)})
  }
}
window.addEventListener('keydown',e=>{
  if(e.altKey || e.isComposing || dragging || ['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName))return
  if((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==='z'){
    e.preventDefault()
    $(e.shiftKey?'redo':'undo').click()
    return
  }
  if(e.ctrlKey || e.metaKey || (e.key===' ' && e.target.tagName==='BUTTON'))return
  const target=({' ':'play',ArrowLeft:'back',ArrowRight:'forth',l:'loop',L:'loop'})[e.key]
  if(target){e.preventDefault();$(target).click()}
})
checked(draft)
if(Number.isSafeInteger(Number(query.get('offset'))))local=Number(query.get('offset'))
resize()
refresh()
