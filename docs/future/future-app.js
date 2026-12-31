/* Noctilucent Atlas /future/ app. Vanilla map/scrubber/table + Recharts compare. */
(function(){
"use strict";
const DATA = window.FUTURE_SUMMARY;           // array, least->most obs gray
const bySlug = {}; DATA.forEach((c,i)=>{ c._i=i; bySlug[c.slug]=c; });
const $ = s => document.querySelector(s);
const fmt = (v,d=0)=>{ if(v==null||isNaN(v)) return "-"; const s=Number(v).toFixed(d); return s==="-0"?"0":s; };
const signed = v => (Math.round(v)>0?"+":"") + fmt(v);
const params = new URLSearchParams(location.search);
let horizon = params.get("horizon")==="2052" ? "2052" : "2032";
let year = parseInt(params.get("year")||horizon,10);
if(!(year>=1991&&year<=2052)) year = parseInt(horizon,10);
let metric = ["total","delta","pi"].includes(params.get("metric")) ? params.get("metric") : "total";
let series = null; // slug -> {obs_y, fc_y}
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const hoverable = matchMedia("(hover: hover)").matches;

function syncUrl(){
  const p = new URLSearchParams();
  p.set("horizon",horizon); p.set("year",year); p.set("metric",metric);
  if(compare.length) p.set("compare",compare.join(";"));
  history.replaceState(null,"","?"+p.toString());
}

/* ---------- horizon ---------- */
function setHorizon(h, jump){
  horizon = h;
  document.documentElement.dataset.horizon = h;
  document.querySelectorAll("[data-horizon-btn]").forEach(b=>{
    b.setAttribute("aria-pressed", b.dataset.horizonBtn===h ? "true":"false");
  });
  document.querySelectorAll(".horizon-year").forEach(el=>el.textContent=h);
  renderTelemetry(); renderShifting(); renderTable(); renderCompareChart();
  if(jump) setYear(parseInt(h,10));
  syncUrl();
}
document.querySelectorAll("[data-horizon-btn]").forEach(b=>{
  b.addEventListener("click",()=>setHorizon(b.dataset.horizonBtn,true));
});

/* ---------- telemetry ---------- */
function median(a){ const s=[...a].sort((x,y)=>x-y); return s[Math.floor(s.length/2)]; }
function renderTelemetry(){
  const deltas = DATA.map(c=>c["f"+horizon].q[2]-c.obs.total);
  const widths = DATA.map(c=>c["f"+horizon].q[4]-c["f"+horizon].q[0]);
  const clear = DATA.filter(c=>{
    const q=c["f"+horizon].q; return q[0]>c.obs.total||q[4]<c.obs.total;
  }).length;
  $("#stat-shift").textContent = signed(median(deltas))+" d";
  $("#stat-clear").textContent = clear+" / 190";
  $("#stat-width").textContent = "±"+fmt(median(widths)/2)+" d";
}

/* ---------- map ---------- */
const RAMP=[[48,[56,152,236]],[115,[107,184,232]],[175,[159,176,196]],
            [235,[108,122,140]],[292,[59,70,87]]];
function rampColor(v){
  v=Math.max(48,Math.min(292,v));
  for(let i=0;i<RAMP.length-1;i++){
    const [v0,c0]=RAMP[i],[v1,c1]=RAMP[i+1];
    if(v<=v1){ const t=(v-v0)/(v1-v0);
      return "rgb("+c0.map((a,j)=>Math.round(a+(c1[j]-a)*t)).join(",")+")"; }
  }
  return "rgb(59,70,87)";
}
function deltaColor(d, clears){
  if(!clears) return "#8496ad";
  const t=Math.max(-1,Math.min(1,d/30));
  return t<0 ? "rgb(82,187,247)" : "rgb(234,140,114)";
}
const dots=[...document.querySelectorAll("#futuremap .dot")];
const halos=[...document.querySelectorAll("#futuremap .halo")];
function cityYear(c,y){
  if(y<=2020){
    if(series && series[c.slug]) return {v:series[c.slug].obs_y[y-1991],w:0};
    return {v:c.obs.total,w:0};
  }
  if(series && series[c.slug]){
    const q=series[c.slug].fc_y[y-2021];
    return {v:q[2],w:(q[4]-q[0])/2,q};
  }
  const q=c["f"+(y<=2037?"2032":"2052")].q;
  return {v:q[2],w:(q[4]-q[0])/2,q};
}
let rafPending=false;
function renderMap(){
  if(rafPending) return; rafPending=true;
  requestAnimationFrame(()=>{
    rafPending=false;
    const haloScale = horizon==="2052" ? 1.18 : 1.0;
    DATA.forEach((c,i)=>{
      const {v,w,q}=cityYear(c,year);
      const dot=dots[i], halo=halos[i];
      if(!dot) return;
      let fill;
      if(metric==="delta"){
        const clears = q ? (q[0]>c.obs.total||q[4]<c.obs.total) : false;
        fill = year<=2020 ? rampColor(v) : deltaColor(v-c.obs.total,clears);
      } else if(metric==="pi"){
        const t=Math.max(0,Math.min(1,w/45));
        fill="rgb("+[56,152,236].map((a,j)=>Math.round(a+([240,180,84][j]-a)*t)).join(",")+")";
      } else fill=rampColor(v);
      dot.setAttribute("fill",fill);
      if(halo){
        if(year>2020 && w>0){
          halo.setAttribute("r", Math.min(24,(5+w*0.42)*haloScale).toFixed(1));
          halo.setAttribute("fill", horizon==="2052" ? "url(#halo-2052)" : "url(#halo-2032)");
          halo.setAttribute("opacity","0.85");
        } else { halo.setAttribute("r","0"); halo.setAttribute("opacity","0"); }
      }
    });
    $("#year-readout").textContent=year;
    const regime=$("#regime-pill");
    if(year<=2020){ regime.textContent="OBSERVED · NOAA"; regime.classList.remove("fc"); }
    else { regime.textContent="EXTRAPOLATED · TIMESFM"; regime.classList.add("fc"); }
    const range=$("#year-range");
    if(range && +range.value!==year) range.value=year;
    const pct=(year-1991)/61*100;
    $("#scrub-fill").style.width=pct+"%";
    $("#scrub-thumb").style.left=pct+"%";
  });
}
function setYear(y, announce){
  year=Math.max(1991,Math.min(2052,y));
  renderMap(); syncUrl();
  if(announce){
    const vals=DATA.map(c=>cityYear(c,year).v);
    $("#scrub-live").textContent = year+" "+(year<=2020?"observed":"TimesFM extrapolation")+
      ": median city "+fmt(median(vals))+" gray days.";
  }
}
/* scrubber */
let playing=false, speed=1, playTimer=null;
function stopPlay(){ playing=false; clearTimeout(playTimer);
  $("#play-btn").textContent="Play"; }
function stepPlay(){
  if(!playing) return;
  if(year>=2052){ stopPlay(); return; }
  setYear(year+1);
  let delay=450/speed;
  if(!reduced && speed<4 && (year===2020||year===2032)) delay+=650;
  if(year>=2052){ stopPlay(); setYear(2052,true); return; }
  playTimer=setTimeout(stepPlay,delay);
}
$("#play-btn").addEventListener("click",()=>{
  if(playing){ stopPlay(); setYear(year,true); return; }
  if(year>=2052) setYear(1991);
  playing=true; $("#play-btn").textContent="Pause"; stepPlay();
});
document.querySelectorAll("[data-speed]").forEach(b=>{
  b.addEventListener("click",()=>{
    speed=parseFloat(b.dataset.speed);
    document.querySelectorAll("[data-speed]").forEach(x=>
      x.setAttribute("aria-pressed",x===b?"true":"false"));
  });
});
$("#year-range").addEventListener("input",e=>{ stopPlay(); setYear(+e.target.value); });
$("#year-range").addEventListener("change",e=>setYear(+e.target.value,true));
document.querySelectorAll("[data-bookmark]").forEach(b=>{
  b.addEventListener("click",()=>{ stopPlay();
    if(b.dataset.bookmark==="avg"){ setYear(2020,true); showBaselineNote(); }
    else setYear(+b.dataset.bookmark,true);
  });
});
function showBaselineNote(){
  const el=$("#baseline-note");
  el.textContent="Showing 2020, the last observed year. Baseline averages (1991-2020) are in the table and city pages.";
  setTimeout(()=>el.textContent="",6000);
}
document.querySelectorAll("[data-metric]").forEach(b=>{
  b.addEventListener("click",()=>{
    metric=b.dataset.metric;
    document.querySelectorAll("[data-metric]").forEach(x=>
      x.setAttribute("aria-pressed",x===b?"true":"false"));
    renderMap(); syncUrl();
  });
});
/* map interaction */
const tip=$("#maptip"), inspector=$("#inspector");
function cityInfo(c){
  const {v,w,q}=cityYear(c,year);
  const f=c["f"+horizon];
  return "<strong>"+c.city+", "+c.state+"</strong> ("+c.tier+")<br>"+
    year+": "+fmt(v)+" gray days"+(year>2020?" (80% PI "+fmt(q[0])+"-"+fmt(q[4])+")":"")+
    "<br>1991-2020 avg: "+fmt(c.obs.total)+" · "+horizon+" median: "+fmt(f.q[2])+
    " ("+signed(f.q[2]-c.obs.total)+" d)";
}
dots.forEach((dot,i)=>{
  const c=DATA[i];
  dot.addEventListener("mouseenter",e=>{
    if(!hoverable) return;
    tip.innerHTML=cityInfo(c); tip.style.display="block";
  });
  dot.addEventListener("mousemove",e=>{
    if(!hoverable) return;
    const wrap=$(".mapstage").getBoundingClientRect();
    tip.style.left=Math.min(wrap.width-310,e.clientX-wrap.left+14)+"px";
    tip.style.top=(e.clientY-wrap.top+14)+"px";
  });
  dot.addEventListener("mouseleave",()=>tip.style.display="none");
  dot.addEventListener("focus",()=>{ tip.innerHTML=cityInfo(c); tip.style.display="block";
    tip.style.left="18px"; tip.style.top="86px"; });
  dot.addEventListener("blur",()=>tip.style.display="none");
  dot.addEventListener("click",()=>{
    if(hoverable){ location.href="city/"+c.slug+"/"; }
    else{
      inspector.innerHTML=cityInfo(c)+
        '<br><a class="btn primary" style="display:inline-block;margin-top:8px" href="city/'+
        c.slug+'/">Open city forecast</a>';
      inspector.classList.add("show");
    }
  });
  dot.addEventListener("keydown",e=>{
    if(e.key==="Enter"||e.key===" "){ e.preventDefault();
      location.href="city/"+c.slug+"/"; }
  });
});
document.querySelectorAll("#futuremap .hit").forEach((hit,i)=>{
  hit.addEventListener("click",()=>dots[i].dispatchEvent(new Event("click")));
});

/* ---------- shifting skies ---------- */
let shiftTier="all", confidentOnly=false;
function dumbbell(c, maxAbs){
  const f=c["f"+horizon], d=f.q[2]-c.obs.total;
  const dLo=f.q[0]-c.obs.total, dHi=f.q[4]-c.obs.total;
  const d25=f.q[1]-c.obs.total, d75=f.q[3]-c.obs.total;
  const clears=dLo>0||dHi<0;
  const X=v=>100+ (v/maxAbs)*96;
  const col=!clears?"var(--delta-neutral)":(d<0?"var(--delta-clearer)":"var(--delta-grayer)");
  return '<div class="dumbbell-row"><div class="city"><a href="city/'+c.slug+'/">'+
    c.city+", "+c.state+'</a><span class="tierbadge">'+c.tier+'</span>'+
    (clears?"":'<div class="weak">80% PI crosses 0</div>')+'</div>'+
    '<svg viewBox="0 0 200 26" width="100%" height="26" aria-hidden="true">'+
    '<line x1="100" y1="2" x2="100" y2="24" stroke="rgba(186,206,232,.35)"/>'+
    '<rect x="'+X(Math.min(dLo,dHi))+'" y="9" width="'+Math.abs(X(dHi)-X(dLo))+
    '" height="8" rx="4" fill="'+col+'" opacity="0.28"/>'+
    '<rect x="'+X(Math.min(d25,d75))+'" y="10.5" width="'+Math.abs(X(d75)-X(d25))+
    '" height="5" rx="2.5" fill="'+col+'" opacity="0.55"/>'+
    '<circle cx="'+X(d)+'" cy="13" r="4.5" fill="'+(clears?col:"var(--bg-surface)")+
    '" stroke="'+col+'" stroke-width="2"/></svg>'+
    '<div class="dumbbell-read">'+signed(d)+' d<span class="pi">['+signed(dLo)+
    ", "+signed(dHi)+"]</span></div></div>";
}
function renderShifting(){
  let pool=DATA.filter(c=>shiftTier==="all"||c.tier===shiftTier);
  if(confidentOnly) pool=pool.filter(c=>{
    const q=c["f"+horizon].q; return q[0]>c.obs.total||q[4]<c.obs.total; });
  const sorted=[...pool].sort((a,b)=>
    (a["f"+horizon].q[2]-a.obs.total)-(b["f"+horizon].q[2]-b.obs.total));
  const clearer=sorted.slice(0,10), grayer=sorted.slice(-10).reverse();
  const maxAbs=Math.max(20,...[...clearer,...grayer].map(c=>
    Math.max(Math.abs(c["f"+horizon].q[0]-c.obs.total),
             Math.abs(c["f"+horizon].q[4]-c.obs.total))));
  $("#shift-clearer").innerHTML=clearer.length?
    clearer.map(c=>dumbbell(c,maxAbs)).join(""):
    '<p class="muted">No cities clear zero at this horizon and filter.</p>';
  $("#shift-grayer").innerHTML=grayer.length?
    grayer.map(c=>dumbbell(c,maxAbs)).join(""):
    '<p class="muted">No cities clear zero at this horizon and filter.</p>';
  const clearCount=DATA.filter(c=>{
    const q=c["f"+horizon].q; return q[0]>c.obs.total||q[4]<c.obs.total; }).length;
  $("#shift-note").textContent=clearCount+" of 190 cities have an 80% interval that "+
    "does not cross their 1991-2020 average in "+horizon+". Hollow dots cross zero: "+
    "weak signal, treat as statistical fog.";
}
document.querySelectorAll("[data-shift-tier]").forEach(b=>{
  b.addEventListener("click",()=>{ shiftTier=b.dataset.shiftTier;
    document.querySelectorAll("[data-shift-tier]").forEach(x=>
      x.setAttribute("aria-pressed",x===b?"true":"false")); renderShifting(); });
});
$("#confident-toggle").addEventListener("click",e=>{
  confidentOnly=!confidentOnly;
  e.currentTarget.setAttribute("aria-pressed",confidentOnly?"true":"false");
  renderShifting();
});

/* ---------- explorer table ---------- */
let sortKey="rank", sortDir=1, tableTier="all", query="";
function whisker(c){
  const f=c["f"+horizon], X=v=>4+(v/365)*152;
  const clears=f.q[0]>c.obs.total||f.q[4]<c.obs.total;
  const col=!clears?"var(--delta-neutral)":
    (f.q[2]<c.obs.total?"var(--delta-clearer)":"var(--delta-grayer)");
  return '<svg viewBox="0 0 160 18" width="160" height="18" aria-hidden="true">'+
    '<line x1="'+X(f.q[0])+'" y1="9" x2="'+X(f.q[4])+'" y2="9" stroke="'+col+
    '" stroke-width="3" opacity="0.4"/>'+
    '<line x1="'+X(c.obs.total)+'" y1="2" x2="'+X(c.obs.total)+
    '" y2="16" stroke="var(--signal-observed)" stroke-width="2"/>'+
    '<circle cx="'+X(f.q[2])+'" cy="9" r="4" fill="'+col+'"/></svg>';
}
function renderTable(){
  let rows=DATA.filter(c=>(tableTier==="all"||c.tier===tableTier)&&
    (c.city+", "+c.state).toLowerCase().includes(query));
  const val=c=>{
    const f=c["f"+horizon];
    switch(sortKey){
      case "city": return c.city;
      case "pop": return c.pop;
      case "obs": return c.obs.total;
      case "median": return f.q[2];
      case "delta": return f.q[2]-c.obs.total;
      case "width": return f.q[4]-f.q[0];
      case "rank": return f.rank;
      default: return f.rank;
    }
  };
  rows.sort((a,b)=>{
    const va=val(a),vb=val(b);
    return (typeof va==="string"?va.localeCompare(vb):va-vb)*sortDir;
  });
  $("#explorer-body").innerHTML=rows.map(c=>{
    const f=c["f"+horizon], d=f.q[2]-c.obs.total;
    const clears=f.q[0]>c.obs.total||f.q[4]<c.obs.total;
    const dcls=!clears?"delta-neutral":(d<0?"delta-clearer":"delta-grayer");
    return "<tr><td class='city'><a href='city/"+c.slug+"/'>"+c.city+", "+c.state+
      "</a> <button class='btn' style='min-height:30px;padding:2px 10px' "+
      "data-add-compare='"+c.slug+"' aria-label='Add "+c.city+" to compare'>+</button></td>"+
      "<td data-col='tier'>"+c.tier+"</td><td data-col='pop'>"+c.pop.toLocaleString()+
      "</td><td data-col='obs'>"+fmt(c.obs.total)+"</td><td>"+fmt(f.q[2])+"</td>"+
      "<td class='"+dcls+"'>"+signed(d)+" <span class='muted'>["+signed(f.q[0]-c.obs.total)+
      ", "+signed(f.q[4]-c.obs.total)+"]</span></td>"+
      "<td data-col='rank'>#"+f.rank+"</td><td>"+whisker(c)+"</td></tr>";
  }).join("");
  document.querySelectorAll("[data-add-compare]").forEach(b=>{
    b.addEventListener("click",()=>addCompare(b.dataset.addCompare));
  });
}
document.querySelectorAll("#explorer th[data-sort]").forEach(th=>{
  th.addEventListener("click",()=>{
    const k=th.dataset.sort;
    if(sortKey===k) sortDir*=-1; else { sortKey=k; sortDir=1; }
    document.querySelectorAll("#explorer th").forEach(x=>x.removeAttribute("aria-sort"));
    th.setAttribute("aria-sort",sortDir>0?"ascending":"descending");
    renderTable();
  });
});
document.querySelectorAll("[data-table-tier]").forEach(b=>{
  b.addEventListener("click",()=>{ tableTier=b.dataset.tableTier;
    document.querySelectorAll("[data-table-tier]").forEach(x=>
      x.setAttribute("aria-pressed",x===b?"true":"false")); renderTable(); });
});
$("#explorer-search").addEventListener("input",e=>{
  query=e.target.value.toLowerCase(); renderTable();
});

/* ---------- compare trajectories ---------- */
let compare=[];
(function initCompare(){
  const raw=params.get("compare");
  if(raw){
    compare=raw.split(";").map(s=>{
      s=s.trim();
      if(bySlug[s]) return s;
      const hit=DATA.find(c=>(c.city+", "+c.state)===s);
      return hit?hit.slug:null;
    }).filter(Boolean).slice(0,4);
  }
  if(!compare.length) compare=["pittsburgh-pa","seattle-wa","phoenix-az"]
    .filter(s=>bySlug[s]);
})();
function addCompare(slug){
  if(compare.includes(slug)||compare.length>=4) return;
  compare.push(slug); renderChips(); renderCompareChart(); syncUrl();
  document.getElementById("compare").scrollIntoView({behavior:reduced?"auto":"smooth"});
}
function renderChips(){
  $("#compare-chips").innerHTML=compare.map(s=>{
    const c=bySlug[s];
    return "<span class='chip'><a href='city/"+s+"/'>"+c.city+", "+c.state+"</a>"+
      "<button data-remove='"+s+"' aria-label='Remove "+c.city+"'>x</button></span>";
  }).join("");
  document.querySelectorAll("[data-remove]").forEach(b=>{
    b.addEventListener("click",()=>{
      compare=compare.filter(s=>s!==b.dataset.remove);
      renderChips(); renderCompareChart(); syncUrl();
    });
  });
}
$("#compare-search").addEventListener("input",e=>{
  const q=e.target.value.toLowerCase(), box=$("#compare-results");
  if(q.length<2){ box.innerHTML=""; return; }
  const hits=DATA.filter(c=>(c.city+", "+c.state).toLowerCase().includes(q))
    .slice(0,8);
  box.innerHTML=hits.map(c=>"<button class='btn' data-pick='"+c.slug+"'>"+
    c.city+", "+c.state+"</button>").join(" ");
  box.querySelectorAll("[data-pick]").forEach(b=>{
    b.addEventListener("click",()=>{ addCompare(b.dataset.pick);
      e.target.value=""; box.innerHTML=""; });
  });
});
const CMP_COLORS=["#5cc8ff","#ea8c72","#2eb89b","#b4a0ff"];
let compareRoot=null;
function renderCompareChart(){
  const el=$("#compare-chart");
  if(!window.Recharts||!series){ return; }
  const e=React.createElement, R=window.Recharts;
  const data=[];
  for(let y=1991;y<=2052;y++){
    const row={year:y};
    compare.forEach(s=>{
      const ser=series[s]; if(!ser) return;
      if(y<=2020) row[s]=ser.obs_y[y-1991];
      else { const q=ser.fc_y[y-2021]; row[s]=q[2];
        row[s+"_lo"]=q[0]; row[s+"_span"]=q[4]-q[0]; }
    });
    data.push(row);
  }
  const kids=[
    e(R.CartesianGrid,{key:"g",vertical:false,stroke:"rgba(186,206,232,.08)",
      strokeDasharray:"2 4"}),
    e(R.XAxis,{key:"x",dataKey:"year",tick:{fill:"#8496ad",fontSize:11,
      fontFamily:"var(--font-mono)"},tickLine:false,
      axisLine:{stroke:"rgba(186,206,232,.16)"}}),
    e(R.YAxis,{key:"y",domain:[0,365],tick:{fill:"#8496ad",fontSize:11,
      fontFamily:"var(--font-mono)"},tickLine:false,axisLine:false,
      label:{value:"total gray days",angle:-90,position:"insideLeft",
        fill:"#8496ad",fontSize:11}}),
    e(R.Tooltip,{key:"t",contentStyle:{background:"#172131",
      border:"1px solid rgba(186,206,232,.24)",color:"#edf2f8"}}),
    e(R.ReferenceLine,{key:"fold",x:2020,stroke:"#f0b454",strokeDasharray:"4 3",
      label:{value:"2020",fill:"#f0b454",fontSize:11,position:"insideTopRight"}}),
    e(R.Legend,{key:"l"})
  ];
  compare.forEach((s,i)=>{
    const c=bySlug[s];
    kids.push(e(R.Area,{key:s+"band",type:"monotone",dataKey:s+"_lo",
      stackId:"band"+i,stroke:"none",fill:"none",tooltipType:"none",
      isAnimationActive:false,connectNulls:false}));
    kids.push(e(R.Area,{key:s+"span",type:"monotone",dataKey:s+"_span",
      stackId:"band"+i,stroke:"none",fill:CMP_COLORS[i],fillOpacity:0.13,
      name:c.city+" 80% PI",tooltipType:"none",isAnimationActive:false,
      connectNulls:false}));
    kids.push(e(R.Line,{key:s,type:"monotone",dataKey:s,stroke:CMP_COLORS[i],
      strokeWidth:2.2,dot:false,name:c.city+", "+c.state,
      isAnimationActive:false,connectNulls:true}));
  });
  if(!compareRoot) compareRoot=ReactDOM.createRoot(el);
  compareRoot.render(e(R.ResponsiveContainer,{width:"100%",height:380},
    e(R.ComposedChart,{data,margin:{top:16,right:24,bottom:8,left:8}},kids)));
  $("#compare-table").innerHTML="<table><thead><tr><th class='city'>City</th>"+
    "<th>1991-2020</th><th>"+horizon+" median</th><th>80% PI</th><th>Shift</th>"+
    "<th>P(grayer)</th></tr></thead><tbody>"+
    compare.map(s=>{ const c=bySlug[s],f=c["f"+horizon],d=f.q[2]-c.obs.total;
      const clears=f.q[0]>c.obs.total||f.q[4]<c.obs.total;
      return "<tr><td class='city'><a href='city/"+s+"/'>"+c.city+", "+c.state+
        "</a></td><td>"+fmt(c.obs.total)+"</td><td>"+fmt(f.q[2])+"</td><td>"+
        fmt(f.q[0])+"-"+fmt(f.q[4])+"</td><td class='"+
        (!clears?"delta-neutral":d<0?"delta-clearer":"delta-grayer")+"'>"+
        signed(d)+" d</td><td>"+fmt(f.p_grayer*100)+"%</td></tr>"; }).join("")+
    "</tbody></table>";
}

/* ---------- init ---------- */
document.documentElement.dataset.horizon=horizon;
document.querySelectorAll("[data-metric]").forEach(b=>
  b.setAttribute("aria-pressed",b.dataset.metric===metric?"true":"false"));
renderChips();
setHorizon(horizon,false);
setYear(year);
fetch("../data/future-series.json").then(r=>r.json()).then(d=>{
  series=d; renderMap(); renderCompareChart();
}).catch(()=>{ $("#baseline-note").textContent=
  "Year-by-year series failed to load; map shows horizon medians."; });
})();
