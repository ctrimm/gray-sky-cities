/* Noctilucent Atlas city forecast page. Data: window.CITY_FC + future-series.json */
(function(){
"use strict";
const C=window.CITY_FC;
const e=React.createElement, R=window.Recharts;
const fmt=(v,d=0)=>Number(v).toFixed(d);
const signed=v=>(v>0?"+":"")+fmt(v);
const BUCKETS=[["snow","Snow","#d6e4f2"],["rain","Rain","#2eb89b"],
  ["dry","Dry overcast","#6c7a8c"],["partly","Partly cloudy","#7fb4dc"],
  ["blue","Blue/clear","#3898ec"]];
const MONTHS=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
let horizon="2032";
const roots={};
function render(id,node){
  if(!roots[id]) roots[id]=ReactDOM.createRoot(document.getElementById(id));
  roots[id].render(node);
}
const axisTick={fill:"#8496ad",fontSize:11,fontFamily:"var(--font-mono)"};
const tooltipStyle={background:"#172131",border:"1px solid rgba(186,206,232,.24)",
  color:"#edf2f8"};

function fanChart(ser){
  const accent=horizon==="2052"?"#b4a0ff":"#5cc8ff";
  const data=[];
  for(let y=1991;y<=2052;y++){
    const row={year:y};
    if(y<2020){ row.obs=ser.obs_y[y-1991]; }
    else if(y===2020){ const v=ser.obs_y[29];
      row.obs=v; row.fcMed=v; row.b80=v; row.s80=0; row.b50=v; row.s50=0;
      row.p10=row.p25=row.p50=row.p75=row.p90=v; }
    else{ const q=ser.fc_y[y-2021];
      row.fcMed=q[2]; row.b80=q[0]; row.s80=q[4]-q[0];
      row.b50=q[1]; row.s50=q[3]-q[1];
      row.p10=q[0]; row.p25=q[1]; row.p50=q[2]; row.p75=q[3]; row.p90=q[4]; }
    data.push(row);
  }
  function FanTip(props){
    if(!props.active||!props.payload||!props.payload.length) return null;
    const p=props.payload[0].payload;
    const body=p.year<=2020
      ? "Observed: "+fmt(p.obs)+" gray days"
      : "Median "+fmt(p.p50)+" · 50% PI "+fmt(p.p25)+"-"+fmt(p.p75)+
        " · 80% PI "+fmt(p.p10)+"-"+fmt(p.p90);
    return e("div",{style:{...tooltipStyle,padding:"8px 12px",borderRadius:10}},
      e("div",{style:{fontFamily:"var(--font-mono)"}},p.year),e("div",null,body));
  }
  const milestone=props=>{
    const {cx,cy,payload}=props;
    if(!payload||(payload.year!==2032&&payload.year!==2052)) return null;
    return e("g",null,
      e("circle",{cx,cy,r:7,fill:"none",stroke:accent,strokeWidth:1.5}),
      e("circle",{cx,cy,r:3.5,fill:accent,stroke:"#090d14",strokeWidth:1.5}));
  };
  return e(R.ResponsiveContainer,{width:"100%",height:360},
    e(R.ComposedChart,{data,margin:{top:20,right:24,bottom:8,left:8}},
      e("defs",null,
        e("linearGradient",{id:"pi80Grad",x1:"0",y1:"0",x2:"1",y2:"0"},
          e("stop",{offset:"0%",stopColor:accent,stopOpacity:0.16}),
          e("stop",{offset:"100%",stopColor:accent,stopOpacity:0.07})),
        e("pattern",{id:"mistHatch",width:6,height:6,patternUnits:"userSpaceOnUse",
          patternTransform:"rotate(45)"},
          e("line",{x1:0,y1:0,x2:0,y2:6,stroke:accent,strokeOpacity:0.18,
            strokeWidth:1}))),
      e(R.CartesianGrid,{vertical:false,stroke:"rgba(186,206,232,.08)",
        strokeDasharray:"2 4"}),
      e(R.XAxis,{dataKey:"year",tick:axisTick,tickLine:false,
        axisLine:{stroke:"rgba(186,206,232,.16)"},
        ticks:[1991,2000,2010,2020,2032,2042,2052]}),
      e(R.YAxis,{domain:[Math.max(0,Math.floor(Math.min(...ser.obs_y,...ser.fc_y.map(q=>q[0]))/10)*10-10),Math.min(365,Math.ceil(Math.max(...ser.obs_y,...ser.fc_y.map(q=>q[4]))/10)*10+10)],tick:axisTick,tickLine:false,axisLine:false,
        label:{value:"total gray days",angle:-90,position:"insideLeft",
          fill:"#8496ad",fontSize:11}}),
      e(R.Tooltip,{content:e(FanTip),
        cursor:{stroke:"rgba(237,242,248,.28)",strokeDasharray:"3 3"}}),
      e(R.ReferenceArea,{x1:2020,x2:2052,fill:"rgba(186,206,232,.03)",
        ifOverflow:"extendDomain"}),
      e(R.Area,{type:"monotone",dataKey:"b80",stackId:"pi80",stroke:"none",
        fill:"none",tooltipType:"none",isAnimationActive:false,connectNulls:false}),
      e(R.Area,{type:"monotone",dataKey:"s80",stackId:"pi80",stroke:accent,
        strokeOpacity:0.28,strokeWidth:1,
        fill:horizon==="2052"?"url(#mistHatch)":"url(#pi80Grad)",
        tooltipType:"none",isAnimationActive:false,connectNulls:false}),
      e(R.Area,{type:"monotone",dataKey:"b50",stackId:"pi50",stroke:"none",
        fill:"none",tooltipType:"none",isAnimationActive:false,connectNulls:false}),
      e(R.Area,{type:"monotone",dataKey:"s50",stackId:"pi50",stroke:"none",
        fill:accent,fillOpacity:0.22,tooltipType:"none",
        isAnimationActive:false,connectNulls:false}),
      e(R.ReferenceLine,{y:C.obs.total,stroke:"#8496ad",strokeDasharray:"2 4",
        strokeOpacity:0.65}),
      e(R.ReferenceLine,{x:2020,stroke:"#f0b454",strokeWidth:1.5,
        strokeDasharray:"4 3",
        label:{value:"2020 · observation ends",position:"insideTopRight",
          fill:"#f0b454",fontSize:11,fontFamily:"var(--font-mono)"}}),
      e(R.Line,{type:"monotone",dataKey:"obs",stroke:"#e2eaf4",strokeWidth:2,
        dot:false,isAnimationActive:false,connectNulls:false}),
      e(R.Line,{type:"monotone",dataKey:"fcMed",stroke:accent,strokeWidth:2.2,
        strokeDasharray:horizon==="2052"?"3 5":"6 3",dot:milestone,
        isAnimationActive:false,connectNulls:false})));
}

function bucketChart(){
  const rows=[
    {name:"1991-2020 observed",b:C.obs.b,total:C.obs.total,pi:null},
    {name:"2032 extrapolated",b:C.f2032.b,total:C.f2032.q[2],pi:C.f2032.q},
    {name:"2052 extrapolated",b:C.f2052.b,total:C.f2052.q[2],pi:C.f2052.q}
  ].map(r=>{
    const o={name:r.name,total:r.total};
    BUCKETS.forEach(([k],i)=>o[k]=r.b[i]);
    o._pi=r.pi; return o;
  });
  function whiskers(props){
    const xMap=props.xAxisMap&&Object.values(props.xAxisMap)[0];
    if(!xMap||!props.offset) return null;
    const els=[e("line",{key:"base",x1:xMap.scale(C.obs.total),
      x2:xMap.scale(C.obs.total),y1:8,y2:props.height-30,
      stroke:"#e2eaf4",strokeWidth:1,strokeDasharray:"3 3",opacity:0.7})];
    rows.forEach((r,i)=>{
      if(!r._pi) return;
      const y=props.offset.top+(i+0.5)*(props.offset.height/rows.length);
      els.push(e("g",{key:"w"+i},
        e("line",{x1:xMap.scale(r._pi[0]),x2:xMap.scale(r._pi[4]),y1:y,y2:y,
          stroke:"#edf2f8",strokeWidth:2.5}),
        e("line",{x1:xMap.scale(r._pi[0]),x2:xMap.scale(r._pi[0]),
          y1:y-7,y2:y+7,stroke:"#edf2f8",strokeWidth:2.5}),
        e("line",{x1:xMap.scale(r._pi[4]),x2:xMap.scale(r._pi[4]),
          y1:y-7,y2:y+7,stroke:"#edf2f8",strokeWidth:2.5})));
    });
    return e("g",null,els);
  }
  return e(R.ResponsiveContainer,{width:"100%",height:240},
    e(R.BarChart,{data:rows,layout:"vertical",
      margin:{top:10,right:24,bottom:8,left:8}},
      e(R.CartesianGrid,{horizontal:false,stroke:"rgba(186,206,232,.08)",
        strokeDasharray:"2 4"}),
      e(R.XAxis,{type:"number",domain:[0,365],tick:axisTick,tickLine:false,
        axisLine:{stroke:"rgba(186,206,232,.16)"}}),
      e(R.YAxis,{type:"category",dataKey:"name",width:150,
        tick:{fill:"#a8b7ca",fontSize:12},tickLine:false,axisLine:false}),
      e(R.Tooltip,{contentStyle:tooltipStyle,
        formatter:(v,name)=>[fmt(v)+" d",name]}),
      e(R.Legend,null),
      BUCKETS.map(([k,label,color],i)=>
        e(R.Bar,{key:k,dataKey:k,name:label,stackId:"buckets",fill:color,
          fillOpacity:0.92,isAnimationActive:false})),
      e(R.Customized,{component:whiskers})));
}

function seasonalChart(ser){
  const accent=horizon==="2052"?"#b4a0ff":"#5cc8ff";
  const m=ser["m_"+horizon];
  const data=MONTHS.map((name,i)=>({
    month:name,obs:ser.m_obs[i],med:m[i][1],lo:m[i][0],span:m[i][2]-m[i][0],
    hi:m[i][2]
  }));
  return e(R.ResponsiveContainer,{width:"100%",height:300},
    e(R.ComposedChart,{data,margin:{top:16,right:24,bottom:8,left:8}},
      e(R.CartesianGrid,{vertical:false,stroke:"rgba(186,206,232,.08)",
        strokeDasharray:"2 4"}),
      e(R.XAxis,{dataKey:"month",tick:axisTick,tickLine:false,
        axisLine:{stroke:"rgba(186,206,232,.16)"}}),
      e(R.YAxis,{domain:[0,100],tick:axisTick,tickLine:false,axisLine:false,
        tickFormatter:v=>v+"%",
        label:{value:"gray share of days",angle:-90,position:"insideLeft",
          fill:"#8496ad",fontSize:11}}),
      e(R.Tooltip,{contentStyle:tooltipStyle,
        formatter:(v,name)=>[fmt(v)+"%",name]}),
      e(R.Area,{type:"monotone",dataKey:"lo",stackId:"mpi",stroke:"none",
        fill:"none",tooltipType:"none",isAnimationActive:false}),
      e(R.Area,{type:"monotone",dataKey:"span",stackId:"mpi",stroke:"none",
        fill:accent,fillOpacity:0.18,name:horizon+" 80% PI",
        tooltipType:"none",isAnimationActive:false}),
      e(R.Line,{type:"monotone",dataKey:"obs",stroke:"#e2eaf4",strokeWidth:2,
        dot:false,name:"1991-2020 observed",isAnimationActive:false}),
      e(R.Line,{type:"monotone",dataKey:"med",stroke:accent,strokeWidth:2.2,
        strokeDasharray:horizon==="2052"?"3 5":"6 3",dot:false,
        name:horizon+" median",isAnimationActive:false}),
      e(R.Legend,null)));
}

let series=null;
function draw(){
  if(!series) return;
  render("fan-chart",fanChart(series));
  render("bucket-chart",bucketChart());
  render("seasonal-chart",seasonalChart(series));
  const strip=document.getElementById("seasonal-strip");
  if(strip){
    const m=series["m_"+horizon];
    strip.innerHTML=MONTHS.map((name,i)=>{
      const d=m[i][1]-series.m_obs[i];
      const col=Math.abs(d)<1?"var(--delta-neutral)":
        (d<0?"var(--delta-clearer)":"var(--delta-grayer)");
      return "<div style='text-align:center;padding:6px 2px;border:1px solid "+
        "var(--border-subtle);border-radius:8px'><div class='mono' "+
        "style='font-size:.68rem;color:var(--ink-muted)'>"+name+"</div>"+
        "<div class='mono' style='color:"+col+"'>"+signed(d)+"%</div></div>";
    }).join("");
  }
}
document.querySelectorAll("[data-horizon-btn]").forEach(b=>{
  b.addEventListener("click",()=>{
    horizon=b.dataset.horizonBtn;
    document.documentElement.dataset.horizon=horizon;
    document.querySelectorAll("[data-horizon-btn]").forEach(x=>
      x.setAttribute("aria-pressed",x===b?"true":"false"));
    document.querySelectorAll(".horizon-year").forEach(el=>el.textContent=horizon);
    draw();
  });
});
fetch("../../../data/future-series.json").then(r=>r.json()).then(all=>{
  series=all[C.slug]; draw();
}).catch(()=>{
  document.getElementById("fan-chart").innerHTML=
    "<p class='muted'>Forecast series failed to load.</p>";
});
})();
