var root, active = new Set(), menuID = "codex-hjfy-import";
function install() {}
function uninstall() {}
function parse(raw) {
  return raw.trim().match(/^(?:(?:https?:\/\/)?(?:www\.)?arxiv\.org\/(?:abs|pdf|html)\/|arxiv:\s*|(?:https?:\/\/doi\.org\/)?10\.48550\/arxiv\.)?(\d{4}\.\d{4,5}(?:v[1-9]\d*)?)(?:\.pdf)?\/?(?:[?#].*)?$/i)?.[1].toLowerCase();
}
async function find(base) {
  let search = new Zotero.Search();
  search.libraryID = Zotero.Libraries.userLibraryID;
  search.addCondition("quicksearch-fields", "contains", base);
  let found = new Map();
  let pattern = new RegExp("(?:^|arxiv[:.\\s]+|arxiv\\.org/(?:abs|pdf|html)/)" + base.replace(".", "\\.") + "(?:v\\d+)?(?!\\d)", "i");
  for (let item of await Zotero.Items.getAsync(await search.search())) {
    if (item.deleted || item.isNote()) continue;
    if (!["archiveID","DOI","url","extra","number","title"].some(k=>pattern.test(item.getField(k)))) continue;
    if (item.parentItemID) item = await Zotero.Items.getAsync(item.parentItemID);
    if (item.isRegularItem() && !item.deleted) found.set(item.id,item);
  }
  if (found.size>1) {
    let selected = Zotero.getActiveZoteroPane().getSelectedItems();
    if (selected.length===1 && found.has(selected[0].id)) return selected[0];
    throw Error("找到多条同编号文献，请在我的文库中选中目标条目后重试。");
  }
  return [...found.values()][0];
}
const modelPref="codexHjfyImport.model";
function selectedModel() {
  return Zotero.Prefs.get(modelPref) || "gpt-6-luna";
}
async function prepareWorker(win,id) {
    let dir=Services.env.get("LOCALAPPDATA")+"\\LunaPaper\\imports\\"+id+"-"+Date.now();
    await win.IOUtils.makeDirectory(dir,{createAncestors:true});
    let read=async name=>{ let response=await win.fetch(root+name); return response.text(); };
    await win.IOUtils.writeUTF8(dir+"\\worker.py",await read("worker.py"));
    await win.IOUtils.write(dir+"\\engine.pyz",win.Uint8Array.from(win.atob(await read("engine.b64")),c=>c.charCodeAt(0)));
    return dir;
}
let listing;
const modelObservers=new Map();
function listModels() {
  if (!listing) listing=discoverModels(Zotero.getMainWindow());
  return listing;
}
async function discoverModels(win) {
  let choices=[];
  try {
    let home=Services.env.get("CODEX_HOME") || Services.env.get("USERPROFILE")+"\\.codex";
    let path=home+"\\models_cache.json", cache=await win.IOUtils.readJSON(path);
    choices=cache.models.filter(m=>m.visibility==="list" && /^[a-zA-Z0-9][a-zA-Z0-9_.-]*$/.test(m.slug)
      && (!m.supported_reasoning_levels?.length || m.supported_reasoning_levels.some(l=>l.effort==="low"))).map(m=>m.slug);
    let age=Date.now()-(await win.IOUtils.stat(path)).lastModified;
    if (age>=-2000 && age<=3600000 && choices.includes(selectedModel()))
      return {choices,origin:"Codex 本地缓存"};
  } catch(e) { Zotero.debug(String(e)); }
  try {
    let dir=await prepareWorker(win,"models");
    try {
      const {models}=await worker(dir,"models","list","gpt-6-luna");
      if (models.length) {
        if (!models.includes(selectedModel())) Zotero.Prefs.set(modelPref,models[0]);
        return {choices:models,origin:"本机 Codex"};
      }
    } finally { await win.IOUtils.remove(dir,{recursive:true}); }
  } catch(e) { Zotero.debug(String(e)); }
  if (!choices.length) return {choices:[selectedModel()],origin:"未连接 Codex，保留当前模型"};
  if (!choices.includes(selectedModel())) Zotero.Prefs.set(modelPref,choices[0]);
  return {choices,origin:"Codex 本地缓存"};
}
async function addModels(win,tools) {
  const doc=win.document;
  const {choices}=await listModels();
  if (!doc.getElementById(menuID) || doc.getElementById(menuID+"-models")) return;
  let menu=doc.createXULElement("menu"), popup=doc.createXULElement("menupopup");
  menu.id=menuID+"-models";
  menu.appendChild(popup);
  function refresh(){
    menu.setAttribute("label","Codex HJFY · 翻译模型（"+selectedModel()+"）");
    for(let option of popup.children) option.setAttribute("checked",String(option.getAttribute("label")===selectedModel()));
  }
  for(let slug of new Set(choices)) {
    let option=doc.createXULElement("menuitem");
    option.setAttribute("type","radio");
    option.setAttribute("name",menuID+"-choice");
    option.setAttribute("label",slug);
    option.addEventListener("command",()=>{ Zotero.Prefs.set(modelPref,slug); refresh(); });
    popup.appendChild(option);
  }
  modelObservers.set(win,Zotero.Prefs.registerObserver(modelPref,refresh));
  popup.addEventListener("popupshowing",refresh);
  refresh();
  tools.appendChild(menu);
}
async function worker(dir, action, id, model, win, status) {
  let dest = dir+"\\"+action+".json";
  let exe = Zotero.File.pathToFile(Services.env.get("SystemRoot")+"\\py.exe");
  if (!exe.exists()) exe = Zotero.File.pathToFile(Services.env.get("LOCALAPPDATA")+"\\Programs\\Python\\Launcher\\py.exe");
  if (!exe.exists()) throw Error("请安装 Python 3.12 和 Python Launcher。");
  let p = Components.classes["@mozilla.org/process/util;1"].createInstance(Components.interfaces.nsIProcess);
  p.init(exe);
  p.startHidden = true;
  let args = ["-3.12","-X","utf8",dir+"\\worker.py",action,id,dest,model];
  let timer;
  if (action==="zh" && status) {
    timer=win.setInterval(async()=>{
      try {
        let data=await win.IOUtils.readJSON(dir+"\\usage.json");
        if (timer && data.estimate) {
          win.clearInterval(timer); timer=null;
          status(data.estimate);
        }
      } catch { /* The worker has not finished extracting the source yet. */ }
    },1200);
  }
  try {
    await new Promise((resolve,reject)=>p.runwAsync(args,args.length,{observe(_,topic){
      if (topic==="process-finished" && p.exitValue===0) resolve();
      else reject(Error("Python 启动失败，请检查 py -3.12 及依赖。"));
    }}));
  } finally {
    if (timer) win.clearInterval(timer);
    timer=null;
  }
  let data=JSON.parse(await Zotero.File.getContentsAsync(dest));
  if (data.error) throw Error(data.error+"\n日志："+dir+"\\worker.log");
  return data;
}
async function files(item,id) {
  let have={};
  for (let a of await Zotero.Items.getAsync(item.getAttachments())) {
    if (a.attachmentContentType!=="application/pdf" || !await a.fileExists()) continue;
    let name=a.attachmentFilename||"", title=a.getField("title");
    let sourceID=parse(a.getField("url")||"");
    if (sourceID && sourceID.split("v")[0]!==id.split("v")[0]) continue;
    if (/中文|译文|翻译|codex[- ]zh|[-_]zh(?:\.pdf|\b)|PDF-CN/i.test(title+" "+name)) {
      let version=(title+" "+name).match(/\d{4}\.\d{4,5}(v\d+)/i)?.[1];
      if (!version || !id.includes("v") || id.endsWith(version)) have.zh=true;
    } else if (!/supplement|appendix|补充材料/i.test(title+" "+name)) {
      let known=sourceID || (title+" "+name).match(/\d{4}\.\d{4,5}v\d+/i)?.[0];
      if (!known?.includes("v") || !id.includes("v") || known===id) have.pdf=true;
    }
  }
  return have;
}
const inboxTimers=new Map();
let polling=false;
async function pollDesktop(win) {
  if (polling || win!==Zotero.getMainWindow()) return;
  polling=true;
  const io=win.IOUtils, home=Services.env.get("LOCALAPPDATA")+"\\LunaPaper";
  const inbox=home+"\\zotero-inbox";
  try {
    if (!await io.exists(inbox)) return;
    for (let path of await io.getChildren(inbox)) {
      if (!/\\[a-f0-9]{32}\.request$/.test(path)) continue;
      const working=path.replace(/\.request$/,".working"), reply=path.replace(/\.request$/,".reply");
      try { await io.move(path,working,{noOverwrite:true}); } catch { continue; }
      let pending=Promise.resolve();
      function report(data) {
        pending=pending.then(()=>io.writeJSON(reply,data,{tmpPath:reply+".tmp"}));
        return pending;
      }
      try {
        const {id,name,created}=await io.readJSON(working);
        if (!Number.isFinite(created) || Math.abs(Date.now()-created)>15000) continue;
        if (typeof id!=="string" || parse(id)!==id || typeof name!=="string" ||
            !name.startsWith(id+"-") || !/^(?:-[a-zA-Z0-9_.-]+)?-zh\.pdf$/.test(name.slice(id.length)))
          throw Error("无效的 arXiv 译稿");
        let pdf=libraryDir()+"\\arXiv\\"+id.split("v")[0]+"\\"+name;
        if (!await io.exists(pdf)) pdf=home+"\\data\\outputs\\"+name;
        if ((await io.read(pdf,{maxBytes:5})).join(",")!=="37,80,68,70,45") throw Error("译文 PDF 无效");
        let itemID=await processPaper(win,id,status=>report({status}),pdf);
        await report({key:Zotero.Items.get(itemID).key});
      } catch(e) {
        Zotero.logError(e);
        await report({error:e.message||String(e)});
      } finally {
        await io.remove(working,{ignoreAbsent:true});
      }
    }
  } finally { polling=false; }
}
function watchDesktop(win) {
  if (inboxTimers.has(win)) return;
  inboxTimers.set(win,win.setInterval(()=>pollDesktop(win).catch(e=>Zotero.logError(e)),1500));
}

async function processPaper(win,id,status,desktopPDF=null) {
  const model=selectedModel();
  const base=id.split("v")[0], pane=win.ZoteroPane;
  if (active.has(base)) throw Error("该论文正在处理。");
  active.add(base);
  try {
    let collection=desktopPDF ? null : pane.getSelectedCollection();
    let dir=await prepareWorker(win,id);
    status("正在匹配文献");
    let item=await find(base);
    if (!item) {
      status("正在读取 arXiv 元数据");
      let meta=await worker(dir,"meta",id,model);
      item=await find(base);
      if (!item) {
        item=new Zotero.Item("preprint");
        for (let [key,value] of Object.entries({title:meta.title,date:meta.date,url:"https://arxiv.org/abs/"+id,
          archiveID:"arXiv:"+base,repository:"arXiv",DOI:"10.48550/arXiv."+base,libraryCatalog:"arXiv.org",extra:"arXiv:"+id})) item.setField(key,value);
        item.setCreators(meta.authors.map(name=>Zotero.Utilities.cleanAuthor(name,"author",name.includes(","))));
        if (collection?.libraryID===Zotero.Libraries.userLibraryID) item.addToCollection(collection.id);
        await item.saveTx();
      }
    }
    if (!desktopPDF) await pane.selectItem(item.id);
    let usage={summary:"已有中文附件 · 0 token",details:"已核对 Zotero 中文附件，未调用翻译模型。"};
    for (let kind of ["pdf","zh"]) {
      if ((await files(item,id))[kind]) continue;
      let ready=desktopPDF && kind==="zh";
      status(ready?"正在添加中文译文":kind==="pdf"?"正在下载原文":"正在用 "+model+" 翻译和编译，完成后自动归档");
      let result=ready?{path:desktopPDF}:await worker(dir,kind,id,model,win,status);
      if (kind==="zh") usage=result.usage;
      if (item.deleted || !Zotero.Items.get(item.id)) throw Error("原条目已删除");
      if ((await files(item,id))[kind]) continue;
      await Zotero.Attachments.importFromFile({file:result.path,parentItemID:item.id,
        title:(kind==="pdf"?"arXiv 原文 · ":"Codex HJFY 中文译文 · ")+id,contentType:"application/pdf"});
    }
    const checked=await files(item,id);
    if (!checked.pdf || !checked.zh) throw Error("未能核验原文和译文，请重试");
    await win.IOUtils.remove(dir,{recursive:true});
    if (!desktopPDF) {
      usage=usage||{summary:"用量未返回",details:"本次翻译未返回完整的用量记录。"};
      try {
        const path=usagePath();
        await win.IOUtils.writeJSON(path,{id,at:Date.now(),...usage},{tmpPath:path+"."+id+".tmp"});
      } catch(e) { Zotero.logError(e); }
    }
    status("原文和译文已就绪"+(!desktopPDF?" · "+usage.summary:""));
    return item.id;
  } finally { active.delete(base); }
}
function libraryDir() {
  return Services.env.get("USERPROFILE")+"\\Documents\\Codex HJFY";
}
function usagePath() {
  return Services.env.get("LOCALAPPDATA")+"\\LunaPaper\\last-zotero-usage.json";
}
async function openLibrary(folderOnly=false) {
  const win=Zotero.getMainWindow();
  const dir=libraryDir(), file=dir+"\\译文索引.html";
  await win.IOUtils.makeDirectory(dir,{createAncestors:true});
  Zotero.File.pathToFile(!folderOnly && await win.IOUtils.exists(file)?file:dir).launch();
}

function paperDialog(win,title,subtitle) {
  const doc=win.document, ns="http://www.w3.org/1999/xhtml";
  const make=(tag,container,text="",cls="")=>{
    const node=doc.createElementNS(ns,tag);
    if (cls) node.className=cls;
    if (text) node.textContent=text;
    container?.appendChild(node);
    return node;
  };
  const dlg=make("dialog",null);
  dlg.id=menuID+"-dialog";
  dlg.setAttribute("aria-labelledby",dlg.id+"-title");
  make("style",dlg,`
    #codex-hjfy-import-dialog {
      --paper:#fff; --ink:#18243a; --soft:#5a6981; --edge:#d4ddec; --tint:#edf3ff; --accent:#2956d9;
      box-sizing:border-box; width:min(510px,calc(100vw - 40px)); max-height:calc(100vh - 32px); overflow:auto;
      padding:24px; margin:auto; border:1px solid var(--edge); border-radius:15px;
      box-shadow:0 14px 55px #0b1d4030; color:var(--ink);background:var(--paper);
      font:14px/1.55 "Microsoft YaHei UI",sans-serif; text-align:left; color-scheme:light;
    }
    #codex-hjfy-import-dialog::backdrop { background:rgba(13,27,50,.26) }
    #codex-hjfy-import-dialog * {box-sizing:border-box;margin:0;font:inherit;color:inherit}
    #codex-hjfy-import-dialog .chj-head {display:flex;align-items:center;gap:13px;margin-bottom:22px}
    #codex-hjfy-import-dialog .chj-head img {width:42px;height:42px}
    #codex-hjfy-import-dialog h2 {font-size:18px;font-weight:650}
    #codex-hjfy-import-dialog small {display:block;font-size:12px;color:var(--soft);line-height:1.65}
    #codex-hjfy-import-dialog label {display:block;margin:14px 0 6px;font-weight:600}
    #codex-hjfy-import-dialog :is(input,select,button) {height:38px;border-radius:7px;border:1px solid var(--edge);background:var(--paper);padding:0 11px}
    #codex-hjfy-import-dialog :is(input,select) {display:block;width:100%;outline-offset:1px}
    #codex-hjfy-import-dialog .chj-choice {position:relative}
    #codex-hjfy-import-dialog .chj-choice select {appearance:none;cursor:pointer;padding-right:34px}
    #codex-hjfy-import-dialog .chj-choice::after {content:"";position:absolute;right:16px;top:13px;width:7px;height:7px;border:solid var(--soft);border-width:0 1.5px 1.5px 0;transform:rotate(45deg);pointer-events:none}
    #codex-hjfy-import-dialog :is(input,select):focus-visible {outline:2px solid var(--accent)}
    #codex-hjfy-import-dialog .chj-hint {margin-top:15px}
    #codex-hjfy-import-dialog .chj-error {color:#d04049;margin-top:5px}
    #codex-hjfy-import-dialog .chj-actions {display:flex;gap:9px;justify-content:end;margin-top:22px}
    #codex-hjfy-import-dialog button {padding:0 18px;cursor:pointer;font-weight:600}
    #codex-hjfy-import-dialog button:hover {background:var(--tint)}
    #codex-hjfy-import-dialog button.chj-ok {background:#2956d9;color:white;border-color:#2956d9}
    #codex-hjfy-import-dialog button.chj-ok:hover {background:#1b43b4}
    #codex-hjfy-import-dialog .chj-total {font-size:16px;color:var(--accent);font-weight:600;background:var(--tint);padding:12px 15px;margin:6px 0 13px;border-radius:8px}
    #codex-hjfy-import-dialog .chj-line {padding:5px 0;font-variant-numeric:tabular-nums;white-space:pre-wrap}
    @media (prefers-color-scheme:dark) {
      #codex-hjfy-import-dialog {--paper:#232935;--ink:#f0f4fd;--soft:#b7c2da;--edge:#454f64;--tint:#2f3c57;--accent:#a6c0ff;color-scheme:dark}
    }`);
  const head=make("div",dlg,"","chj-head");
  make("img",head).src=root+"mark.png";
  const titles=make("div",head);
  make("h2",titles,title).id=dlg.id+"-title";
  make("small",titles,subtitle);
  const body=make("div",dlg);
  const actions=make("div",dlg,"","chj-actions");
  function button(text,run,primary=false) {
    const node=make("button",actions,text,primary?"chj-ok":"");
    node.type="button";
    node.addEventListener("click",run);
    return node;
  }
  function show() {
    doc.getElementById(dlg.id)?.close();
    doc.documentElement.appendChild(dlg);
    dlg.addEventListener("close",()=>dlg.remove(),{once:true});
    try { dlg.showModal(); } catch(e) { dlg.remove(); throw e; }
  }
  return {dlg,make,button,body,show};
}

async function requestPaper(win) {
  const {dlg,make,button,body,show}=paperDialog(win,"导入并翻译论文","Codex HJFY　/　我的文库");
  make("label",body,"arXiv 编号或链接").htmlFor="chj-arxiv";
  const input=make("input",body);
  input.id="chj-arxiv";
  input.placeholder="例如 2603.16098v2 或 arxiv.org/abs/…";
  input.spellcheck=false;
  input.autocomplete="off";
  const error=make("small",body,"","chj-error");
  error.setAttribute("role","alert");
  input.addEventListener("input",()=>{error.textContent=""; input.removeAttribute("aria-invalid")});
  make("label",body,"翻译模型 · Low").htmlFor="chj-translate-model";
  const model=make("select",make("div",body,"","chj-choice"));
  model.id="chj-translate-model";
  const selected=selectedModel();
  make("option",model,selected).value=selected;
  listModels().then(({choices})=>{
    if (!dlg.isConnected) return;
    model.replaceChildren();
    for (const slug of choices) make("option",model,slug).value=slug;
    model.value=choices.includes(selected)?selected:choices[0];
  }).catch(e=>Zotero.debug(String(e)));
  make("small",body,"已有条目和 PDF 会优先复用。新翻译会将论文内容发送给 Codex，并把原文与译文归档到同一条目。","chj-hint");
  let result=null;
  const submit=()=>{
    const id=parse(input.value);
    if (!id) {
      error.textContent="请输入有效的 arXiv 编号或论文链接";
      input.setAttribute("aria-invalid","true");
      input.focus();
      return;
    }
    if (model.value) Zotero.Prefs.set(modelPref,model.value);
    result=id;
    dlg.close();
  };
  input.addEventListener("keydown",e=>{
    if (e.key==="Enter" && !e.isComposing) {e.preventDefault();submit()}
  });
  button("取消",()=>dlg.close());
  button("导入并翻译",submit,true);
  show();
  input.focus();
  return new Promise(resolve=>dlg.addEventListener("close",()=>resolve(result),{once:true}));
}

function showUsage(win,data) {
  const {dlg,make,button,body,show}=paperDialog(win,"翻译用量",data.id+"　/　"+new Date(data.at).toLocaleString("zh-CN",{hour12:false}));
  make("div",body,data.summary,"chj-total");
  for (const line of data.details.split("\n")) {
    if (!line || line===data.summary) continue;
    const hint=line.startsWith("全新翻译") || line.startsWith("总量为");
    make(hint?"small":"div",body,line,hint?"chj-hint":"chj-line");
  }
  button("关闭",()=>dlg.close(),true);
  show();
}


function add(win) {
  watchDesktop(win);
  let doc=win.document, tools=doc.getElementById("menu_ToolsPopup");
  if (!tools || doc.getElementById(menuID)) return;
  let menu=doc.createXULElement("menuitem");
  menu.id=menuID;
  menu.setAttribute("label","Codex HJFY · 导入并翻译 arXiv 论文…");
  menu.addEventListener("command",async()=>{
    let id;
    try {
      id=await requestPaper(win);
    } catch(e) {
      Zotero.logError(e);
      const value={value:""};
      if (!Services.prompt.prompt(win,"Codex HJFY","输入 arXiv 编号或链接 · "+selectedModel(),value,null,{})) return;
      id=parse(value.value);
      if (!id) return win.alert("请输入有效的 arXiv 编号或论文链接。");
    }
    if (!id) return;
    let notify=text=>{
      let box=new Zotero.ProgressWindow({window:win});
      box.changeHeadline("Codex HJFY · "+id);
      box.addDescription(text);
      box.show(); box.startCloseTimer(4000);
    };
    try { await processPaper(win,id,notify); }
    catch(e){ Zotero.logError(e); win.alert("Codex HJFY · "+id+"\n"+e.message); }
  });
  tools.appendChild(menu);
  let usageItem=doc.createXULElement("menuitem");
  usageItem.id=menuID+"-usage";
  usageItem.setAttribute("label","Codex HJFY · 上次翻译用量");
  usageItem.addEventListener("command",async()=>{
    try {
      let data=await win.IOUtils.readJSON(usagePath());
      try { showUsage(win,data); }
      catch { Services.prompt.alert(win,"Codex HJFY · 翻译用量",data.id+"\n"+data.details); }
    } catch { win.alert("还没有本插件的翻译用量记录。"); }
  });
  tools.appendChild(usageItem);
  let library=doc.createXULElement("menuitem");
  library.id=menuID+"-library";
  library.setAttribute("label","Codex HJFY · 打开译文库");
  library.addEventListener("command",()=>openLibrary().catch(e=>win.alert(e.message)));
  tools.appendChild(library);
  addModels(win,tools).catch(e=>Zotero.logError(e));
}
async function startup(data) {
  root=data.rootURI;
  await Zotero.initializationPromise;
  Zotero.CodexHjfyImport={list:listModels,openLibrary};
  await Zotero.PreferencePanes.register({
    id:"codex-hjfy-import-prefs",pluginID:data.id,label:"Codex HJFY",
    image:root+"mark.png",src:root+"preferences.xhtml",scripts:[root+"preferences.js"]
  });
  for (let win of Zotero.getMainWindows()) add(win);
}
function onMainWindowLoad({window}) { add(window); }
function onMainWindowUnload({window}) {
  if (modelObservers.has(window)) Zotero.Prefs.unregisterObserver(modelObservers.get(window));
  modelObservers.delete(window);
  window.clearInterval(inboxTimers.get(window)); inboxTimers.delete(window);
  window.document.getElementById(menuID+"-dialog")?.close();
  window.document.getElementById(menuID+"-library")?.remove();
  window.document.getElementById(menuID+"-usage")?.remove();
  window.document.getElementById(menuID)?.remove(); window.document.getElementById(menuID+"-models")?.remove(); }
function shutdown() { delete Zotero.CodexHjfyImport; for (let window of Zotero.getMainWindows()) onMainWindowUnload({window}); }

