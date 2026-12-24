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
