<script setup lang="ts">
import { ref,computed,onMounted,onBeforeUnmount } from 'vue'
interface ItineraryItem { visited?:boolean; rating?:number|null; note?:string; placeId?:string; estimatedCostCents?:number; costCategory?:string; id:string; attractionId:string; order:number; durationMinutes:number }
interface DayPlan { id:string; dayIndex:number; startMinutes:number; endMinutes:number; items:ItineraryItem[]; expenses:{id:string;name:string;amountCents:number}[] }
interface Trip { id:string; name:string; startDate:string; dayCount:number; budgetLimitCents:number; revision:number; days:DayPlan[] }
interface Spot { type?:string; sourceNote?:string; id:string; name:string; ticketCents:number; defaultDurationMinutes?:number; category?:string; image?:string; description?:string; openMinutes?:number; closeMinutes?:number }
const trips=ref<Trip[]>([]), spots=ref<Spot[]>([]), trip=ref<Trip|null>(null), selected=ref(0)
const placeType=ref('all')
const query=ref(''), category=ref('全部'), detail=ref<Spot|null>(null), dialog=ref<HTMLDialogElement|null>(null)
const recType=ref('food'),recTags=ref(''),recStart=ref('12:00'),recMinutes=ref(120),recBudget=ref('100'),recommendations=ref<(Spot & {reason:string})[]>([]),recLoading=ref(false),recError=ref(''),recSearched=ref(false)
async function recommend(){
 if(recLoading.value)return
 if(!/^([01]\d|2[0-3]):[0-5]\d$/.test(recStart.value)){recError.value='请选择开始时刻';return}
 if(!Number.isInteger(recMinutes.value)||recMinutes.value<1||recMinutes.value>1440){recError.value='可用分钟须为1至1440的整数';return}
 const [hours,minutes]=recStart.value.split(':').map(Number)
 if(!/^\d+(\.\d{1,2})?$/.test(recBudget.value)||Number(recBudget.value)>1000000){recError.value='参考费用上限须为0至1000000元，最多两位小数';return}
 recLoading.value=true;recError.value='';recommendations.value=[];recSearched.value=false
 try{const params=new URLSearchParams({type:recType.value,tags:recTags.value,startMinutes:String(hours*60+minutes),availableMinutes:String(recMinutes.value),maxCostCents:String(Math.round(Number(recBudget.value)*100))});recommendations.value=(await api('/recommendations?'+params)).map((p:any)=>({...p,ticketCents:p.estimatedCostCents,category:p.subtype}));recSearched.value=true}catch(e:any){recError.value=e.message}finally{recLoading.value=false}
}
const categories=computed(()=>['全部',...new Set(spots.value.map(s=>s.category).filter((c):c is string=>Boolean(c)))])
const filteredSpots=computed(()=>spots.value.filter(s=>(placeType.value==='all'||s.type===placeType.value)&&s.name.includes(query.value.trim()) && (category.value==='全部'||s.category===category.value)))
const currentItems=computed(()=>trip.value?.days[selected.value]?.items ?? [])
const totalItems=computed(()=>trip.value?.days.reduce((n,d)=>n+d.items.length,0) ?? 0)
const dayMinutes=computed(()=>currentItems.value.reduce((n,item)=>n+item.durationMinutes,0))
const ticketSubtotal=computed(()=>currentItems.value.reduce((n,item)=>n+itemCost(item),0))
const expenseName=ref('餐饮'), expenseAmount=ref('0'), activeStop=ref('')
const expenseTotal=computed(()=>trip.value?.days[selected.value]?.expenses.reduce((sum,e)=>sum+e.amountCents,0)??0)
const trafficPairs:Record<string,{minutes:number;cents:number}>={'spot-1|spot-2':{minutes:20,cents:200},'spot-1|spot-3':{minutes:15,cents:0},'spot-1|spot-4':{minutes:35,cents:400},'spot-2|spot-3':{minutes:10,cents:0},'spot-2|spot-4':{minutes:25,cents:200},'spot-3|spot-4':{minutes:30,cents:200}}
function leg(a:string,b:string){return trafficPairs[[a,b].sort().join('|')]}
function trafficCost(items:ItineraryItem[]){return items.reduce((sum,item,i)=>sum+(i?(leg(items[i-1].attractionId,item.attractionId)?.cents??0):0),0)}
const trafficDay=computed(()=>trafficCost(currentItems.value))
const trafficMissing=computed(()=>currentItems.value.some((item,i)=>i>0&&!leg(currentItems.value[i-1].attractionId,item.attractionId)))
const tripTotal=computed(()=>trip.value?.days.reduce((sum,d)=>sum+trafficCost(d.items)+d.expenses.reduce((n,e)=>n+e.amountCents,0)+d.items.reduce((n,i)=>n+itemCost(i),0),0)??0)
const budgetLabels:Record<string,string>={ticket:'门票',food:'餐饮',leisure:'休闲',transport:'交通',other:'其他'}
function classified(days:DayPlan[]){
 const totals:Record<string,number>={ticket:0,food:0,leisure:0,transport:0,other:0}
 for(const day of days){
  for(const item of day.items){const spot=findSpot(item.attractionId),category=item.costCategory??(spot?.type==='food'?'food':spot?.type==='leisure'?'leisure':'ticket');totals[category in totals?category:'other']+=itemCost(item)}
  totals.transport+=trafficCost(day.items);totals.other+=day.expenses.reduce((n,e)=>n+e.amountCents,0)
 }
 return totals
}
const dayBudget=computed(()=>classified(trip.value?[trip.value.days[selected.value]]:[]))
const fullBudget=computed(()=>classified(trip.value?.days??[]))
function daySchedule(day:DayPlan){
 let cursor=day.startMinutes
 return day.items.map((item,index)=>{
  const previous=day.items[index-1]
  const route=previous && leg(previous.attractionId,item.attractionId)
  cursor+=route?.minutes??0
  const spot=findSpot(item.attractionId), arrival=cursor, start=Math.max(arrival,spot?.openMinutes??0), end=start+item.durationMinutes
  cursor=end
  const name=spot?.name??item.attractionId
  const warnings:string[]=[]
  const closed=end>(spot?.closeMinutes??1440)
  if(previous&&!route)warnings.push((findSpot(previous.attractionId)?.name??previous.attractionId)+' → '+name+' 缺少交通参考')
  if(closed)warnings.push(name+' 超出营业时间（闭馆）')
  if(index===day.items.length-1&&end>day.endMinutes)warnings.push(name+' 超出每日结束时间 '+(end-day.endMinutes)+' 分钟')
  return {id:item.id,name,arrival,start,end,wait:start-arrival,closed,warnings,cost:item.estimatedCostCents??spot?.ticketCents}
 })
}
const schedule=computed(()=>trip.value?daySchedule(trip.value.days[selected.value]):[])
const conflicts=computed(()=>schedule.value.flatMap(row=>row.warnings.map(message=>({id:row.id,message}))))
function printTrip(){window.print()}
function editTime(field:'startMinutes'|'endMinutes',event:Event){
 if(busy.value||!trip.value)return
 const input=event.target as HTMLInputElement,day=trip.value.days[selected.value],parts=input.value.split(':'),value=Number(parts[0])*60+Number(parts[1])
 if(!input.value||!Number.isInteger(value)||value<0||value>=1440||(field==='startMinutes'?value>=day.endMinutes:value<=day.startMinutes)){input.value=clock(day[field]);status.value='每日开始时间须早于结束时间';return}
 if(day[field]===value)return
 rememberEdit()
 day[field]=value;dirty.value=true;status.value='未保存'
}
function addExpense(){
 if(busy.value||!trip.value)return
 const text=expenseAmount.value.trim(),value=Math.round(Number(text)*100),label=expenseName.value.trim()
 if(!label||label.length>50||!/^\d+(\.\d{1,2})?$/.test(text)||!Number.isSafeInteger(value)||value>100000000){status.value='费用名称须为1至50字，金额须为非负且最多两位小数';return}
 const items=trip.value.days[selected.value].items
 const duplicate=items.some(item=>{const spot=findSpot(item.attractionId);return Boolean(spot&&(label.includes(spot.name)||spot.name.includes(label)||(spot.type==='food'&&/餐|饭|面食|小吃/.test(label))||(spot.type==='leisure'&&/休闲|娱乐|咖啡|茶费/.test(label))))})||trip.value.days[selected.value].expenses.some(e=>e.name===label)
 if(duplicate&&!window.confirm('该费用可能已包含在地点参考消费或已有费用中。确认作为额外支出另行计入？'))return
 rememberEdit()
 trip.value.days[selected.value].expenses.push({id:crypto.randomUUID(),name:label,amountCents:value});dirty.value=true;status.value='未保存'
}
function deleteExpense(index:number){if(busy.value||!trip.value)return;rememberEdit();trip.value.days[selected.value].expenses.splice(index,1);dirty.value=true;status.value='未保存'}
function focusStop(id:string){activeStop.value=id;const card=document.getElementById('stop-'+id);card?.focus({preventScroll:true});card?.scrollIntoView({block:'nearest',behavior:'smooth'})}
const saveLabel=computed(()=>busy.value?'正在处理':dirty.value?'有未保存修改':'已同步')
function itemCost(item:ItineraryItem){return item.estimatedCostCents??findSpot(item.attractionId)?.ticketCents??0}
function money(cents:number){return (cents/100).toFixed(2)}
function clock(minutes:number){return String(Math.floor(minutes/60)).padStart(2,'0')+':'+String(minutes%60).padStart(2,'0')}
function dayDate(index:number){
 if(!trip.value)return ''
 const date=new Date(trip.value.startDate+'T12:00:00')
 date.setDate(date.getDate()+index)
 return (date.getMonth()+1)+'月'+date.getDate()+'日'
}
function findSpot(id:string){return spots.value.find(s=>s.id===id)}
function showDetails(spot:Spot){detail.value=spot;dialog.value?.showModal()}
const fallbackImage='data:image/svg+xml;charset=utf-8,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="800" height="450" viewBox="0 0 800 450"><rect width="800" height="450" fill="#e6ede3"/><path d="M0 360L220 150L390 300L560 190L800 360V450H0Z" fill="#b6cbb5"/><text x="400" y="100" text-anchor="middle" fill="#284e40" font-size="28">图片暂不可用</text></svg>')
function imageFailed(event:Event){
 const image=event.target as HTMLImageElement
 if(image.dataset.fallback==='true'){image.style.visibility='hidden';return}
 image.dataset.fallback='true';image.alt='图片暂不可用，风景示意占位';image.src=fallbackImage
}
function imageFor(spot:Spot){return spot.image || '/images/lake.jpg'}

const dirty=ref(false)
const undoPoint=ref<{snapshot:string;day:number}|null>(null)
let savedSnapshot=''
let noteSession:string|null=null
function rememberEdit(){
 if(!trip.value)return
 undoPoint.value={snapshot:JSON.stringify(trip.value),day:selected.value}
 noteSession=null
}
function resetUndo(){
 undoPoint.value=null
 noteSession=null
 savedSnapshot=trip.value?JSON.stringify(trip.value):''
}
function undoEdit(){
 if(busy.value||!trip.value||!undoPoint.value)return
 const {snapshot,day}=undoPoint.value
 const restored:Trip=JSON.parse(snapshot)
 if(restored.id!==trip.value.id)return
 restored.revision=trip.value.revision
 trip.value=restored
 selected.value=day
 undoPoint.value=null
 noteSession=null
 dirty.value=JSON.stringify(restored)!==savedSnapshot
 status.value=dirty.value?'已撤销，仍有未保存修改':'已撤销，恢复到已保存状态'
}
let requestSequence=0
function leaveAllowed(){return !busy.value && (!dirty.value || window.confirm('行程尚未保存，确认放弃编辑？'))}
function back(){if(leaveAllowed()){requestSequence++;trip.value=null;resetUndo();dirty.value=false;status.value=''}}
function unload(event:BeforeUnloadEvent){if(dirty.value || busy.value){event.preventDefault();event.returnValue=''}}
window.addEventListener('beforeunload',unload)
onBeforeUnmount(()=>window.removeEventListener('beforeunload',unload))
const style=ref('nature'), scene=ref('lake'), season=ref('spring'), dayCount=ref(3), budgetYuan=ref('1000')
const seasonImage=computed(()=>'/images/seasons/'+scene.value+'-'+season.value+'.jpg')
const name=ref('我的三日旅行'), start=ref('2026-12-01'), status=ref(''), busy=ref(false)
async function api(path:string,options:any={}) {
 const response=await fetch('/api/v1'+path,{...options,headers:{'Content-Type':'application/json'}})
 const body=await response.json()
 if(!response.ok) throw new Error(body.message || (typeof body.detail==='string'?body.detail:'请求失败，请检查输入'))
 return body.data
}
async function refresh(){ trips.value=await api('/trips');spots.value=(await api('/places')).map((p:any)=>({...p,ticketCents:p.estimatedCostCents,category:p.subtype})) }
async function create(){
 if(!leaveAllowed())return
 if(!/^\d+(\.\d{1,2})?$/.test(budgetYuan.value)||Number(budgetYuan.value)>1000000){status.value='预算须为0至1000000元，最多两位小数';return}
 const sequence=++requestSequence
 busy.value=true
 try{
  const data=await api('/trips',{method:'POST',body:JSON.stringify({name:name.value,startDate:start.value,dayCount:dayCount.value,budgetLimitCents:Math.round(Number(budgetYuan.value)*100)})})
  if(sequence!==requestSequence)return
  trip.value=data;resetUndo();selected.value=0;dirty.value=false;status.value='已创建'
  await refresh()
 }catch(e:any){if(sequence===requestSequence)status.value=e.message}
 finally{if(sequence===requestSequence)busy.value=false}
}
async function open(id:string){
 if(!leaveAllowed())return
 const sequence=++requestSequence
 busy.value=true
 try{
  const data=await api('/trips/'+id)
  if(sequence!==requestSequence)return
  trip.value=data;resetUndo();selected.value=0;dirty.value=false;status.value='已加载'
 }catch(e:any){if(sequence===requestSequence)status.value=e.message}
 finally{if(sequence===requestSequence)busy.value=false}
}
function add(spot:Spot){if(busy.value)return;const items=trip.value.days[selected.value].items;if(items.some((i:ItineraryItem)=>i.attractionId===spot.id)){status.value='当天已有该地点';return}rememberEdit();items.push({id:crypto.randomUUID(),attractionId:spot.id,placeId:spot.id,order:items.length,durationMinutes:spot.defaultDurationMinutes ?? 60,estimatedCostCents:spot.ticketCents,costCategory:spot.type==='food'?'food':spot.type==='leisure'?'leisure':'ticket'});dirty.value=true;status.value='未保存'}
let dragged:{id:string;dayId:string}|null=null
function beginDrag(item:ItineraryItem,event:DragEvent){
 if(busy.value||!trip.value){event.preventDefault();return}
 dragged={id:item.id,dayId:trip.value.days[selected.value].id}
 event.dataTransfer?.setData('text/plain',item.id)
 if(event.dataTransfer)event.dataTransfer.effectAllowed='move'
}
function dropItem(targetId:string){
 const source=dragged;dragged=null
 if(busy.value||!trip.value||!source)return
 const day=trip.value.days[selected.value]
 if(source.dayId!==day.id)return
 const from=day.items.findIndex(i=>i.id===source.id),to=day.items.findIndex(i=>i.id===targetId)
 if(from<0||to<0||from===to)return
 rememberEdit()
 const [item]=day.items.splice(from,1);day.items.splice(to,0,item);day.items.forEach((i,n)=>i.order=n);dirty.value=true;status.value='顺序已调整，未保存'
}
function move(index:number,delta:number){if(busy.value)return;const items=trip.value.days[selected.value].items;const target=index+delta;if(target<0||target>=items.length)return;rememberEdit();[items[index],items[target]]=[items[target],items[index]];items.forEach((i:ItineraryItem,n:number)=>i.order=n);dirty.value=true;status.value='未保存'}
function remove(index:number){if(busy.value)return;const items=trip.value.days[selected.value].items;rememberEdit();items.splice(index,1);items.forEach((i:ItineraryItem,n:number)=>i.order=n);dirty.value=true;status.value='未保存'}
function transfer(index:number,event:Event){
 const target=Number((event.target as HTMLSelectElement).value)
 ;(event.target as HTMLSelectElement).value=''
 if(busy.value||!trip.value||!Number.isInteger(target)||target===selected.value)return
 const source=trip.value.days[selected.value], destination=trip.value.days[target], item=source.items[index]
 if(!destination||!item)return
 if(destination.items.some(i=>i.attractionId===item.attractionId)){status.value='目标日期已有该地点，未移动';return}
 if(destination.items.length>=20){status.value='目标日期最多安排20个景点';return}
 rememberEdit()
 source.items.splice(index,1);destination.items.push(item)
 source.items.forEach((i,n)=>i.order=n);destination.items.forEach((i,n)=>i.order=n)
 dirty.value=true;status.value='已移至第'+destination.dayIndex+'天，未保存'
}
function duration(item:ItineraryItem,event:Event){
 const input=event.target as HTMLInputElement, value=Number(input.value)
 if(busy.value||!Number.isInteger(value)||value<1||value>720){input.value=String(item.durationMinutes);status.value='停留时间须为1至720的整数分钟';return}
 if(item.durationMinutes===value)return
 rememberEdit()
 item.durationMinutes=value;dirty.value=true;status.value='未保存'
}
function resizeTrip(event:Event){
 if(busy.value||!trip.value)return
 const input=event.target as HTMLSelectElement,n=Number(input.value),t=trip.value
 if(n<t.dayCount&&!window.confirm('缩短天数会删除末尾日期的景点和费用，确认？')){input.value=String(t.dayCount);return}
 if(n===t.dayCount)return
 rememberEdit()
 while(t.days.length<n){const i=t.days.length+1;t.days.push({id:crypto.randomUUID(),dayIndex:i,startMinutes:540,endMinutes:1260,items:[],expenses:[]})}
 t.days.splice(n);t.dayCount=n;selected.value=Math.min(selected.value,n-1);dirty.value=true
}
function changeDate(event:Event){
 if(busy.value||!trip.value)return
 const input=event.target as HTMLInputElement
 if(!input.value||!window.confirm('确认整体平移旅行日期？')){input.value=trip.value.startDate;return}
 if(trip.value.startDate===input.value)return
 rememberEdit()
 trip.value.startDate=input.value;dirty.value=true
}
async function deleteTrip(){
 if(busy.value||!trip.value||!window.confirm('永久删除旅行及全部景点费用，确认？'))return
 busy.value=true
 try{await api('/trips/'+trip.value.id+'?baseRevision='+trip.value.revision,{method:'DELETE'});trip.value=null;resetUndo();dirty.value=false;await refresh();status.value='已删除'}catch(e:any){status.value=e.message}finally{busy.value=false}
}
function toggleVisit(item:ItineraryItem){
 if(busy.value)return
 if(item.visited&&!window.confirm('取消打卡将清除本条目的心得和评分，确认？'))return
 rememberEdit()
 item.visited=!item.visited
 if(!item.visited){item.note='';item.rating=null}
 dirty.value=true;status.value='未保存'
}
function changeRating(item:ItineraryItem,event:Event){if(busy.value)return;const value=(event.target as HTMLSelectElement).value;const rating=value?Number(value):null;if((item.rating??null)===rating)return;rememberEdit();item.rating=rating;dirty.value=true;status.value='未保存'}
function changeNote(item:ItineraryItem,event:Event){if(busy.value)return;const note=(event.target as HTMLTextAreaElement).value;if((item.note??'')===note)return;if(noteSession!==item.id){rememberEdit();noteSession=item.id}item.note=note;dirty.value=true;status.value='未保存'}
async function save(){
 if(busy.value || !trip.value)return
 const sequence=++requestSequence
 const tripId=trip.value.id
 const snapshot=JSON.stringify({...trip.value,baseRevision:trip.value.revision})
 busy.value=true
 status.value='保存中'
 try{
  const data=await api('/trips/'+tripId,{method:'PUT',body:snapshot})
  if(sequence!==requestSequence || trip.value?.id!==tripId)return
  trip.value=data;resetUndo();dirty.value=false;status.value='已保存'
  try{await refresh()}catch{status.value='已保存，列表刷新失败，可稍后重试'}
 }catch(e:any){if(sequence===requestSequence)status.value=e.message+'；当前编辑已保留'}
 finally{if(sequence===requestSequence)busy.value=false}
}
onMounted(()=>refresh().catch((e)=>status.value=e.message))
</script>
<template>
<div class="app-shell" :class="{'style-ink':style==='ink'}">
  <header class="topbar">
    <button class="brand" @click="trip && back()" :disabled="busy" aria-label="返回旅行列表"><span class="brand-mark">行</span><strong>拾途</strong><span class="brand-caption">旅行行程规划</span></button>
    <span class="topbar-note">计划有序，旅行从容</span>
  </header>
  <main>
    <section class="appearance-controls" aria-label="外观偏好"><label>界面风格<select v-model="style" aria-label="界面风格"><option value="nature">自然清新</option><option value="ink">都市简洁</option></select></label><label>风景场景<select v-model="scene" aria-label="风景场景"><option value="lake">湖泊</option><option value="forest">山林</option><option value="city">城市</option></select></label><label>风景季节<select v-model="season" aria-label="风景季节"><option value="spring">春</option><option value="summer">夏</option><option value="autumn">秋</option><option value="winter">冬</option></select></label><span>风景为演示示意 · <a href="https://www.pexels.com/license/" target="_blank" rel="noopener">Pexels授权</a></span></section>
    <div v-if="status" class="notice" role="status" aria-live="polite">{{ status }}</div>
    <div v-else class="status-placeholder" role="status" aria-live="polite"></div>

    <section v-if="!trip" class="home">
      <div class="hero">
        <div class="hero-copy"><p class="eyebrow">从一个想去的地方开始</p><h1>把期待，<br>排进每一天。</h1><p class="hero-description">选好目的地，安排喜欢的风景。<br>你的下一段旅程，在这里慢慢成形。</p><a href="#new-trip" class="text-link">开始规划 <span>↗</span></a></div>
        <div class="hero-image"><img @error="imageFailed" :key="scene+season" :src="seasonImage" alt="所选场景旅行风景示意"><span class="photo-caption">留一点时间，给沿途的风景</span></div>
      </div>
      <section id="new-trip" class="create-panel">
        <div><p class="eyebrow">新的出发</p><h2>创建一份旅行</h2></div>
        <form class="create-form" @submit.prevent="create">
          <label>旅行名称<input v-model="name" maxlength="50" placeholder="例如，周末城市漫游" required :disabled="busy"></label>
          <label>出发日期<input v-model="start" type="date" required :disabled="busy"></label>
          <label>旅行天数<select aria-label="旅行天数" v-model="dayCount" :disabled="busy"><option v-for="n in [2,3,4,5]" :key="n" :value="n">{{n}}天</option></select></label><label>旅行预算（元）<input v-model="budgetYuan" inputmode="decimal" required :disabled="busy"></label>
          <button class="button primary" :disabled="busy">{{busy?'正在创建':dayCount===3?'创建三日旅行':'创建'+dayCount+'日旅行'}} <span>↗</span></button>
        </form>
      </section>
      <section class="my-trips">
        <div class="section-heading"><div><p class="eyebrow">继续你的计划</p><h2>我的旅行</h2></div><span class="muted">{{trips.length}} 份行程</span></div>
        <div v-if="trips.length" class="trip-grid">
          <button v-for="t in trips" :key="t.id" class="trip-card" @click="open(t.id)" :disabled="busy">
            <span class="trip-thumb"><img @error="imageFailed" :key="scene+season" :src="seasonImage" alt="" loading="lazy"></span>
            <span class="trip-card-body"><span class="muted">{{t.startDate}} 出发 · {{t.dayCount}} 天</span><strong>{{t.name}}</strong><span class="trip-card-bottom">打开行程 <span>↗</span></span></span>
          </button>
        </div>
        <div v-else class="empty-state"><span class="empty-symbol">↗</span><h3>旅行从第一份计划开始</h3><p>填写上面的名称和日期，收藏你的下一段旅程。</p></div>
      </section>
    </section>

    <section v-else class="editor">
      <button class="back-link" @click="back" :disabled="busy">← 返回列表</button>
      <div class="editor-heading"><div><p class="eyebrow">{{trip.startDate}} 出发 · {{trip.dayCount}} 天 · 已安排 {{totalItems}} 站</p><h1>{{trip.name}}</h1>
        <button class="button" :disabled="busy" @click="printTrip">打印行程</button>
        <small v-if="dirty"> 将打印未保存草案</small></div><div class="save-actions"><button class="button" @click="undoEdit" :disabled="busy||!undoPoint">撤销上一步</button><span class="save-state" :class="{unsaved:dirty}"><span></span>{{saveLabel}}</span><button class="button primary" @click="save" :disabled="busy">{{busy?'保存中':'保存旅行'}}</button></div></div>
      <section class="appearance-controls"><label>修改出发日期<input type="date" :value="trip.startDate" @change="changeDate" :disabled="busy"></label><label>调整旅行天数<select aria-label="调整旅行天数" :value="trip.dayCount" @change="resizeTrip" :disabled="busy"><option v-for="n in [2,3,4,5]" :key="n" :value="n">{{n}}天</option></select></label><button class="button" @click="deleteTrip" :disabled="busy">删除旅行</button></section><div class="workspace">
        <aside class="discovery">
          <section class="recommend-panel"><h2>按偏好推荐</h2><label>推荐类型<select v-model="recType" :disabled="recLoading"><option value="">全部</option><option value="food">美食</option><option value="leisure">休闲</option><option value="attraction">景点</option></select></label><label>偏好标签<input v-model="recTags" maxlength="200" placeholder="标签用英文逗号分隔" :disabled="recLoading"></label><label>开始时刻<input v-model="recStart" type="time" :disabled="recLoading"></label><label>可用分钟<input v-model.number="recMinutes" type="number" min="1" max="1440" :disabled="recLoading"></label><label>参考费用上限（元）<input v-model="recBudget" inputmode="decimal" :disabled="recLoading"></label><button class="button" @click="recommend" :disabled="recLoading">{{recLoading?'推荐查询中':'查询推荐'}}</button><p v-if="recError" role="alert">{{recError}}</p><p v-if="recSearched&&!recommendations.length">没有满足条件的地点</p><article v-for="place in recommendations" :key="place.id" class="recommendation"><h3>{{place.name}}</h3><p>{{place.reason}}</p><button class="button compact" @click="add(place)" :disabled="busy">加入当天</button></article><p class="muted">规则推荐基于演示资料，不自动添加地点。</p></section>
          <div class="section-heading"><h2>发现地点</h2><span class="muted">{{filteredSpots.length}} 处</span></div>
          <label>地点类型<select v-model="placeType" aria-label="地点类型"><option value="all">全部地点</option><option value="attraction">景点</option><option value="food">美食</option><option value="leisure">休闲娱乐</option></select></label><label class="search-label"><span>搜索景点</span><input v-model="query" type="search" placeholder="想去哪里？" aria-label="搜索景点"></label>
          <div class="filters" aria-label="景点分类"><button v-for="c in categories" :key="c" @click="category=c" :class="{active:category===c}" :aria-pressed="category===c">{{c}}</button></div>
          <article v-for="spot in filteredSpots" :key="spot.id" class="spot-card">
            <button class="spot-image" @click="showDetails(spot)" :aria-label="'查看'+spot.name+'详情'"><img @error="imageFailed" :src="imageFor(spot)" :alt="spot.name+'风景示意'" loading="lazy"><span>{{spot.category || '景点'}}</span></button>
            <div class="spot-body"><div class="spot-title"><h3>{{spot.name}}</h3><strong>{{spot.ticketCents===0?'免费':'¥'+money(spot.ticketCents)}}</strong></div><p class="muted">建议停留 {{spot.defaultDurationMinutes || 60}} 分钟</p><div class="spot-actions"><button class="text-link" @click="showDetails(spot)">查看详情 ↗</button><button class="button compact" @click="add(spot)" :disabled="busy">加入当天 +</button></div></div>
          </article>
          <div v-if="!filteredSpots.length" class="empty-state small"><h3>还没有找到</h3><p>换个关键词，或选择其他分类。</p><button class="text-link" @click="query='';category='全部'">清除筛选</button></div>
        </aside>

        <section class="day-planner">
          <nav class="day-tabs" aria-label="旅行日期"><button v-for="(day,index) in trip.days" :key="day.id" @click="selected=Number(index)" :class="{active:selected===Number(index)}" :aria-pressed="selected===Number(index)"><strong>第{{day.dayIndex}}天</strong><span>{{dayDate(Number(index))}}</span><small>{{day.items.length}} 站</small></button></nav>
          <div class="day-heading"><div><p class="eyebrow">{{dayDate(selected)}}</p><h2>今天，慢慢走。</h2></div><span class="day-hours">{{clock(trip.days[selected].startMinutes)}} — {{clock(trip.days[selected].endMinutes)}}</span></div>
          <div class="time-controls"><label>开始时间<input type="time" :value="clock(trip.days[selected].startMinutes)" @change="editTime('startMinutes',$event)" :disabled="busy"></label><label>结束时间<input type="time" :value="clock(trip.days[selected].endMinutes)" @change="editTime('endMinutes',$event)" :disabled="busy"></label></div>
          <p class="calculation-note">交通使用课程演示参考表，非实时路线；缺失路段未计入。</p><section v-if="conflicts.length" class="issues">
            <span role="alert" class="sr-conflicts">{{conflicts.map(c=>c.message).join("。")}}</span><strong>当天提醒 · {{conflicts.length}}</strong>
            <button v-for="issue in conflicts" :key="issue.id+issue.message" @click="focusStop(issue.id)">{{issue.message}} · 定位</button>
          </section>
          <div v-if="currentItems.length" class="timeline">
            <article v-for="(item,index) in currentItems" :key="item.id" class="itinerary-card" tabindex="-1" @dragover.prevent @drop.prevent="dropItem(item.id)" :id="'stop-'+item.id" :class="{highlight:activeStop===item.id}">
              <button class="drag-handle" :draggable="!busy" @dragstart="beginDrag(item,$event)" @dragend="dragged=null" :disabled="busy" :aria-label="'拖动排序'+findSpot(item.attractionId)?.name" title="拖动到另一张行程卡片；也可使用上移下移">⠿ 拖动</button><span class="stop-number">{{Number(index)+1}}</span><div class="itinerary-content"><div class="itinerary-title"><span class="muted">{{findSpot(item.attractionId)?.category || '景点'}}</span><span class="muted">停留 {{item.durationMinutes}} 分钟</span></div><h3>{{findSpot(item.attractionId)?.name || item.attractionId}}</h3><p>{{findSpot(item.attractionId)?.description || '给这一站留一段充裕的时间。'}}</p><p class="schedule-line">参考访问 {{clock(schedule[Number(index)].start)}}—{{clock(schedule[Number(index)].end)}}<span v-if="schedule[Number(index)].wait"> · 等待 {{schedule[Number(index)].wait}} 分钟</span><strong v-if="schedule[Number(index)].closed"> · 超过参考闭馆时间</strong></p><div class="item-edit"><label>停留分钟<input type="number" min="1" max="720" step="1" :value="item.durationMinutes" @change="duration(item,$event)" :disabled="busy" :aria-label="'停留分钟'+findSpot(item.attractionId)?.name"></label><label>移至日期<select @change="transfer(Number(index),$event)" :disabled="busy" :aria-label="'移动日期'+findSpot(item.attractionId)?.name"><option value="">选择日期</option><option v-for="(day,dayIndex) in trip.days" :key="day.id" :value="dayIndex" :disabled="Number(dayIndex)===selected">第{{day.dayIndex}}天</option></select></label></div><section class="check-in"><button class="button compact" @click="toggleVisit(item)" :disabled="busy" :aria-label="(item.visited?'取消打卡':'标记到访')+findSpot(item.attractionId)?.name">{{item.visited?'已到访 · 取消打卡':'标记已到访'}}</button><template v-if="item.visited"><label>个人评分<select :value="item.rating??''" @change="changeRating(item,$event)" :disabled="busy" :aria-label="'评分'+findSpot(item.attractionId)?.name"><option value="">未评分</option><option v-for="n in 5" :key="n" :value="n">{{n}}分</option></select></label><label>到访心得<textarea :value="item.note??''" @input="changeNote(item,$event)" @blur="noteSession=null" maxlength="500" :disabled="busy" :aria-label="'心得'+findSpot(item.attractionId)?.name"></textarea></label><p class="muted">{{(item.note??'').length}}/500字 · 仅个人记录</p></template></section><div class="item-toolbar"><button @click="move(Number(index),-1)" :disabled="busy || index===0" :aria-label="'上移'+findSpot(item.attractionId)?.name">↑ 上移</button><button @click="move(Number(index),1)" :disabled="busy || index===currentItems.length-1" :aria-label="'下移'+findSpot(item.attractionId)?.name">↓ 下移</button><button @click="remove(Number(index))" :disabled="busy" class="danger">删除</button></div></div>
            </article>
          </div>
          <div v-else class="empty-state day-empty"><span class="empty-symbol">＋</span><h3>给今天选一个起点</h3><p>从左侧加入喜欢的景点，<br>再用上下移动调整访问顺序。</p></div>
          <p class="planner-footnote">调整后记得保存，下一次打开时继续规划。</p>
        </section>

        <aside class="day-overview">
          <p class="eyebrow">当日概览</p><h2>第{{selected+1}}天</h2><div class="overview-stats"><div><strong>{{currentItems.length}}</strong><span>个景点</span></div><div><strong>{{dayMinutes}}</strong><span>分钟游览</span></div></div>
          <div class="ticket-total"><span>地点参考小计</span><strong>¥{{money(ticketSubtotal)}}</strong></div><p class="overview-note">地点消费和交通均为演示参考价，非实际报价。</p>
          <section class="budget-breakdown"><h3>分类参考预算</h3><p class="muted">手动录入均为额外支出，计入其他。</p><table><thead><tr><th>类别</th><th>当天</th><th>全程</th></tr></thead><tbody><tr v-for="(label,key) in budgetLabels" :key="key" :data-budget-category="key"><th>{{label}}</th><td>¥{{money(dayBudget[key])}}</td><td>¥{{money(fullBudget[key])}}</td></tr></tbody><tfoot><tr><th>合计</th><td>¥{{money(Object.values(dayBudget).reduce((n,v)=>n+v,0))}}</td><td>¥{{money(Object.values(fullBudget).reduce((n,v)=>n+v,0))}}</td></tr></tfoot></table></section><section class="expense-panel"><h3>其他费用</h3><label>费用名称<input v-model="expenseName" maxlength="50" :disabled="busy"></label><label>费用金额（元）<input v-model="expenseAmount" inputmode="decimal" :disabled="busy"></label><button class="button" @click="addExpense" :disabled="busy">添加费用</button><ul><li v-for="(expense,index) in trip.days[selected].expenses" :key="expense.id">{{expense.name}} ¥{{money(expense.amountCents)}} <button @click="deleteExpense(Number(index))" :disabled="busy" :aria-label="'删除费用'+expense.name">删除</button></li></ul><p>当日交通参考 ¥{{money(trafficDay)}}</p><p v-if="trafficMissing" role="alert">部分交通数据缺失，总额和时间未包含缺失路段。</p><p>当日已知费用 ¥{{money(ticketSubtotal+expenseTotal+trafficDay)}}</p><p>全程已知费用 ¥{{money(tripTotal)}}</p><p>预算上限 ¥{{money(trip.budgetLimitCents)}}</p><p v-if="tripTotal>trip.budgetLimitCents" role="alert">超预算 ¥{{money(tripTotal-trip.budgetLimitCents)}}</p></section>
          <div class="route-map"><h3>路线顺序示意</h3><p class="calculation-note">按访问顺序绘制，非地理地图，不代表距离。</p><svg v-if="currentItems.length" viewBox="0 0 180 180" role="img" aria-label="当天访问顺序连线"><polyline :points="currentItems.map((_,i)=>`${30+(i%2)*110},${20+i*140/Math.max(1,currentItems.length-1)}`).join(' ')" fill="none" stroke="#588d6b" stroke-width="2"/><g v-for="(item,index) in currentItems" :key="item.id"><circle :cx="30+(Number(index)%2)*110" :cy="20+Number(index)*140/Math.max(1,currentItems.length-1)" r="12" fill="#284e40"/><text :x="30+(Number(index)%2)*110" :y="25+Number(index)*140/Math.max(1,currentItems.length-1)" text-anchor="middle" fill="white" font-size="13">{{Number(index)+1}}</text></g></svg></div>
          <div class="route-list"><h3>访问顺序</h3><ol v-if="currentItems.length"><li v-for="item in currentItems" :key="item.id"><button @click="focusStop(item.id)" :aria-pressed="activeStop===item.id">{{findSpot(item.attractionId)?.name || item.attractionId}}</button></li></ol><p v-else class="muted">加入景点后在这里查看。</p></div>
        </aside>
      </div>
    </section>
    <footer>拾途 · 旅行行程规划<span>合成景点与参考价格，照片为风景示意</span></footer>
  </main>
  <Teleport to="body">
    <article v-if="trip" class="trip-paper">
      <h1>{{trip.name}}</h1>
      <p>{{trip.startDate}} 出发 · {{dirty?'未保存草案':'已保存'}} · 全程已知费用 ¥{{money(tripTotal)}}</p>
      <p>交通为演示参考。缺失路段的时间和费用未计入，后续到离时间可能提前。总额包含已知交通和额外支出。</p>
      <section v-for="(day,i) in trip.days" :key="day.id">
        <h2>第 {{i+1}} 天 · {{clock(day.startMinutes)}} – {{clock(day.endMinutes)}}</h2>
        <p v-if="!day.items.length">暂无安排</p>
        <div v-for="(row,n) in daySchedule(day)" :key="row.id">
          <b>{{n+1}}. {{row.name}}</b> · {{clock(row.arrival)}} 到达 – {{clock(row.end)}} 离开 · {{row.cost==null?'费用未知':'¥'+money(row.cost)}}
          <aside v-for="warning in row.warnings" :key="warning">{{warning}}</aside>
        </div>
        <p>已知交通 ¥{{money(trafficCost(day.items))}} · 额外支出 ¥{{money(day.expenses.reduce((sum,e)=>sum+e.amountCents,0))}}</p>
      </section>
    </article>
  </Teleport>
  <dialog ref="dialog" class="detail-dialog"><template v-if="detail"><img @error="imageFailed" :src="imageFor(detail)" :alt="detail.name+'风景示意'"><div class="detail-body"><div class="section-heading"><p class="eyebrow">{{detail.category || '景点详情'}}</p><form method="dialog"><button class="icon-button" aria-label="关闭详情">×</button></form></div><h2>{{detail.name}}</h2><p>{{detail.description || '景点参考资料。'}}</p><dl><div><dt>单人参考消费</dt><dd>{{detail.ticketCents===0?'免费':'¥'+money(detail.ticketCents)}}</dd></div><div><dt>建议停留</dt><dd>{{detail.defaultDurationMinutes || 60}} 分钟</dd></div><div v-if="detail.openMinutes!==undefined && detail.closeMinutes!==undefined"><dt>参考开放时间</dt><dd>{{clock(detail.openMinutes)}}–{{clock(detail.closeMinutes)}}</dd></div></dl><p class="muted">{{detail.sourceNote}}。图片为通用风景占位，不代表商家实拍。</p></div></template></dialog>
</div>
</template>
<style>
:root{font-family:"Microsoft YaHei","PingFang SC",sans-serif;color:#263e36;background:#f7f7f2;font-synthesis:none;--green:#254d3d;--muted:#7c857d;--line:#dfe4da}
*{box-sizing:border-box}body{margin:0}button,input{font:inherit}button,a,input{outline-offset:4px}button{cursor:pointer}button:disabled{cursor:default;opacity:.45}a{color:inherit}button{color:inherit}button:focus-visible,a:focus-visible{outline:2px solid #588d6b}h1,h2,h3,p{margin:0}h2{font-size:21px;letter-spacing:-.5px}h3{font-size:16px}p{line-height:1.8}.topbar{height:83px;padding:0 5%;display:flex;align-items:center;justify-content:space-between;background:#fff;border-bottom:1px solid var(--line)}.brand{border:0;background:none;display:flex;align-items:center;gap:12px;padding:0}.brand-mark{display:grid;place-items:center;width:34px;height:36px;background:var(--green);color:white;border-radius:11px 4px 11px 4px;font-size:19px}.brand strong{font-size:23px;letter-spacing:3px}.brand-caption{border-left:1px solid var(--line);padding-left:15px;font-size:12px;letter-spacing:1px;margin-left:8px}.topbar-note{font-size:12px;color:var(--muted);letter-spacing:2px}main{max-width:1480px;margin:auto;padding:0 5%}.notice{margin-top:18px;padding:10px 16px;background:#eef2e9;border-left:3px solid #668068;font-size:13px}.status-placeholder{height:24px}.hero{display:grid;grid-template-columns:.85fr 1.15fr;min-height:420px;gap:30px;margin-top:15px}.hero-copy{padding:45px 0 32px}.eyebrow{font-size:11px;letter-spacing:2px;color:#788573}.hero h1{font-size:clamp(38px,4.6vw,65px);line-height:1.3;letter-spacing:2px;font-weight:500;margin:18px 0}.hero-description{font-size:13px;color:#6d786f;margin-bottom:24px}.text-link{border:0;padding:0;background:transparent;text-decoration:none;font-size:12px;line-height:1.7}.hero .text-link{border-bottom:1px solid #849b86;padding-bottom:7px}.hero .text-link span{margin-left:34px}.hero-image{position:relative;overflow:hidden;border-radius:120px 8px 8px 8px;min-height:380px}.hero-image img{width:100%;height:100%;position:absolute;object-fit:cover}.hero-image:after{content:"";position:absolute;inset:50% 0 0;background:linear-gradient(transparent,#142c2780)}.photo-caption{position:absolute;bottom:25px;left:30px;color:white;font-size:12px;letter-spacing:2px;z-index:1}.create-panel{display:flex;align-items:center;justify-content:space-between;gap:25px;margin:35px 0 46px;padding:27px 30px;background:white;border:1px solid var(--line);border-radius:12px}.create-panel h2{margin-top:7px}.create-form{display:flex;align-items:end;gap:14px;flex-wrap:wrap}label{font-size:11px;color:#6c776f;display:flex;flex-direction:column;gap:8px}input{padding:11px 13px;border:1px solid #dfe4db;border-radius:6px;background:#fcfcf9;color:#253b32;min-width:0}.button{border:1px solid #ccd8c9;border-radius:6px;background:#f2f6ee;padding:10px 14px;font-size:12px;white-space:nowrap}.button.primary{background:var(--green);color:white;border-color:var(--green);padding:13px 22px}.button:hover:not(:disabled){filter:brightness(.93)}.create-form .primary{height:43px}.section-heading{display:flex;align-items:center;justify-content:space-between;gap:15px;margin-bottom:19px}.section-heading h2{margin-top:6px}.muted{color:var(--muted);font-size:11px}.trip-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}.trip-card{background:white;padding:0;border:1px solid var(--line);border-radius:10px;overflow:hidden;text-align:left;transition:transform .2s}.trip-card:hover{transform:translateY(-3px)}.trip-thumb{display:block;height:135px;overflow:hidden}.trip-thumb img{width:100%;height:100%;object-fit:cover}.trip-card-body{display:flex;flex-direction:column;padding:20px;gap:10px}.trip-card-body strong{font-size:19px}.trip-card-bottom{display:flex;justify-content:space-between;font-size:11px;border-top:1px solid var(--line);padding-top:13px;margin-top:8px}.empty-state{text-align:center;border:1px dashed #d6ded1;border-radius:10px;padding:40px 15px;background:#fafbf6}.empty-symbol{font-size:30px;color:#8f9f87;display:block;margin-bottom:15px}.empty-state p{font-size:12px;color:var(--muted);margin-top:9px}.back-link{border:0;background:none;padding:12px 0;font-size:11px;color:var(--muted)}.editor-heading{display:flex;justify-content:space-between;align-items:center;margin:18px 0 32px;gap:20px}.editor-heading h1{font-size:31px;margin-top:10px;overflow-wrap:anywhere}.save-actions{display:flex;align-items:center;gap:20px}.save-state{font-size:11px;color:#6c7f6c;white-space:nowrap}.save-state>span{display:inline-block;width:6px;height:6px;border-radius:50%;background:#78916d;margin-right:6px}.save-state.unsaved>span{background:#c69d5a}.workspace{display:grid;grid-template-columns:270px minmax(300px,1fr) 215px;gap:26px;align-items:start}.discovery{border-right:1px solid var(--line);padding-right:24px}.search-label>span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}.search-label input{width:100%;font-size:12px;background:white}.filters{display:flex;gap:6px;flex-wrap:wrap;margin:13px 0 20px}.filters button{background:transparent;border:1px solid transparent;color:#7c877b;border-radius:5px;padding:6px 9px;font-size:10px}.filters button.active{background:#e5eddf;color:var(--green);border-color:#d5dfce}.spot-card{border:1px solid var(--line);border-radius:8px;overflow:hidden;background:white;margin-bottom:16px}.spot-image{position:relative;display:block;width:100%;height:135px;border:0;padding:0;background:#e4eadf}.spot-image img{width:100%;height:100%;object-fit:cover}.spot-image>span{position:absolute;bottom:10px;left:10px;background:#ffffffeb;border-radius:3px;padding:4px 7px;font-size:9px}.spot-body{padding:15px}.spot-title{display:flex;justify-content:space-between;align-items:center;gap:10px}.spot-title strong{font-size:12px;font-weight:500}.spot-body>p{margin:8px 0 14px}.spot-actions{display:flex;align-items:center;justify-content:space-between;gap:8px}.spot-actions .text-link{font-size:10px}.compact{font-size:10px;padding:7px 10px}.day-tabs{display:flex;border-bottom:1px solid var(--line);gap:8px}.day-tabs button{flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;background:transparent;border:0;border-bottom:2px solid transparent;padding:10px 3px 17px;color:#899083}.day-tabs button.active{color:var(--green);border-bottom-color:var(--green)}.day-tabs strong{font-size:13px}.day-tabs span{font-size:10px}.day-tabs small{font-size:9px}.day-heading{display:flex;align-items:center;justify-content:space-between;margin:30px 0;gap:10px}.day-heading h2{font-size:20px;margin-top:8px}.day-hours{font-size:10px;color:var(--muted);white-space:nowrap}.timeline{padding-left:28px;border-left:1px solid #d5dfcf;margin-left:11px}.itinerary-card{position:relative;margin-bottom:20px}.stop-number{position:absolute;left:-40px;top:18px;background:var(--green);border:4px solid #f7f7f2;color:white;width:25px;height:25px;box-sizing:content-box;display:grid;place-items:center;border-radius:50%;font-size:11px}.itinerary-content{border:1px solid var(--line);background:white;border-radius:8px;padding:20px}.itinerary-title{display:flex;justify-content:space-between;gap:8px}.itinerary-content h3{font-size:20px;margin:12px 0}.itinerary-content>p{font-size:11px;color:#8b9188}.item-toolbar{display:flex;gap:8px;margin-top:20px;border-top:1px solid #edf0e8;padding-top:12px}.item-toolbar button{border:0;background:transparent;font-size:10px;color:#6f7e6e;padding:5px}.item-toolbar .danger{margin-left:auto;color:#a47667}.planner-footnote{font-size:10px;text-align:center;color:#9bA193;margin-top:25px}.day-overview{background:#edf1e8;border:1px solid #e1e7d9;border-radius:9px;padding:23px;position:sticky;top:20px}.day-overview h2{margin-top:10px;font-size:25px}.overview-stats{display:flex;gap:25px;margin:28px 0}.overview-stats div{display:flex;flex-direction:column;gap:8px}.overview-stats strong{font-size:25px;font-weight:500}.overview-stats span{font-size:10px;color:#84907c}.ticket-total{display:flex;justify-content:space-between;align-items:center;padding-top:19px;border-top:1px solid #dbe2d2;gap:8px}.ticket-total span{font-size:10px}.ticket-total strong{font-size:17px;font-weight:500}.overview-note{font-size:10px;color:#8b9584;margin-top:10px}.route-list{margin-top:25px;border-top:1px solid #dbe2d2;padding-top:20px}.route-list h3{font-size:12px;margin-bottom:14px}.route-list ol{padding-left:20px;font-size:11px;color:#6c7c64;line-height:2.5}.day-empty{padding:65px 15px}.small{padding:25px 10px}.small .text-link{margin-top:12px}footer{display:flex;justify-content:space-between;border-top:1px solid var(--line);padding:25px 0;margin-top:55px;color:#929a8b;font-size:10px;gap:15px}.detail-dialog{border:0;padding:0;border-radius:13px;width:min(500px,90vw);max-height:90vh;color:#263e36;box-shadow:0 20px 80px #12251d30}.detail-dialog::backdrop{background:#1b30285c}.detail-dialog>img{width:100%;height:210px;object-fit:cover}.detail-body{padding:25px}.detail-body h2{font-size:27px;margin:12px 0}.detail-body>p{font-size:12px;color:#7d8879}.icon-button{border:0;background:#edf1e8;border-radius:50%;width:29px;height:29px;font-size:20px}.detail-body dl{font-size:12px;margin:24px 0}.detail-body dl>div{display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--line)}.detail-body dt{color:#85907e}.detail-body dd{margin:0}
@media(min-width:1500px){.workspace{grid-template-columns:290px minmax(350px,1fr) 245px;gap:35px}}
@media(max-width:1100px){.workspace{grid-template-columns:240px minmax(0,1fr)}.day-overview{grid-column:2;position:static}.hero{min-height:350px}.hero-image{min-height:340px}.create-panel{align-items:start;flex-direction:column}.create-form{width:100%}.create-form label:first-child{flex:1}.trip-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:700px){.topbar{height:68px}.brand-caption,.topbar-note{display:none}main{padding:0 5%}.hero{grid-template-columns:1fr;gap:0}.hero-copy{padding:25px 0}.hero h1{font-size:40px}.hero-image{min-height:220px;border-radius:65px 7px 7px 7px}.create-panel{padding:20px;margin-top:25px}.create-form{flex-direction:column;align-items:stretch}.trip-grid{grid-template-columns:1fr}.editor-heading{align-items:start;flex-direction:column;gap:15px}.editor-heading h1{font-size:27px}.save-actions{width:100%;justify-content:space-between}.workspace{grid-template-columns:1fr;gap:25px}.day-planner{order:1}.discovery{order:2;border-right:0;padding-right:0}.spot-card{display:grid;grid-template-columns:110px minmax(0,1fr)}.spot-image{height:100%;min-height:140px}.spot-body{padding:13px}.spot-title{align-items:start}.day-overview{grid-column:auto;order:3}.day-heading{margin:22px 0}.itinerary-content{padding:16px}.itinerary-title .muted{font-size:10px}footer{flex-direction:column}.hero-description{font-size:12px}}
/* 第三轮：主操作优先、清晰的输入与点击区域 */
.hero{min-height:190px;max-height:210px;overflow:hidden}.hero-image{min-height:190px;max-height:210px}.hero-copy{padding:12px 0}.hero h1{font-size:36px}.hero-description{display:none}.create-panel{margin-top:20px}
.item-edit{display:flex;gap:12px;flex-wrap:wrap;margin-top:16px}.item-edit label{display:flex;flex-direction:column;gap:6px;font-size:14px}.item-edit input,.item-edit select{width:130px;min-height:40px;border:1px solid var(--line);border-radius:6px;padding:8px;background:white;font:inherit}
.item-toolbar{flex-wrap:wrap}.item-toolbar button,.compact,.filters button,.spot-actions .text-link,.back-link{font-size:14px;min-height:40px}.day-hours,.day-tabs span,.day-tabs small,.muted{font-size:12px}
@media(max-width:700px){.hero{max-height:none;display:block}.hero-image{display:none}.hero-copy{padding:12px 0}.hero h1{font-size:30px}.item-toolbar button,.compact,.filters button,.spot-actions .text-link,.item-edit input,.item-edit select{min-height:44px}}
.time-controls{display:flex;gap:12px;flex-wrap:wrap}.time-controls label,.expense-panel label{display:flex;flex-direction:column;gap:6px;font-size:14px}.time-controls input,.expense-panel input{min-height:44px;min-width:0;width:100%;padding:8px;border:1px solid var(--line);border-radius:5px}.expense-panel{margin-top:20px;display:grid;gap:12px;font-size:13px}.expense-panel ul{padding-left:16px;overflow-wrap:anywhere}.expense-panel button,.route-list button{min-height:44px}.route-list button{border:0;background:transparent;text-align:left;overflow-wrap:anywhere}.highlight .itinerary-content{outline:2px solid #588d6b}.calculation-note,.schedule-line{font-size:12px;color:#69796d;margin:12px 0}.schedule-line strong{color:#a34e35}.route-map{margin-top:24px}.route-map svg{width:100%;max-height:200px}.day-overview{min-width:0}
.appearance-controls{display:flex;flex-wrap:wrap;align-items:center;gap:16px;margin:12px 0;font-size:14px}.appearance-controls label{display:flex;align-items:center;gap:8px}.appearance-controls select,.create-form select{min-height:44px;padding:8px;border:1px solid #cbd5c8;border-radius:6px;background:white;font:inherit}.appearance-controls span{font-size:12px;color:#69796d}.create-form{flex-wrap:wrap}.create-form label{min-width:100px;flex:1}.create-form input{width:100%;min-width:0}.style-ink{--green:#294b70;--line:#d4dfeb;--muted:#596d83;background:#f1f5fa;color:#223a52}.style-ink .day-overview{background:#e5edf6}.style-ink .hero-image{border-radius:8px}.style-ink .create-panel{border-color:#b9cadf}
.recommend-panel{display:grid;gap:10px;border:1px solid var(--line);border-radius:8px;padding:12px;margin-bottom:22px}.recommend-panel label{display:grid;gap:5px;font-size:13px}.recommend-panel input,.recommend-panel select{min-width:0;width:100%;min-height:44px}.recommendation{border-top:1px solid var(--line);padding-top:12px}.recommendation p{font-size:12px;overflow-wrap:anywhere}
.check-in{display:grid;gap:10px;margin-top:16px}.check-in label{display:grid;gap:6px;font-size:14px}.check-in textarea,.check-in select{width:100%;min-width:0;min-height:44px;border:1px solid var(--line);border-radius:6px;padding:8px;font:inherit}.check-in textarea{min-height:80px;resize:vertical}
.budget-breakdown{margin-top:20px}.budget-breakdown table{width:100%;font-size:12px;border-collapse:collapse;margin-top:10px}.budget-breakdown th,.budget-breakdown td{padding:8px 2px;border-bottom:1px solid var(--line);text-align:right}.budget-breakdown th:first-child{text-align:left}
.drag-handle{min-height:44px;border:1px solid var(--line);border-radius:6px;background:white;cursor:grab;margin-bottom:8px;padding:6px 12px;font-size:14px}
.sr-conflicts{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.issues{display:grid;gap:8px;background:#fff5df;color:#693e13;padding:14px;border-radius:10px}
.issues button{text-align:left;padding:10px;background:white;color:inherit;border:1px solid #dec397;border-radius:6px;cursor:pointer}
.trip-paper{display:none}
@media print{
 body:has(.trip-paper) #app{display:none!important}
 body:has(.trip-paper){background:white!important;margin:0;display:block}
 .trip-paper{display:block;color:#111;overflow-wrap:anywhere;font:11pt/1.6 sans-serif}
 .trip-paper h2{break-after:avoid;font-size:15pt}
 .trip-paper div{break-inside:avoid;border-bottom:1px solid #ccc;padding:6pt 0}
 .trip-paper aside{font-size:10pt}
}
</style>
