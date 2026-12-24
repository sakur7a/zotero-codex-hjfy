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
async function worker(dir, action, id) {
  let dest = dir+"\\"+action+".json";
  let exe = Zotero.File.pathToFile(Services.env.get("SystemRoot")+"\\py.exe");
  if (!exe.exists()) exe = Zotero.File.pathToFile(Services.env.get("LOCALAPPDATA")+"\\Programs\\Python\\Launcher\\py.exe");
  if (!exe.exists()) throw Error("请安装 Python 3.12 和 Python Launcher。");
  let p = Components.classes["@mozilla.org/process/util;1"].createInstance(Components.interfaces.nsIProcess);
  p.init(exe);
  p.startHidden = true;
  let args = ["-3.12","-X","utf8",dir+"\\worker.py",action,id,dest];
  await new Promise((resolve,reject)=>p.runwAsync(args,args.length,{observe(_,topic){
    if (topic==="process-finished" && p.exitValue===0) resolve();
    else reject(Error("Python 启动失败，请检查 py -3.12 及依赖。"));
  }}));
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
async function processPaper(win,id,status) {
  const base=id.split("v")[0], pane=win.ZoteroPane;
  if (active.has(base)) throw Error("该论文正在处理。");
  active.add(base);
  try {
    let collection=pane.getSelectedCollection();
    let dir=Services.env.get("LOCALAPPDATA")+"\\LunaPaper\\imports\\"+id+"-"+Date.now();
    await win.IOUtils.makeDirectory(dir,{createAncestors:true});
    let read=async name=>{ let response=await win.fetch(root+name); return response.text(); };
    await win.IOUtils.writeUTF8(dir+"\\worker.py",await read("worker.py"));
    await win.IOUtils.write(dir+"\\engine.pyz",win.Uint8Array.from(win.atob(await read("engine.b64")),c=>c.charCodeAt(0)));
    status("正在匹配文献");
    let item=await find(base);
    if (!item) {
      status("正在读取 arXiv 元数据");
      let meta=await worker(dir,"meta",id);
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
    await pane.selectItem(item.id);
    for (let kind of ["pdf","zh"]) {
      if ((await files(item,id))[kind]) continue;
      status(kind==="pdf"?"正在下载原文":"正在翻译和编译，完成后自动归档");
      let result=await worker(dir,kind,id);
      if (item.deleted || !Zotero.Items.get(item.id)) throw Error("原条目已删除");
      if ((await files(item,id))[kind]) continue;
      await Zotero.Attachments.importFromFile({file:result.path,parentItemID:item.id,
        title:(kind==="pdf"?"arXiv 原文 · ":"Codex HJFY 中文译文 · ")+id,contentType:"application/pdf"});
    }
    await win.IOUtils.remove(dir,{recursive:true});
    status("原文和译文已就绪");
    return item.id;
  } finally { active.delete(base); }
}
function add(win) {
  let doc=win.document, tools=doc.getElementById("menu_ToolsPopup");
  if (!tools || doc.getElementById(menuID)) return;
  let menu=doc.createXULElement("menuitem");
  menu.id=menuID;
  menu.setAttribute("label","Codex HJFY · 导入并翻译 arXiv 论文…");
  menu.addEventListener("command",async()=>{
    let value={value:""};
    if (!Services.prompt.prompt(win,"Codex HJFY","输入 arXiv 编号或链接，将保存到我的文库",value,null,{})) return;
    let id=parse(value.value);
    if (!id) return win.alert("请输入有效的 arXiv 编号或论文链接。");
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
}
async function startup(data) {
  root=data.rootURI;
  await Zotero.initializationPromise;
  for (let win of Zotero.getMainWindows()) add(win);
}
function onMainWindowLoad({window}) { add(window); }
function onMainWindowUnload({window}) { window.document.getElementById(menuID)?.remove(); }
function shutdown() { for (let window of Zotero.getMainWindows()) onMainWindowUnload({window}); }

