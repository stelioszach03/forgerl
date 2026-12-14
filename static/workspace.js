/* A URL selects the working view. Keep existing study state and fetched traces intact. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const nav = [...document.querySelectorAll('.site-header [data-desk]')];
  const names = {home:"ForgeRL",trial:"Live trial",repairs:"Repairs",studies:"Results",method:"Methods",audit:"Verifier audit",pair:"Compare repairs"};
  const viewOf = id => {
    if (id === "compare-runs") return "pair";
    if (id === "protocol") return "method";
    if (id === "live-trial") return "trial";
    if (id === "verification-study") return "audit";
    if (id === "studies" || id === "comparison-title" || id === "chart-title") return "studies";
    if (["explorer","task-title","recorded-run","run-title"].includes(id)) return "repairs";
    return "home";
  };
  function show(id) {
    const desk=viewOf(id);
    const old=document.body.dataset.desk;
    document.body.dataset.desk=desk;
    const section=desk==="pair"?"repairs":desk==="audit"?"studies":desk;
    for(const link of nav) {
      if(link.dataset.desk===section) link.setAttribute("aria-current","page");
      else link.removeAttribute("aria-current");
    }
    for (const link of document.querySelectorAll(".archive-switch a")) {
      if(viewOf(link.hash.slice(1))===desk) link.setAttribute("aria-current","location");
      else link.removeAttribute("aria-current");
    }
    const prefix=desk==="home"?"ForgeRL":names[desk]+" | ForgeRL";
    document.title=prefix+" · Coding agent evaluation · Stelios Zacharioudakis";
    if (old!==desk) {
      if (desk!=="repairs" && $("replay-play")?.getAttribute("aria-pressed")==="true") $("replay-play").click();
      if (desk==="studies") window.dispatchEvent(new Event("resize"));
    }
  }
  function route(id,focus=false) {
    if(id==="compare-runs" && $("compare-runs").hidden) return;
    show(id);
    if(!focus) return;
    const top = ["comparison","explorer","studies","protocol","verification-study","live-trial"].includes(id);
    const entry={"comparison":"page-title","explorer":"explorer-title","studies":"archive-title","protocol":"protocol-title","verification-study":"audit-title","live-trial":$("live-trial").hidden?"trial-fallback":"live-title"};
    const el=$(entry[id]||id);
    if(top) window.scrollTo({top:0,behavior:"instant"});
    else el?.scrollIntoView({block:"start",behavior:"instant"});
    if(el){if(!el.hasAttribute("tabindex"))el.tabIndex=-1;el.focus({preventScroll:true});}
  }
  function linkState(hash) {
    const url=new URL(location.href);
    for(const key of ["task","run","tab","file","context","compare","repair","cohort","model","strategy"])url.searchParams.delete(key);
    url.hash=hash;
    return url;
  }
  document.addEventListener("forge:reveal",e=>show(e.detail.target));
  for (const link of [...nav,...document.querySelectorAll(".archive-switch a")]) {
    link.addEventListener("click",event=>{
      if(event.defaultPrevented||event.button||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey)return;
      event.preventDefault();
      const target=link.hash.slice(1), url=linkState(link.hash);
      if(location.href!==url.href)history.pushState({desk:true},"",url);
      route(target,true);
    });
  }
  for (const anchor of document.querySelectorAll('.method-lead a[href="#transfer"]')) {
    anchor.addEventListener("click",event=>{
      if(event.defaultPrevented||event.button||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey)return;
      event.preventDefault();
      history.pushState({desk:true},"",linkState(anchor.hash));
      route("transfer",true);
    });
  }
  const restore=()=>{
    const id=location.hash.slice(1)||"comparison";
    if(id==='main')return;
    if(id==="compare-runs"&&$('compare-runs').hidden){
      // The recording module restores an asynchronous pair on initial navigation.
      return;
    }
    route(id,false);
  };
  window.addEventListener("hashchange",restore);
  window.addEventListener("popstate",restore);
  function version() {
    const pilot=$("study-select").value==="v0.3-pilot1";
    document.body.classList.toggle("older-catalog",!pilot);
    $("pilot-compare").hidden=pilot;
  }
  $("study-select").addEventListener("change",()=>{
    const panel=document.body.dataset.desk;
    queueMicrotask(()=>{
      version();
      const target=panel==='repairs'?'explorer':'studies';
      history.replaceState({desk:true},"",linkState("#"+target));
      show(target);
    });
  });
  const id=location.hash.slice(1);
  show(id==="compare-runs"?"explorer":id);
  document.addEventListener("DOMContentLoaded",version);
  document.addEventListener("forge:version",version);
})();
