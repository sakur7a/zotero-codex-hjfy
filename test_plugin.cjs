const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
function load(items=[]) {
  const ctx = { Zotero: {
    Libraries: {userLibraryID: 1},
    Search: class {
      addCondition(_, op, base) { this.base=base; }
      search() { return items.filter(i=>JSON.stringify(i.fields).includes(this.base)); }
    },
    Items: {getAsync: async x=>x},
    getActiveZoteroPane: ()=>({getSelectedItems:()=>[]})
  }};
  vm.runInNewContext(fs.readFileSync("addon/bootstrap.js","utf8"),ctx);
  return ctx;
}
test("arXiv links, versions, DOI and invalid input",()=>{
  let {parse}=load();
  for (const raw of ["2512.15603v1","https://arxiv.org/abs/2512.15603v1",
    "https://arxiv.org/pdf/2512.15603v1.pdf?download=1","arXiv:2512.15603v1"])
    assert.equal(parse(raw),"2512.15603v1");
  assert.equal(parse("10.48550/arXiv.2512.15603"),"2512.15603");
  assert.equal(parse("https://example.com/pdf/2512.15603"),undefined);
});
test("Connector metadata matches exact base ID and rejects ambiguity",async()=>{
  const item=(id,fields)=>({id,fields,isNote:()=>false,isRegularItem:()=>true,getField:k=>fields[k]||""});
  for(const fields of [{extra:"arXiv:2407.01725 [cs.CL]"},{DOI:"10.48550/arXiv.2407.01725"},
    {archiveID:"arXiv:2407.01725"},{url:"http://arxiv.org/abs/2407.01725v2"}]){
    const a=item(1,fields);
    assert.equal(await load([a]).find("2407.01725"),a);
    assert.equal(await load([a]).find("2407.0172"),undefined);
    await assert.rejects(load([a,item(2,fields)]).find("2407.01725"),/多条/);
  }
});
test("renamed originals and existing translations",async()=>{
  const pdf=(name,title)=>({attachmentFilename:name,attachmentContentType:"application/pdf",
    getField:k=>k==="title"?title:"",fileExists:async()=>true});
  const item={getAttachments:()=>[pdf("Author - 2026 - Title.pdf","PDF"),pdf("Luna-key-arXiv-zh.pdf","中文译文")]};
  const have=await load().files(item,"2512.15603");
  assert.ok(have.pdf && have.zh);
});

test("recent local model list skips worker and filters unavailable choices",async()=>{
  const ctx=load();
  ctx.Services={env:{get:()=>"C:\\test"}};
  ctx.Zotero.Prefs={get:()=>"visible"};
  ctx.Zotero.debug=()=>{};
  const io={
    readJSON:async()=>({models:[
      {slug:"visible",visibility:"list",supported_reasoning_levels:[{effort:"low"}]},
      {slug:"expensive",visibility:"list",supported_reasoning_levels:[{effort:"high"}]},
      {slug:"unexpected",visibility:"hide"}]}),
    stat:async()=>({lastModified:Date.now()})
  };
  let starts=0;
  ctx.prepareWorker=async()=>{starts++;return "dir"};
  ctx.worker=async()=>({models:["visible","other"]});
  const win={IOUtils:{...io,remove:async()=>{}}};
  const current=await ctx.discoverModels(win);
  assert.deepEqual([...current.choices],["visible"]);
  assert.equal(starts,0);
  win.IOUtils.stat=async()=>({lastModified:Date.now()-7200000});
  assert.deepEqual([...(await ctx.discoverModels(win)).choices],["visible","other"]);
  assert.equal(starts,1);
});

test("translation progress interval stops on success and on failure",async()=>{
  const ctx=load();
  ctx.Services={env:{get:()=>"C:\\test"}};
  const process={init(){},exitValue:0};
  ctx.Components={classes:{"@mozilla.org/process/util;1":{createInstance:()=>process}},interfaces:{}};
  ctx.Zotero.File={pathToFile:()=>({exists:()=>true}),getContentsAsync:async()=>JSON.stringify({path:"ok"})};
  let interval, messages=[], clears=0;
  const win={
    setInterval(fn){interval=fn;return 12},
    clearInterval(id){assert.equal(id,12);clears++},
    IOUtils:{readJSON:async()=>({estimate:"estimate"})}
  };
  process.runwAsync=async(_,n,handler)=>{await interval();handler.observe(null,"process-finished")};
  await ctx.worker("d","zh","id","model",win,m=>messages.push(m));
  assert.deepEqual(messages,["estimate"]);
  assert.equal(clears,1);
  process.runwAsync=(_,n,handler)=>handler.observe(null,"process-failed");
  await assert.rejects(ctx.worker("d","zh","id","model",win,()=>{}));
  assert.equal(clears,2);
});

test("existing connector entry and both files do not invoke the translator",async()=>{
  const ctx=load();
  ctx.Services={env:{get:()=>"C:\\test"}};
  ctx.Zotero.Prefs={get:()=>"test-model"};
  ctx.Zotero.logError=e=>{throw e};
  ctx.find=async()=>({id:42});
  ctx.files=async()=>({pdf:true,zh:true});
  ctx.prepareWorker=async()=>"temp";
  ctx.worker=async()=>{throw Error("should not run")};
  let saved, messages=[];
  const win={
    ZoteroPane:{getSelectedCollection:()=>null,selectItem:async()=>{}},
    IOUtils:{remove:async()=>{},writeJSON:async(_,data)=>{saved=data}}
  };
  assert.equal(await ctx.processPaper(win,"2501.12345",m=>messages.push(m)),42);
  assert.match(saved.summary,/0 token/);
  assert.match(messages.at(-1),/0 token/);
});
test("paper dialog validates locally and applies the model only on submission",async()=>{
  const ctx=load();
  let model="old",done,input,submit;
  ctx.Zotero.Prefs={get:()=>model,set:(_,v)=>{model=v}};
  ctx.listModels=async()=>({choices:["old","new"]});
  let selector,validation;
  ctx.paperDialog=()=>({
    dlg:{addEventListener:(_,cb)=>{done=cb},close:()=>done(),isConnected:true},
    make(tag,parent,text,cls){
      const el={addEventListener(){},setAttribute(){},focus(){},replaceChildren(){}};
      if(tag==="input")input=el;
      if(tag==="select")selector=el;
      if(cls==="chj-error")validation=el;
      return el;
    },
    button(_,cb,primary){if(primary)submit=cb},
    show(){}
  });
  const result=ctx.requestPaper({});
  await Promise.resolve();
  selector.value="new";
  input.value="bad";
  submit();
  assert.match(validation.textContent,/arXiv/);
  assert.equal(model,"old");
  input.value="https://arxiv.org/pdf/2501.00001v2.pdf";
  submit();
  assert.equal(await result,"2501.00001v2");
  assert.equal(model,"new");
});
