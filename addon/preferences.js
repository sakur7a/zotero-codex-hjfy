(function init(attempt) {
  const select = document.getElementById("chj-model");
  if (!select) {
    if (attempt < 100) window.setTimeout(()=>init(attempt+1),50);
    return;
  }
  const pref="codexHjfyImport.model";
  for (const id of ["chj-folder","chj-library"]) {
    document.getElementById(id).addEventListener("click",()=>{
      Zotero.CodexHjfyImport.openLibrary(id==="chj-folder").catch(e=>window.alert(e.message));
    });
  }
  const source=document.getElementById("chj-origin");
  const sync=()=>{ select.value=Zotero.Prefs.get(pref)||"gpt-6-luna"; };
  Zotero.CodexHjfyImport.list().then(({choices,origin})=>{
    select.replaceChildren();
    for (const slug of choices) {
      const option=document.createElementNS("http://www.w3.org/1999/xhtml","option");
      option.value=slug;
      option.textContent=slug;
      select.appendChild(option);
    }
    sync();
    select.disabled=false;
    source.textContent=origin+" · "+choices.length+" 个可选模型";
    select.addEventListener("change",()=>Zotero.Prefs.set(pref,select.value));
    const token=Zotero.Prefs.registerObserver(pref,sync);
    window.addEventListener("unload",()=>Zotero.Prefs.unregisterObserver(token),{once:true});
  }).catch(e=>{source.textContent=String(e);});
})(0);
