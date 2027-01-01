/* Noctilucent Atlas homepage: observed record + TimesFM extrapolation.
   Map scrubber / Shifting Skies / telemetry adapted from the retired
   /future/ app; Recharts rankings, compare, and data table from the
   observed site. Data: window.ATLAS_DATA (embedded summary per city,
   least -> most observed gray; map dot order matches) plus lazy-fetched
   data/future-series.json for year-by-year map + compare trajectories. */
(function(){
"use strict";
const DATA = window.ATLAS_DATA;
const bySlug = {}, byKey = {};
DATA.forEach((c,i)=>{ c._i=i; bySlug[c.slug]=c; byKey[c.city+", "+c.state]=c; });
const $ = s => document.querySelector(s);
const fmt = (v,d=0)=>{ if(v==null||isNaN(v)) return "-";
  const s=Number(v).toFixed(d); return s==="-0"?"0":s; };
const signed = v => (Math.round(v)>0?"+":"") + fmt(v);
const params = new URLSearchParams(location.search);

/* Old ?city=City,ST links redirect to the city's subroute. */
(function(){
  const param = params.get("city");
  if(param){
    const i = param.lastIndexOf(",");
    const key = i < 0 ? param
      : param.slice(0,i).trim() + ", " + param.slice(i+1).trim();
    if(byKey[key]){ location.replace("city/" + byKey[key].slug + "/"); return; }
  }
})();

let horizon = params.get("horizon")==="2052" ? "2052" : "2032";
let year = parseInt(params.get("year")||horizon,10);
if(!(year>=1991&&year<=2052)) year = parseInt(horizon,10);
let metric = ["total","delta","pi"].includes(params.get("metric"))
  ? params.get("metric") : "total";
let series = null; // slug -> {obs_y, fc_y, ...}
let urlDirty = false; // only rewrite the URL after a user interaction
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const hoverable = matchMedia("(hover: hover)").matches;
const BUCKETS = window.atlasBuckets();
function refreshBucketColors(){
  const fresh=window.atlasBuckets();
  BUCKETS.forEach((b,i)=>b[2]=fresh[i][2]);
}
const fcOf = c => c.fc["f"+horizon];

function syncUrl(){
  if(!urlDirty) return;
  const p = new URLSearchParams();
  p.set("horizon",horizon); p.set("year",year); p.set("metric",metric);
  if(compare.length)
    p.set("compare", compare.map(s=>bySlug[s].city+","+bySlug[s].state).join(";"));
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
  renderTelemetry(); renderShifting(); renderCompare();
  if(jump) setYear(parseInt(h,10));
  syncUrl();
}
document.querySelectorAll("[data-horizon-btn]").forEach(b=>{
  b.addEventListener("click",()=>{ urlDirty=true;
    setHorizon(b.dataset.horizonBtn,true); });
});

/* ---------- telemetry ---------- */
function median(a){ const s=[...a].sort((x,y)=>x-y), m=s.length>>1;
  return s.length%2 ? s[m] : (s[m-1]+s[m])/2; }
function renderTelemetry(){
  const deltas = DATA.map(c=>fcOf(c).q[2]-c.fb.total);
  const widths = DATA.map(c=>fcOf(c).q[4]-fcOf(c).q[0]);
  const clear = DATA.filter(c=>{
    const q=fcOf(c).q; return q[0]>c.fb.total||q[4]<c.fb.total;
  }).length;
  const medShift = median(deltas);
  $("#stat-shift").textContent = (medShift>0?"+":"")+fmt(medShift,1)+" d";
  $("#stat-clear").textContent = clear+" / 190";
  $("#stat-width").textContent = "±"+fmt(median(widths)/2)+" d";
}

/* ---------- map ---------- */
const RAMP_DARK=[[48,[56,152,236]],[115,[107,184,232]],[175,[159,176,196]],
            [235,[108,122,140]],[292,[59,70,87]]];
const RAMP_LIGHT=[[48,[21,101,192]],[115,[74,144,200]],[175,[122,135,155]],
            [235,[84,99,120]],[292,[38,50,66]]];
const RAMP=()=>document.documentElement.dataset.theme==="dark"?RAMP_DARK:RAMP_LIGHT;
function rampColor(v){
  v=Math.max(48,Math.min(292,v));
  const ramp=RAMP();
  for(let i=0;i<ramp.length-1;i++){
    const [v0,c0]=ramp[i],[v1,c1]=ramp[i+1];
    if(v<=v1){ const t=(v-v0)/(v1-v0);
      return "rgb("+c0.map((a,j)=>Math.round(a+(c1[j]-a)*t)).join(",")+")"; }
  }
  return "rgb(59,70,87)";
}
function deltaColor(d, clears){
  const pal=window.atlasPal();
  if(!clears) return pal.muted; // interval crosses the average
  return d<0 ? pal.accent2032 : (document.documentElement.dataset.theme==="dark" ? "rgb(234,140,114)" : "rgb(184,74,47)");
}
const dots=[...document.querySelectorAll("#atlasmap .dot")];
const halos=[...document.querySelectorAll("#atlasmap .halo")];
function cityYear(c,y){
  if(y<=2020){
    if(series && series[c.slug]) return {v:series[c.slug].obs_y[y-1991],w:0};
    return {v:c.fb.total,w:0};
  }
  if(series && series[c.slug]){
    const q=series[c.slug].fc_y[y-2021];
    return {v:q[2],w:(q[4]-q[0])/2,q};
  }
  const q=c.fc["f"+(y<=2037?"2032":"2052")].q;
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
        const clears = q ? (q[0]>c.fb.total||q[4]<c.fb.total) : false;
        fill = year<=2020 ? rampColor(v) : deltaColor(v-c.fb.total,clears);
      } else if(metric==="pi"){
        const t=Math.max(0,Math.min(1,w/45));
        const lo=document.documentElement.dataset.theme==="dark"?[56,152,236]:[31,127,209];
        const hi=document.documentElement.dataset.theme==="dark"?[240,180,84]:[217,138,31];
        fill="rgb("+lo.map((a,j)=>
          Math.round(a+(hi[j]-a)*t)).join(",")+")";
      } else fill=rampColor(v);
      dot.setAttribute("fill",fill);
      if(halo){
        if(year>2020 && w>0){
          halo.setAttribute("r", Math.min(15,(4+w*0.28)*haloScale).toFixed(1));
          halo.setAttribute("fill",
            horizon==="2052" ? "url(#halo-2052)" : "url(#halo-2032)");
          halo.setAttribute("opacity",(0.55*Math.min(1,(year-2020)/10)).toFixed(2));
        } else { halo.setAttribute("r","0"); halo.setAttribute("opacity","0"); }
      }
    });
    $("#year-readout").textContent=year;
    const regime=$("#regime-pill");
    if(year<=2020){ regime.textContent="OBSERVED · NOAA";
      regime.classList.remove("fc"); }
    else { regime.textContent="EXTRAPOLATED · TIMESFM";
      regime.classList.add("fc"); }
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
    $("#scrub-live").textContent = year+" "+
      (year<=2020?"observed":"TimesFM extrapolation")+
      ": median city "+fmt(median(vals))+" gray days.";
  }
}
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
  urlDirty=true;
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
$("#year-range").addEventListener("input",e=>{
  urlDirty=true; stopPlay(); setYear(+e.target.value); });
$("#year-range").addEventListener("change",e=>setYear(+e.target.value,true));
document.querySelectorAll("[data-bookmark]").forEach(b=>{
  b.addEventListener("click",()=>{ urlDirty=true; stopPlay();
    if(b.dataset.bookmark==="avg"){ setYear(2020,true); showBaselineNote(); }
    else setYear(+b.dataset.bookmark,true);
  });
});
function showBaselineNote(){
  const el=$("#baseline-note");
  el.textContent="Showing 2020, the last observed year. Baseline averages "+
    "(1991-2020) are in the table and city pages.";
  setTimeout(()=>el.textContent="",6000);
}
document.querySelectorAll("[data-metric]").forEach(b=>{
  b.addEventListener("click",()=>{
    urlDirty=true; metric=b.dataset.metric;
    document.querySelectorAll("[data-metric]").forEach(x=>
      x.setAttribute("aria-pressed",x===b?"true":"false"));
    renderMap(); syncUrl();
  });
});
const tip=$("#maptip"), inspector=$("#inspector");
function cityInfo(c){
  const {v,w,q}=cityYear(c,year);
  const f=fcOf(c), b=c.fb;
  return "<strong>"+c.city+", "+c.state+"</strong> ("+c.tier+")<br>"+
    year+": "+fmt(v)+" gray days"+
    (year>2020?" (80% PI "+fmt(q[0])+"-"+fmt(q[4])+")":"")+
    "<br>1991-2020 avg: "+fmt(c.fb.total)+" · "+horizon+" median: "+
    fmt(f.q[2])+" ("+signed(f.q[2]-c.fb.total)+" d, 80% PI "+
    fmt(f.q[0])+"-"+fmt(f.q[4])+")"+
    "<br><span class='muted'>snow "+fmt(b.snow)+", rain "+fmt(b.rain)+
    ", dry overcast "+fmt(b.dry)+", partly "+fmt(b.partly)+
    ", blue "+fmt(b.blue)+"</span>";
}
dots.forEach((dot,i)=>{
  const c=DATA[i];
  dot.addEventListener("mouseenter",()=>{
    if(!hoverable) return;
    tip.innerHTML=cityInfo(c); tip.style.display="block";
  });
  dot.addEventListener("mousemove",e=>{
    if(!hoverable) return;
    const wrap=$(".mapstage").getBoundingClientRect();
    tip.style.left=Math.max(4,Math.min(wrap.width-310,
      e.clientX-wrap.left+14))+"px";
    tip.style.top=(e.clientY-wrap.top+14)+"px";
  });
  dot.addEventListener("mouseleave",()=>tip.style.display="none");
  dot.addEventListener("focus",()=>{ tip.innerHTML=cityInfo(c);
    tip.style.display="block"; tip.style.left="18px"; tip.style.top="86px"; });
  dot.addEventListener("blur",()=>tip.style.display="none");
  dot.addEventListener("click",()=>{
    if(hoverable){ location.href="city/"+c.slug+"/"; }
    else{
      inspector.innerHTML=cityInfo(c)+
        '<br><a class="btn primary" style="display:inline-block;margin-top:8px" '+
        'href="city/'+c.slug+'/">Open city page</a> '+
        '<a class="btn" style="display:inline-block;margin-top:8px" '+
        'href="city/'+c.slug+'/#forecast">Forecast</a>';
      inspector.classList.add("show");
    }
  });
  dot.addEventListener("keydown",e=>{
    if(e.key==="Enter"||e.key===" "){ e.preventDefault();
      location.href="city/"+c.slug+"/"; }
  });
});
document.querySelectorAll("#atlasmap .hit").forEach((hit,i)=>{
  hit.addEventListener("click",()=>dots[i].dispatchEvent(new Event("click")));
});

/* ---------- shifting skies ---------- */
let shiftTier="all", confidentOnly=false;
function dumbbell(c, maxAbs){
  const f=fcOf(c), d=f.q[2]-c.fb.total;
  const dLo=f.q[0]-c.fb.total, dHi=f.q[4]-c.fb.total;
  const d25=f.q[1]-c.fb.total, d75=f.q[3]-c.fb.total;
  const clears=dLo>0||dHi<0;
  const X=v=>100+(v/maxAbs)*96;
  const col=!clears?"var(--delta-neutral)":
    (d<0?"var(--delta-clearer)":"var(--delta-grayer)");
  return '<div class="dumbbell-row"><div class="city">'+
    '<a href="city/'+c.slug+'/#forecast">'+c.city+", "+c.state+'</a>'+
    '<span class="tierbadge">'+c.tier+'</span>'+
    (clears?"":'<div class="weak">80% PI crosses 0</div>')+'</div>'+
    '<svg viewBox="0 0 200 26" width="100%" height="26" aria-hidden="true">'+
    '<line x1="100" y1="2" x2="100" y2="24" class="dumbbell-zero"/>'+
    '<rect x="'+X(Math.min(dLo,dHi))+'" y="9" width="'+Math.abs(X(dHi)-X(dLo))+
    '" height="8" rx="4" fill="'+col+'" opacity="0.28"/>'+
    '<rect x="'+X(Math.min(d25,d75))+'" y="10.5" width="'+
    Math.abs(X(d75)-X(d25))+'" height="5" rx="2.5" fill="'+col+
    '" opacity="0.55"/>'+
    '<circle cx="'+X(d)+'" cy="13" r="4.5" fill="'+
    (clears?col:"var(--bg-surface)")+'" stroke="'+col+
    '" stroke-width="2"/></svg>'+
    '<div class="dumbbell-read">'+signed(d)+' d<span class="pi">['+
    signed(dLo)+", "+signed(dHi)+"]</span></div></div>";
}
function renderShifting(){
  let pool=DATA.filter(c=>shiftTier==="all"||c.tier===shiftTier);
  if(confidentOnly) pool=pool.filter(c=>{
    const q=fcOf(c).q; return q[0]>c.fb.total||q[4]<c.fb.total; });
  const sorted=[...pool].sort((a,b)=>
    (fcOf(a).q[2]-a.fb.total)-(fcOf(b).q[2]-b.fb.total));
  const clearer=sorted.slice(0,10), grayer=sorted.slice(-10).reverse();
  const maxAbs=Math.max(20,...[...clearer,...grayer].map(c=>
    Math.max(Math.abs(fcOf(c).q[0]-c.fb.total),
             Math.abs(fcOf(c).q[4]-c.fb.total))));
  $("#shift-clearer").innerHTML=clearer.length?
    clearer.map(c=>dumbbell(c,maxAbs)).join(""):
    '<p class="muted">No cities clear zero at this horizon and filter.</p>';
  $("#shift-grayer").innerHTML=grayer.length?
    grayer.map(c=>dumbbell(c,maxAbs)).join(""):
    '<p class="muted">No cities clear zero at this horizon and filter.</p>';
  const clearCount=DATA.filter(c=>{
    const q=fcOf(c).q; return q[0]>c.fb.total||q[4]<c.fb.total; }).length;
  $("#shift-note").textContent=clearCount+" of 190 cities have an 80% "+
    "interval that does not cross their 1991-2020 average in "+horizon+
    ". A hollow dot means the interval crosses zero.";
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

/* ---------- Recharts: rankings + compare buckets ---------- */
function chartRow(r){
  return {label:r.city+", "+r.state, city:r.city, state:r.state,
    tier:r.tier, slug:r.slug, blue:r.fb.blue, partly:r.fb.partly,
    dry:r.fb.dry, rain:r.fb.rain, snow:r.fb.snow, total:r.fb.total,
    overall:r.fb.overall, tierRank:r.fb.tier_rank};
}
const axisTick=()=>({fill:window.atlasPal().axis,fontSize:11});
let cmpBucketRoot=null, cmpTrajRoot=null;
(function initCharts(){
  if(!window.React || !window.Recharts){
    document.querySelectorAll("#chart-overall,#chart-tier,#chart-compare,"+
      "#compare-chart").forEach(el=>el.innerHTML=
      '<p class="muted" style="padding:12px">Chart library failed to load; '+
      'the table and downloadable charts below have the same data.</p>');
    return;
  }
  const e=React.createElement, R=window.Recharts;
  function Tip(props){
    if(!props.active||!props.payload||!props.payload.length) return null;
    const d=props.payload[0].payload;
    const rows=BUCKETS.map(b=>e("div",{className:"row",key:b[0]},
      e("span",null,b[1]),e("span",null,Math.round(d[b[0]])+" days")));
    rows.push(e("div",{className:"row",key:"total"},
      e("span",null,e("b",null,"Total gray")),
      e("span",null,e("b",null,Math.round(d.total)+" days"))));
    return e("div",{className:"tip"},
      e("b",null,d.city+", "+d.state+" ("+d.tier+", #"+d.overall+" of 190)"),
      rows);
  }
  function stacked(data,height,labelWidth){
    return e(R.ResponsiveContainer,{width:"100%",height:height},
      e(R.BarChart,{data:data,layout:"vertical",
          margin:{top:6,right:18,bottom:6,left:6},barCategoryGap:"18%"},
        e(R.XAxis,{type:"number",domain:[0,365],tick:axisTick(),
          tickLine:false,axisLine:{stroke:window.atlasPal().axisLine},
          ticks:[0,60,120,180,240,300,365],
          label:{value:"days per year",position:"insideBottomRight",
            offset:-2,fontSize:11,fill:window.atlasPal().axis}}),
        e(R.YAxis,{type:"category",dataKey:"label",width:labelWidth,
          interval:0,tick:{fill:window.atlasPal().axisStrong,fontSize:11},
          tickLine:false,axisLine:false}),
        e(R.CartesianGrid,{horizontal:false,
          stroke:window.atlasPal().grid,strokeDasharray:"2 4"}),
        e(R.Tooltip,{content:e(Tip),
          cursor:{fill:window.atlasPal().cursor}}),
        BUCKETS.map(b=>e(R.Bar,{key:b[0],dataKey:b[0],name:b[1],
          stackId:"days",fill:b[2],isAnimationActive:false,cursor:"pointer",
          onClick:d=>{ location.href="city/"+d.slug+"/"; }}))));
  }
  const narrow=window.innerWidth<640;
  const overallRoot=ReactDOM.createRoot($("#chart-overall"));
  window.renderOverallChart=function(){
    overallRoot.render(stacked(DATA.map(chartRow),190*24+40,narrow?118:168));
  };
  window.renderOverallChart();
  const tierRoot=ReactDOM.createRoot($("#chart-tier"));
  window.renderTierChart=function(tier){ window._tier=tier;
    const inTier=DATA.filter(r=>r.tier===tier);
    const show=inTier.slice(0,8).concat(inTier.slice(-8));
    tierRoot.render(stacked(show.map(chartRow),16*32+50,narrow?118:168));
  };
  window.renderTierChart("mid");
  cmpBucketRoot=ReactDOM.createRoot($("#chart-compare"));
  window.renderCompareBuckets=function(cities){
    if(!cities.length){
      cmpBucketRoot.render(e("p",{className:"muted",style:{padding:"12px"}},
        "Add a city above to compare."));
      return;
    }
    cmpBucketRoot.render(stacked(cities.map(chartRow),
      Math.max(170,cities.length*68+50),narrow?118:168));
  };
})();
document.querySelectorAll("#chartTierSeg button").forEach(b=>
  b.addEventListener("click",()=>{
    document.querySelectorAll("#chartTierSeg button").forEach(x=>
      x.setAttribute("aria-pressed",x===b?"true":"false"));
    if(window.renderTierChart) window.renderTierChart(b.dataset.tier);
  }));

/* ---------- compare: buckets + trajectories + table ---------- */
let compare=[];
(function initCompare(){
  const raw=params.get("compare");
  if(raw){
    compare=raw.split(";").map(s=>{
      s=s.trim();
      if(bySlug[s]) return s; // old /future/ links used slugs
      const i=s.lastIndexOf(",");
      const key=i<0?s:s.slice(0,i).trim()+", "+s.slice(i+1).trim();
      return byKey[key]?byKey[key].slug:null;
    }).filter(Boolean).slice(0,4);
  }
  if(!compare.length) compare=["pittsburgh-pa","seattle-wa","phoenix-az"]
    .filter(s=>bySlug[s]);
})();
const cmpMsg=$("#cmpmsg");
function addCompare(slug, scroll){
  const c=bySlug[slug];
  if(compare.includes(slug)){
    cmpMsg.textContent=c.city+", "+c.state+" is already in the comparison.";
    return;
  }
  if(compare.length>=4){
    cmpMsg.textContent="Four cities max; remove one first."; return;
  }
  cmpMsg.textContent=""; urlDirty=true;
  compare.push(slug); renderCompare(); syncUrl();
  if(scroll) $("#compare").scrollIntoView(
    {behavior:reduced?"auto":"smooth",block:"start"});
}
function renderCompare(){
  const cities=compare.map(s=>bySlug[s]);
  $("#cmpchips").innerHTML=cities.map(c=>
    '<span class="chip"><a href="city/'+c.slug+'/">'+c.city+", "+c.state+
    '</a><button data-remove="'+c.slug+'" aria-label="Remove '+c.city+
    '">&times;</button></span>').join("");
  document.querySelectorAll("[data-remove]").forEach(b=>{
    b.addEventListener("click",()=>{
      urlDirty=true;
      compare=compare.filter(s=>s!==b.dataset.remove);
      renderCompare(); syncUrl();
    });
  });
  if(window.renderCompareBuckets) window.renderCompareBuckets(cities);
  renderCompareTraj(cities);
  renderCompareTable(cities);
}
function renderCompareTable(cs){
  const tbl=$("#cmptable");
  if(!cs.length){ tbl.innerHTML=""; return; }
  const totals=cs.map(r=>r.fb.total);
  const least=Math.min(...totals), most=Math.max(...totals);
  const fcCell=(r,h)=>{
    const f=r.fc["f"+h], d=f.q[2]-r.fb.total;
    const clears=f.q[0]>r.fb.total||f.q[4]<r.fb.total;
    return fmt(f.q[2])+" ["+fmt(f.q[0])+"-"+fmt(f.q[4])+"] ("+
      signed(d)+" d"+(clears?"":", PI crosses avg")+")";
  };
  const rowsDef=[
    ["Tier",r=>r.tier],
    ["Population",r=>r.pop.toLocaleString("en-US")],
    ["Blue/clear",r=>fmt(r.fb.blue)],
    ["Partly cloudy",r=>fmt(r.fb.partly)],
    ["Dry overcast",r=>fmt(r.fb.dry)],
    ["Rain",r=>fmt(r.fb.rain)],
    ["Snow",r=>fmt(r.fb.snow)],
    ["Total gray 1991-2020",r=>fmt(r.fb.total),"total"],
    ["Overall rank (least gray = 1)",r=>"#"+r.fb.overall+" of 190"],
    ["Tier rank",r=>"#"+r.fb.tier_rank],
    ["NOAA CCD overcast days",r=>fmt(r.ccd.overcast)],
    ["2032 gray, median [80% PI]",r=>fcCell(r,"2032")],
    ["2052 gray, median [80% PI]",r=>fcCell(r,"2052")],
    ["P(grayer than avg) 2032 / 2052",
      r=>fmt(r.fc.f2032.p*100)+"% / "+fmt(r.fc.f2052.p*100)+"%"]
  ];
  let html="<thead><tr><th>Measure</th>"+
    cs.map(r=>"<th>"+r.city+", "+r.state+"</th>").join("")+
    "</tr></thead><tbody>";
  rowsDef.forEach(def=>{
    html+="<tr><td>"+def[0]+"</td>"+cs.map(r=>{
      let cls="";
      if(def[2]==="total"&&cs.length>1){
        if(r.fb.total===least) cls=' class="best"';
        if(r.fb.total===most) cls=' class="worst"';
      }
      return "<td"+cls+">"+def[1](r)+"</td>";
    }).join("")+"</tr>";
  });
  tbl.innerHTML=html+"</tbody>";
}
const CMP_COLORS=()=>window.atlasPal().cmp;
function renderCompareTraj(cities){
  const el=$("#compare-chart");
  if(!window.Recharts) return;
  if(!series){
    el.innerHTML='<p class="muted" style="padding:12px">'+
      'Loading trajectories...</p>';
    return;
  }
  if(!cities.length){
    el.innerHTML='<p class="muted" style="padding:12px">'+
      'Add a city above to compare trajectories.</p>';
    cmpTrajRoot=null;
    return;
  }
  const e=React.createElement, R=window.Recharts;
  const data=[];
  for(let y=1991;y<=2052;y++){
    const row={year:y};
    cities.forEach(c=>{
      const ser=series[c.slug]; if(!ser) return;
      if(y<=2020) row[c.slug]=ser.obs_y[y-1991];
      else{ const q=ser.fc_y[y-2021]; row[c.slug]=q[2];
        row[c.slug+"_lo"]=q[0]; row[c.slug+"_span"]=q[4]-q[0]; }
    });
    data.push(row);
  }
  const kids=[
    e(R.CartesianGrid,{key:"g",vertical:false,
      stroke:window.atlasPal().grid,strokeDasharray:"2 4"}),
    e(R.XAxis,{key:"x",dataKey:"year",tick:axisTick(),tickLine:false,
      axisLine:{stroke:window.atlasPal().axisLine},
      ticks:[1991,2000,2010,2020,2032,2042,2052]}),
    e(R.YAxis,{key:"y",domain:[0,365],tick:axisTick(),tickLine:false,
      axisLine:false,label:{value:"total gray days",angle:-90,
        position:"insideLeft",fill:window.atlasPal().axis,fontSize:11}}),
    e(R.Tooltip,{key:"t",contentStyle:{background:window.atlasPal().tipBg,
      border:"1px solid "+window.atlasPal().tipBorder,color:window.atlasPal().tipInk},
      formatter:(v,name)=>[fmt(v)+" d",name]}),
    e(R.ReferenceLine,{key:"fold",x:2020,stroke:window.atlasPal().caveat,
      strokeDasharray:"4 3",label:{value:"2020",fill:window.atlasPal().caveat,
        fontSize:11,position:"insideTopRight"}}),
    e(R.Legend,{key:"l"})
  ];
  cities.forEach((c,i)=>{
    kids.push(e(R.Area,{key:c.slug+"band",type:"monotone",
      dataKey:c.slug+"_lo",stackId:"band"+i,stroke:"none",fill:"none",
      tooltipType:"none",isAnimationActive:false,connectNulls:false}));
    kids.push(e(R.Area,{key:c.slug+"span",type:"monotone",
      dataKey:c.slug+"_span",stackId:"band"+i,stroke:"none",
      fill:CMP_COLORS()[i],fillOpacity:0.13,name:c.city+" 80% PI",
      tooltipType:"none",isAnimationActive:false,connectNulls:false}));
    kids.push(e(R.Line,{key:c.slug,type:"monotone",dataKey:c.slug,
      stroke:CMP_COLORS()[i],strokeWidth:2.2,dot:false,
      name:c.city+", "+c.state,isAnimationActive:false,connectNulls:true}));
  });
  if(!cmpTrajRoot) cmpTrajRoot=ReactDOM.createRoot(el);
  cmpTrajRoot.render(e(R.ResponsiveContainer,{width:"100%",height:380},
    e(R.ComposedChart,{data,margin:{top:16,right:24,bottom:8,left:8}},kids)));
}
(function initCompareSearch(){
  const input=$("#cmpq"), box=$("#cmpresults");
  input.addEventListener("input",()=>{
    const q=input.value.trim().toLowerCase();
    if(q.length<2){ box.style.display="none"; return; }
    const hits=DATA.filter(r=>
      (r.city+" "+r.state).toLowerCase().includes(q)).slice(0,8);
    box.innerHTML=hits.map(r=>
      '<button data-slug="'+r.slug+'"><span>'+r.city+", "+r.state+
      ' <span class="badge">'+r.tier+'</span></span><span class="muted">'+
      fmt(r.fb.total)+" gray</span></button>").join("");
    box.style.display=hits.length?"block":"none";
    box.querySelectorAll("button").forEach(b=>
      b.addEventListener("click",()=>{
        addCompare(b.dataset.slug,false);
        input.value=""; box.style.display="none";
      }));
  });
  document.addEventListener("click",ev=>{
    if(!box.contains(ev.target)&&ev.target!==input)
      box.style.display="none";
  });
  document.addEventListener("keydown",ev=>{
    if(ev.key==="Escape"){ box.style.display="none";
      if(document.activeElement) document.activeElement.blur(); }
  });
})();

/* ---------- data table ---------- */
const COLS={
 fb:[["overall","Rank"],["city","City"],["tier","Tier"],["pop","Population"],
  ["snow","Snow"],["rain","Rain"],["dry","Dry overcast"],["partly","Partly"],
  ["blue","Blue"],["total","Gray"],["tier_rank","Tier rank"],
  ["coverage","Coverage"],["f2032","2032 gray [80% PI]"],
  ["f2052","2052 gray [80% PI]"]],
 ccd:[["overall","Rank"],["city","City"],["tier","Tier"],["pop","Population"],
  ["blue","Blue/clear"],["partly","Partly"],["overcast","Overcast"],
  ["rain","Rain (overlay)"],["snow","Snow (overlay)"],["tier_rank","Tier rank"],
  ["years","Cloud record (yrs)"],["f2032","2032 gray [80% PI]"],
  ["f2052","2052 gray [80% PI]"]]
};
const NOTES={
 fb:"Five-bucket priority classification, 1991-2020, scaled to 365 days. "+
   "Coverage is the share of days classified; median 98%, minimum 81% "+
   "(Denver). 2032/2052 columns are TimesFM medians with 80% intervals; "+
   "muted cells have intervals crossing the 1991-2020 average.",
 ccd:"NOAA CCD sky means over each station's period of record (blue + partly "+
   "+ overcast = 364-366 after rounding); rain/snow are a 1991-2020 GHCN "+
   "overlay and double-count sky days if added. 2032/2052 columns are "+
   "five-bucket TimesFM medians with 80% intervals."
};
let tstate={tier:"all",ds:"fb",q:"",sortKey:"overall",sortDir:1};
const thead=document.querySelector("#tbl thead");
const tbody=document.querySelector("#tbl tbody");
function tval(row,key){
  if(key==="city") return row.city+", "+row.state;
  if(key==="tier") return row.tier;
  if(key==="pop") return row.pop;
  if(key==="f2032"||key==="f2052") return row.fc[key].q[2];
  return row[tstate.ds][key];
}
function tfmt(row,key){
  const v=tval(row,key);
  if(key==="city")
    return '<a class="citylink" href="city/'+row.slug+'/">'+v+"</a>"+
      '<button class="addcmp" title="Add to comparison" aria-label="Add '+
      v+' to comparison" data-add="'+row.slug+'">+</button>';
  if(key==="tier") return '<span class="badge">'+v+"</span>";
  if(key==="pop") return v.toLocaleString("en-US");
  if(key==="coverage") return Math.round(v*100)+"%";
  if(key==="total"||key==="overcast")
    return '<span class="gray">'+fmt(v)+"</span>";
  if(key==="f2032"||key==="f2052"){
    const f=row.fc[key], d=f.q[2]-row.fb.total;
    const clears=f.q[0]>row.fb.total||f.q[4]<row.fb.total;
    const cls=!clears?"delta-neutral":(d<0?"delta-clearer":"delta-grayer");
    return '<span class="fc-cell"><span class="med">'+fmt(f.q[2])+
      '</span> <span class="'+cls+'">'+signed(d)+'</span>'+
      '<span class="pi">['+fmt(f.q[0])+"-"+fmt(f.q[4])+"]</span></span>";
  }
  return fmt(v);
}
function renderTable(){
  const cols=COLS[tstate.ds];
  thead.innerHTML="<tr>"+cols.map(c=>
    '<th data-key="'+c[0]+'" tabindex="0" scope="col"'+
    (c[0]==="city"?' class="city"':"")+
    (tstate.sortKey===c[0]
      ?' aria-sort="'+(tstate.sortDir>0?"ascending":"descending")+'"':"")+
    ">"+c[1]+(tstate.sortKey===c[0]
      ?(tstate.sortDir>0?" &#9650;":" &#9660;"):"")+"</th>").join("")+"</tr>";
  thead.querySelectorAll("th").forEach(th=>{
    const sort=()=>{
      const k=th.dataset.key;
      if(tstate.sortKey===k) tstate.sortDir*=-1;
      else{ tstate.sortKey=k; tstate.sortDir=1; }
      renderTable();
    };
    th.addEventListener("click",sort);
    th.addEventListener("keydown",ev=>{
      if(ev.key==="Enter"||ev.key===" "){ ev.preventDefault(); sort(); }
    });
  });
  let rows=DATA.filter(r=>
    (tstate.tier==="all"||r.tier===tstate.tier)&&
    (r.city+" "+r.state).toLowerCase().includes(tstate.q));
  rows.sort((a,b)=>{
    const va=tval(a,tstate.sortKey), vb=tval(b,tstate.sortKey);
    return (typeof va==="string"?va.localeCompare(vb):va-vb)*tstate.sortDir;
  });
  tbody.innerHTML=rows.map(r=>"<tr>"+cols.map(c=>
    '<td data-key="'+c[0]+'"'+(c[0]==="city"?' class="city"':"")+">"+
    tfmt(r,c[0])+"</td>").join("")+"</tr>").join("");
  tbody.querySelectorAll(".addcmp").forEach(b=>
    b.addEventListener("click",()=>addCompare(b.dataset.add,true)));
  $("#count").textContent=rows.length+" of 190 cities";
  $("#tblnote").textContent=NOTES[tstate.ds];
}
$("#q").addEventListener("input",e=>{
  tstate.q=e.target.value.trim().toLowerCase(); renderTable();
});
function seg(id,attr,apply){
  document.querySelectorAll("#"+id+" button").forEach(b=>
    b.addEventListener("click",()=>{
      document.querySelectorAll("#"+id+" button").forEach(x=>
        x.setAttribute("aria-pressed",x===b?"true":"false"));
      apply(b.dataset[attr]); renderTable();
    }));
}
seg("tierSeg","tier",v=>tstate.tier=v);
seg("dsSeg","ds",v=>{ tstate.ds=v; tstate.sortKey="overall";
  tstate.sortDir=1; });

document.addEventListener("atlas-themechange",()=>{
  refreshBucketColors();
  renderMap(); renderShifting();
  if(window.renderOverallChart) window.renderOverallChart();
  if(window.renderTierChart) window.renderTierChart(window._tier||"mid");
  renderCompare();
});

/* ---------- init ---------- */
document.documentElement.dataset.horizon=horizon;
document.querySelectorAll("[data-metric]").forEach(b=>
  b.setAttribute("aria-pressed",b.dataset.metric===metric?"true":"false"));
renderTable();
setHorizon(horizon,false);
setYear(year);
fetch("data/future-series.json").then(r=>r.json()).then(d=>{
  series=d; renderMap(); renderCompare();
}).catch(()=>{ $("#baseline-note").textContent=
  "Year-by-year series failed to load; map shows horizon medians and "+
  "compare trajectories are unavailable."; });
})();
