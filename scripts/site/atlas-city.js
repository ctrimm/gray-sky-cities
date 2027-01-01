/* Noctilucent Atlas city page: observed seasonal detail (1991-2020) plus
   TimesFM forecast section. All data embedded per page (window.CITY,
   window.CITY_DETAIL, window.CITY_FC incl. its series slice) so city pages
   fetch no JSON. Adapted from the observed site detail component and the
   retired /future/ city app. */
"use strict";
const BUCKETS = window.atlasBuckets();
function refreshBuckets(arr, reversed){
  const fresh=window.atlasBuckets();
  if(reversed) fresh.reverse();
  arr.forEach((b,i)=>b[2]=fresh[i][2]);
}
const axisTick = () => ({fill:window.atlasPal().axis,fontSize:11});

/* ---------------- City detail ---------------- */
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const MONTH_DAYS = [31,28,31,30,31,30,31,31,30,31,30,31];
let detailRoot = null;
(function(){
  if(!window.React || !window.Recharts) return;
  const e = React.createElement;
  const R = window.Recharts;
  const STOPS = [[0.13,[56,152,236]],[0.33,[107,184,232]],[0.51,[159,176,196]],
                 [0.66,[108,122,140]],[0.82,[59,70,87]]];
  function shareColor(share){
    for(let i = 0; i < STOPS.length - 1; i++){
      const a = STOPS[i], b = STOPS[i + 1];
      if(share <= b[0] || i === STOPS.length - 2){
        const t = Math.max(0, Math.min(1, (share - a[0]) / (b[0] - a[0])));
        const rgb = a[1].map((v, j) => Math.round(v + (b[1][j] - v) * t));
        return "rgb(" + rgb.join(",") + ")";
      }
    }
  }
  function MonthTip(props){
    if(!props.active || !props.payload || !props.payload.length) return null;
    const d = props.payload[0].payload;
    return e("div", {className:"tip"}, e("b", null, d.month),
      BUCKETS.map(b => e("div", {className:"row", key:b[0]},
        e("span", null, b[1]), e("span", null, d[b[0]].toFixed(1) + " days"))),
      e("div", {className:"row"}, e("span", null, e("b", null, "Gray share")),
        e("span", null, e("b", null, Math.round(d.grayShare) + "%"))));
  }
  function Detail(props){
    const r = props.city, d = props.data;
    const [yearIdx, setYearIdx] = React.useState(29);
    const [playing, setPlaying] = React.useState(false);
    const [speed, setSpeed] = React.useState(1);
    React.useEffect(() => { setYearIdx(29); setPlaying(false); }, [r.city, r.state]);
    React.useEffect(() => {
      if(!playing) return;
      const id = setInterval(() =>
        setYearIdx(i => (i + 1) % 30), 900 / speed);
      return () => clearInterval(id);
    }, [playing, speed]);
    if(!d) return e("p", {className:"muted"}, "No seasonal data for this city.");
    const monthData = d.m.map((m, i) => ({
      month: MONTHS[i], snow: m[0], rain: m[1], dry: m[2], partly: m[3],
      blue: m[4], grayShare: (m[0] + m[1] + m[2]) / MONTH_DAYS[i] * 100}));
    const yearData = d.y.map((y, i) => ({
      year: 1991 + i, snow: y[0], rain: y[1], dry: y[2], partly: y[3],
      blue: y[4], total: y[5]}));
    const cur = yearData[yearIdx];
    const avg = {label: "1991-2020 avg", snow: r.fb.snow, rain: r.fb.rain,
      dry: r.fb.dry, partly: r.fb.partly, blue: r.fb.blue, total: r.fb.total};
    const replayData = [{...cur, label: String(cur.year)}, avg];
    const narrow = window.innerWidth < 640;
    const stat = (label, value) =>
      e("span", {key: label}, e("b", null, value), label);
    return e("div", null,
      e("div", {className:"statgrid"},
        stat("tier", r.tier),
        stat("population", r.pop.toLocaleString("en-US")),
        stat("total gray days/yr", Math.round(r.fb.total)),
        stat("blue days/yr", Math.round(r.fb.blue)),
        stat("overall rank (least gray = 1)", "#" + r.fb.overall + " of 190"),
        stat("tier rank", "#" + r.fb.tier_rank),
        stat("station", r.station),
        stat("days classified", Math.round(r.fb.coverage * 100) + "%")),
      e("h3", null, "Seasonal pattern: average days per month"),
      e(R.ResponsiveContainer, {width:"100%", height: narrow ? 300 : 340},
        e(R.ComposedChart, {data: monthData, margin:{top:8, right:8, bottom:4, left:-14}},
          e(R.CartesianGrid, {vertical:false, stroke:window.atlasPal().grid,strokeDasharray:"2 4"}),
          e(R.XAxis, {dataKey:"month", tick:axisTick(), interval:0, tickLine:false,
            axisLine:{stroke:window.atlasPal().axisLine}}),
          e(R.YAxis, {tick:axisTick(), tickLine:false, axisLine:false}),
          e(R.YAxis, {yAxisId:"share", orientation:"right", domain:[0,100],
            tick:axisTick(), tickLine:false, axisLine:false,
            tickFormatter: v => v + "%"}),
          e(R.Tooltip, {content: e(MonthTip)}),
          BUCKETS.map(b => e(R.Bar, {key:b[0], dataKey:b[0], name:b[1],
            stackId:"days", fill:b[2], isAnimationActive:false})),
          e(R.Line, {yAxisId:"share", dataKey:"grayShare", name:"Gray share",
            stroke:window.atlasPal().observed, strokeWidth:2, dot:{r:3}, isAnimationActive:false}))),
      e("p", {className:"muted"},
        "Bars are average days in each month. The pale line is the share of the month that is gray (snow + rain + dry overcast)."),
      e("h3", null, "Heatmap: gray days by month and year"),
      e("div", {className:"heatwrap"}, e("div", {className:"heat"},
        e("span", {className:"hl", key:"corner"}, ""),
        MONTHS.map(m => e("span", {className:"hm", key:m}, m)),
        d.h.map((rowH, yi) => [
          e("span", {className:"hl", key:"y" + yi}, String(1991 + yi))
        ].concat(rowH.map((g, mi) =>
          e("span", {className:"hc", key: yi + "-" + mi,
            title: MONTHS[mi] + " " + (1991 + yi) + ": " +
              (g < 0 ? "insufficient data" : g.toFixed(1) + " gray days of " + MONTH_DAYS[mi]),
            style:{background: g < 0 ? window.atlasPal().heatMissing : shareColor(g / MONTH_DAYS[mi])}})))))),
      e("p", {className:"muted"},
        "Darker cells are grayer, brighter blue cells clearer. Hover a cell for the exact count; pale gray cells had too few classified days."),
      e("h3", null, "Year-by-year replay"),
      e("div", {className:"replayctl"},
        e("button", {className:"btn primary",
          onClick: () => setPlaying(p => !p)}, playing ? "Pause" : "Play"),
        e("span", {className:"yearread"}, String(cur.year)),
        e("input", {type:"range", min:0, max:29, value:yearIdx,
          "aria-label":"Replay year",
          onChange: ev => { setPlaying(false); setYearIdx(Number(ev.target.value)); }}),
        e("span", {className:"seg", role:"group", "aria-label":"Replay speed"},
          [0.5, 1, 2, 4].map(sp =>
            e("button", {key:sp, "aria-pressed": speed === sp ? "true" : "false",
              onClick: () => setSpeed(sp)}, sp + "x")))),
      e("p", null, cur.year + ": ", e("b", null, Math.round(cur.total) + " total gray days"),
        d.yc && d.yc[yearIdx] < 0.8
          ? " (only " + Math.round(d.yc[yearIdx] * 100) +
            "% of days classified this year, so this total is scaled up and less reliable)"
          : "",
        " vs " + Math.round(avg.total) + " in the 1991-2020 average (" +
        (cur.total >= avg.total ? "+" : "") + Math.round(cur.total - avg.total) + ")."),
      e(R.ResponsiveContainer, {width:"100%", height:170},
        e(R.BarChart, {data: replayData, layout:"vertical",
            margin:{top:4, right:18, bottom:4, left:6}},
          e(R.XAxis, {type:"number", domain:[0,365],
            ticks:[0,60,120,180,240,300,365], tick:axisTick(), tickLine:false,
            axisLine:{stroke:window.atlasPal().axisLine}}),
          e(R.YAxis, {type:"category", dataKey:"label", width:96,
            interval:0, tick:{fill:window.atlasPal().axisStrong,fontSize:11}, tickLine:false,
            axisLine:false}),
          BUCKETS.map(b => e(R.Bar, {key:b[0], dataKey:b[0], name:b[1],
            stackId:"days", fill:b[2], isAnimationActive:false})))),
      e(R.ResponsiveContainer, {width:"100%", height:190},
        e(R.LineChart, {data: yearData, margin:{top:8, right:18, bottom:4, left:-14}},
          e(R.CartesianGrid, {vertical:false, stroke:window.atlasPal().grid,strokeDasharray:"2 4"}),
          e(R.XAxis, {dataKey:"year", tick:axisTick(), tickLine:false,
            axisLine:{stroke:window.atlasPal().axisLine},
            ticks:[1991,1995,2000,2005,2010,2015,2020]}),
          e(R.YAxis, {tick:axisTick(), tickLine:false, axisLine:false,
            domain:["dataMin - 15", "dataMax + 15"]}),
          e(R.Tooltip, {formatter: v => [Math.round(v) + " days", "Total gray"]}),
          e(R.ReferenceLine, {y: avg.total, stroke:window.atlasPal().muted, strokeDasharray:"5 5"}),
          e(R.Line, {dataKey:"total", name:"Total gray", stroke:window.atlasPal().accent2032,
            strokeWidth:2, isAnimationActive:false,
            dot: (p) => p.payload.year === cur.year
              ? e("circle", {key:p.key, cx:p.cx, cy:p.cy, r:6,
                  fill:window.atlasPal().caveat, stroke:window.atlasPal().dotStroke, strokeWidth:2})
              : e("circle", {key:p.key, cx:p.cx, cy:p.cy, r:2.5, fill:window.atlasPal().accent2032})}))),
      e("p", {className:"muted"},
        "Dashed line: 30-year average. Amber dot: the replay year. Yearly totals vary a lot around the average."));
  }
  window.renderDetail = function(cityRow, data){
    if(!detailRoot)
      detailRoot = ReactDOM.createRoot(document.getElementById("detail-body"));
    detailRoot.render(e(Detail, {city: cityRow, data: data,
      key: cityRow.city + cityRow.state}));
  };
})();

/* ---------- forecast section ---------- */
(function(){
"use strict";
const C=window.CITY_FC;
if(!window.React || !window.Recharts){
  document.getElementById("fan-chart").innerHTML=
    "<p class='muted'>Forecast chart library failed to load; the horizon "+
    "cards and bucket table above have the same numbers.</p>";
  return;
}
const e=React.createElement, R=window.Recharts;
const fmt=(v,d=0)=>Number(v).toFixed(d);
const signed=v=>(v>0?"+":"")+fmt(v);
const BUCKETS=window.atlasBuckets().slice().reverse();
const MONTHS=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
let horizon="2032";
const roots={};
function render(id,node){
  if(!roots[id]) roots[id]=ReactDOM.createRoot(document.getElementById(id));
  roots[id].render(node);
}
const axisTick=()=>({fill:window.atlasPal().axis,fontSize:11,fontFamily:"var(--font-mono)"});
const tooltipStyle=()=>({background:window.atlasPal().tipBg,
  border:"1px solid "+window.atlasPal().tipBorder,color:window.atlasPal().tipInk});

function fanChart(ser){
  const accent=horizon==="2052"?window.atlasPal().accent2052:window.atlasPal().accent2032;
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
      e("circle",{cx,cy,r:3.5,fill:accent,stroke:window.atlasPal().dotStroke,strokeWidth:1.5}));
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
      e(R.CartesianGrid,{vertical:false,stroke:window.atlasPal().grid,
        strokeDasharray:"2 4"}),
      e(R.XAxis,{dataKey:"year",tick:axisTick(),tickLine:false,
        axisLine:{stroke:window.atlasPal().axisLine},
        ticks:[1991,2000,2010,2020,2032,2042,2052]}),
      e(R.YAxis,{domain:[Math.max(0,Math.floor(Math.min(...ser.obs_y,...ser.fc_y.map(q=>q[0]))/10)*10-10),Math.min(365,Math.ceil(Math.max(...ser.obs_y,...ser.fc_y.map(q=>q[4]))/10)*10+10)],tick:axisTick(),tickLine:false,axisLine:false,
        label:{value:"total gray days",angle:-90,position:"insideLeft",
          fill:window.atlasPal().axis,fontSize:11}}),
      e(R.Tooltip,{content:e(FanTip),
        cursor:{stroke:window.atlasPal().axisLine,strokeDasharray:"3 3"}}),
      e(R.ReferenceArea,{x1:2020,x2:2052,fill:window.atlasPal().band,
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
      e(R.ReferenceLine,{y:C.obs.total,stroke:window.atlasPal().muted,strokeDasharray:"2 4",
        strokeOpacity:0.65}),
      e(R.ReferenceLine,{x:2020,stroke:window.atlasPal().caveat,strokeWidth:1.5,
        strokeDasharray:"4 3",
        label:{value:"2020 · observation ends",position:"insideTopRight",
          fill:window.atlasPal().caveat,fontSize:11,fontFamily:"var(--font-mono)"}}),
      e(R.Line,{type:"monotone",dataKey:"obs",stroke:window.atlasPal().observed,strokeWidth:2,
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
      stroke:window.atlasPal().observed,strokeWidth:1,strokeDasharray:"3 3",opacity:0.7})];
    rows.forEach((r,i)=>{
      if(!r._pi) return;
      const y=props.offset.top+(i+0.5)*(props.offset.height/rows.length);
      els.push(e("g",{key:"w"+i},
        e("line",{x1:xMap.scale(r._pi[0]),x2:xMap.scale(r._pi[4]),y1:y,y2:y,
          stroke:window.atlasPal().tipInk,strokeWidth:2.5}),
        e("line",{x1:xMap.scale(r._pi[0]),x2:xMap.scale(r._pi[0]),
          y1:y-7,y2:y+7,stroke:window.atlasPal().tipInk,strokeWidth:2.5}),
        e("line",{x1:xMap.scale(r._pi[4]),x2:xMap.scale(r._pi[4]),
          y1:y-7,y2:y+7,stroke:window.atlasPal().tipInk,strokeWidth:2.5})));
    });
    return e("g",null,els);
  }
  return e(R.ResponsiveContainer,{width:"100%",height:240},
    e(R.BarChart,{data:rows,layout:"vertical",
      margin:{top:10,right:24,bottom:8,left:8}},
      e(R.CartesianGrid,{horizontal:false,stroke:window.atlasPal().grid,
        strokeDasharray:"2 4"}),
      e(R.XAxis,{type:"number",domain:[0,365],tick:axisTick(),tickLine:false,
        axisLine:{stroke:window.atlasPal().axisLine}}),
      e(R.YAxis,{type:"category",dataKey:"name",width:150,
        tick:{fill:window.atlasPal().axisStrong,fontSize:12},tickLine:false,axisLine:false}),
      e(R.Tooltip,{contentStyle:tooltipStyle(),
        formatter:(v,name)=>[fmt(v)+" d",name]}),
      e(R.Legend,null),
      BUCKETS.map(([k,label,color],i)=>
        e(R.Bar,{key:k,dataKey:k,name:label,stackId:"buckets",fill:color,
          fillOpacity:0.92,isAnimationActive:false})),
      e(R.Customized,{component:whiskers})));
}

function seasonalChart(ser){
  const accent=horizon==="2052"?window.atlasPal().accent2052:window.atlasPal().accent2032;
  const m=ser["m_"+horizon];
  const data=MONTHS.map((name,i)=>({
    month:name,obs:ser.m_obs[i],med:m[i][1],lo:m[i][0],span:m[i][2]-m[i][0],
    hi:m[i][2]
  }));
  return e(R.ResponsiveContainer,{width:"100%",height:300},
    e(R.ComposedChart,{data,margin:{top:16,right:24,bottom:8,left:8}},
      e(R.CartesianGrid,{vertical:false,stroke:window.atlasPal().grid,
        strokeDasharray:"2 4"}),
      e(R.XAxis,{dataKey:"month",tick:axisTick(),tickLine:false,
        axisLine:{stroke:window.atlasPal().axisLine}}),
      e(R.YAxis,{domain:[0,100],tick:axisTick(),tickLine:false,axisLine:false,
        tickFormatter:v=>v+"%",
        label:{value:"gray share of days",angle:-90,position:"insideLeft",
          fill:window.atlasPal().axis,fontSize:11}}),
      e(R.Tooltip,{contentStyle:tooltipStyle(),
        formatter:(v,name)=>[fmt(v)+"%",name]}),
      e(R.Area,{type:"monotone",dataKey:"lo",stackId:"mpi",stroke:"none",
        fill:"none",tooltipType:"none",isAnimationActive:false}),
      e(R.Area,{type:"monotone",dataKey:"span",stackId:"mpi",stroke:"none",
        fill:accent,fillOpacity:0.18,name:horizon+" 80% PI",
        tooltipType:"none",isAnimationActive:false}),
      e(R.Line,{type:"monotone",dataKey:"obs",stroke:window.atlasPal().observed,strokeWidth:2,
        dot:false,name:"1991-2020 observed",isAnimationActive:false}),
      e(R.Line,{type:"monotone",dataKey:"med",stroke:accent,strokeWidth:2.2,
        strokeDasharray:horizon==="2052"?"3 5":"6 3",dot:false,
        name:horizon+" median",isAnimationActive:false}),
      e(R.Legend,null)));
}

const series=C.series;
function draw(){
  if(!series){ document.getElementById("fan-chart").innerHTML=
    "<p class='muted'>Forecast series unavailable for this city.</p>";
    return; }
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
draw();
document.addEventListener("atlas-themechange",()=>{
  refreshBuckets(BUCKETS,true); draw();
});
})();

/* Render observed detail from the embedded slice; Esc returns home. */
if(window.renderDetail){
  window.renderDetail(window.CITY, window.CITY_DETAIL);
  document.addEventListener("atlas-themechange",()=>{
    refreshBuckets(BUCKETS,false);
    window.renderDetail(window.CITY, window.CITY_DETAIL);
  });
}
else
  document.getElementById("detail-body").innerHTML =
    '<p class="muted">Seasonal chart library failed to load.</p>';
document.addEventListener("keydown", ev => {
  const ae = document.activeElement;
  if(ev.key === "Escape" && !(ae && (ae.tagName === "TEXTAREA" ||
      (ae.tagName === "INPUT" && /text|search/.test(ae.type)))))
    location.href = "../../";
});
