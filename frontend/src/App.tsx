import {useEffect, useState} from 'react';
const API = import.meta.env.VITE_API_BASE || '';
type Opp = {symbol:string; score:number; classification:string; phase:string; evidence:string[]; risk_note:string; last_price:number; provider:string};
type Engine = {engine_id:string; name:string; status:string; reason:string; provider?:string};
export default function App(){
 const [items,setItems]=useState<Opp[]>([]), [engines,setEngines]=useState<Engine[]>([]);
 const [error,setError]=useState('');
 async function refresh(){
  try{
   const [o,e]=await Promise.all([fetch(API+'/api/opportunities'),fetch(API+'/api/engines')]);
   if(!o.ok||!e.ok) throw new Error('تعذر جلب بيانات الخادم');
   const od=await o.json(), ed=await e.json(); setItems(od.opportunities||[]); setEngines(ed); setError((od.provider_errors||[]).map((x:any)=>x.provider+': '+x.error).join(' | '));
  }catch(err){setError(String(err))}
 }
 useEffect(()=>{refresh(); const t=setInterval(refresh,15000); return()=>clearInterval(t)},[]);
 return <main>
  <header><div><div className="eyebrow">AUTONOMOUS MARKET INTELLIGENCE</div><h1>QUANT <span>INTELLIGENCE</span> PRO</h1><p>منظومة رصد الفرص المبكرة وتحليل السوق</p></div><div className="mode">● PAPER MODE <small>التداول الحقيقي معطّل</small></div></header>
  <section className="stats"><article><small>OPPORTUNITIES</small><strong>{items.length}</strong><span>فرص مرصودة</span></article><article><small>ENGINE STATUS</small><strong>{engines.filter(x=>x.status==='ACTIVE').length}/{engines.length}</strong><span>محركات اجتازت الفحص</span></article><article><small>SCAN INTERVAL</small><strong>15s</strong><span>تحديث واجهة الرصد</span></article></section>
  <section className="sectionHead"><div><h2>غرفة مراقبة الفرص</h2><p>مرشحات أولية — ليست أوامر دخول</p></div><button onClick={refresh}>تحديث الآن ↻</button></section>
  {error&&<div className="notice">{error}</div>}
  <section className="cards">{items.slice(0,30).map(x=><article className={'op '+x.classification.toLowerCase()} key={x.symbol+x.provider}><div className="line"><b>{x.symbol}</b><span>{x.classification}</span></div><div className="score">{x.score}<small>/100</small></div><div className="progress"><i style={{width:x.score+'%'}}/></div><p>{x.phase.replaceAll('_',' ')}</p><small>{x.provider} · {x.last_price}</small><ul>{x.evidence.slice(0,3).map(v=><li key={v}>{v}</li>)}</ul><em>{x.risk_note}</em></article>)}</section>
  <section className="sectionHead"><div><h2>حالة المحركات</h2><p>الحالة مرتبطة بنتيجة فحص حقيقي</p></div></section>
  <section className="engineGrid">{engines.map(e=><article className="engine" key={e.engine_id}><div><b>{e.name}</b><span className={'status '+e.status.toLowerCase()}>{e.status}</span></div><p>{e.reason}</p><small>{e.provider||'لا يوجد مزود مفعّل'}</small></article>)}</section>
  <footer>QUANT INTELLIGENCE PRO · BUILD 0.2.0 · PAPER ONLY</footer>
 </main>
}
