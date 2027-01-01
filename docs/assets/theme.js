/* Theme: light by default, dark opt-in, persisted. Loaded in <head> so the
   stored choice applies before first paint. */
(function(){
"use strict";
var KEY="gray-sky-theme";
var stored=null;
try{ stored=localStorage.getItem(KEY); }catch(e){}
var theme = stored==="dark" ? "dark" : "light";
document.documentElement.dataset.theme=theme;

var PAL={
  light:{blue:"#1f7fd1",partly:"#84b8dd",dry:"#64748b",rain:"#14957a",
    snow:"#bcd2e8",axis:"#57667a",axisStrong:"#3d4a5c",
    grid:"rgba(30,41,59,.10)",axisLine:"rgba(30,41,59,.22)",
    tipBg:"#ffffff",tipBorder:"rgba(30,41,59,.28)",tipInk:"#17202b",
    observed:"#334155",accent2032:"#0b6fa4",accent2052:"#6d4fc2",
    caveat:"#8f5c04",muted:"#57667a",dotStroke:"#ffffff",
    cursor:"rgba(11,111,164,.08)",band:"rgba(30,41,59,.05)",
    heatMissing:"#ddd5c3",cmp:["#0b6fa4","#b84a2f","#14957a","#6d4fc2"]},
  dark:{blue:"#3898ec",partly:"#7fb4dc",dry:"#6c7a8c",rain:"#2eb89b",
    snow:"#d6e4f2",axis:"#8496ad",axisStrong:"#a8b7ca",
    grid:"rgba(186,206,232,.08)",axisLine:"rgba(186,206,232,.16)",
    tipBg:"#172131",tipBorder:"rgba(186,206,232,.24)",tipInk:"#edf2f8",
    observed:"#e2eaf4",accent2032:"#5cc8ff",accent2052:"#b4a0ff",
    caveat:"#f0b454",muted:"#8496ad",dotStroke:"#090d14",
    cursor:"rgba(92,200,255,.08)",band:"rgba(186,206,232,.03)",
    heatMissing:"#24344c",cmp:["#5cc8ff","#ea8c72","#2eb89b","#b4a0ff"]}
};
window.atlasPal=function(){ return PAL[document.documentElement.dataset.theme]||PAL.light; };
window.atlasBuckets=function(){
  var p=window.atlasPal();
  return [["blue","Blue/clear",p.blue],["partly","Partly cloudy",p.partly],
    ["dry","Dry overcast",p.dry],["rain","Rain",p.rain],["snow","Snow",p.snow]];
};
function syncToggle(){
  document.querySelectorAll(".theme-toggle").forEach(function(b){
    var dark=document.documentElement.dataset.theme==="dark";
    b.textContent=dark?"Light":"Dark";
    b.setAttribute("aria-pressed",dark?"true":"false");
    b.setAttribute("aria-label",dark?"Switch to light theme":"Switch to dark theme");
  });
}
document.addEventListener("DOMContentLoaded",function(){
  syncToggle();
  document.querySelectorAll(".theme-toggle").forEach(function(b){
    b.addEventListener("click",function(){
      var next=document.documentElement.dataset.theme==="dark"?"light":"dark";
      document.documentElement.dataset.theme=next;
      try{ localStorage.setItem(KEY,next); }catch(e){}
      syncToggle();
      document.dispatchEvent(new CustomEvent("atlas-themechange",{detail:next}));
    });
  });
});
})();
