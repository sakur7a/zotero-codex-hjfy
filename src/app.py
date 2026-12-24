"""Codex HJFY · Windows, Python 3.12"""
import os,sys,re,json,threading,subprocess as sp,ctypes
from pathlib import Path
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
from zotero_local import Zotero
ROOT=Path(os.getenv('HJFY_DATA',Path(__file__).resolve().parent))
HOME=Path(os.environ['LOCALAPPDATA'])/'LunaPaper'
HOME.mkdir(exist_ok=True,parents=True)
PREF=HOME/'settings.json'
try:cfg=json.loads(PREF.read_text('utf8'))
except (ValueError,OSError):cfg={}

from translation_library import LIBRARY, resolve_old, refresh_index, rebuild
from paperqueue import Paper,Scheduler,parse
from jobfiles import mutex,write
from queue import SimpleQueue
import win32event,win32api,winerror
EVENTS=SimpleQueue()
HISTORY=HOME/'queue.json'
def post(fn,*args):EVENTS.put((fn,args))
def tick():
    try:
        while not EVENTS.empty():
            fn,args=EVENTS.get()
            fn(*args)
    finally:
        if win.winfo_exists():win.after(100,tick)
def async_do(fn,ok,err):
    def run():
        try:post(ok,fn())
        except Exception as exc:post(err,str(exc))
    threading.Thread(target=run,daemon=True).start()
def selected():
    ids=table.selection()
    return next((t for t in jobs.items if t.uid in ids),None)
def available_models():
    home=Path(os.environ.get("CODEX_HOME",Path.home()/".codex"))
    try:
        models=json.loads((home/"models_cache.json").read_text("utf8"))["models"]
        return list(dict.fromkeys(m["slug"] for m in models
            if m.get("visibility")=="list" and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*",m["slug"])
            and (not m.get("supported_reasoning_levels") or any(
                level.get("effort")=="low" for level in m["supported_reasoning_levels"])))) or ["gpt-6-luna"]
    except (OSError,ValueError,TypeError,KeyError):
        return ["gpt-6-luna"]

def store():
    cfg.update(model=jobs.model,auto=auto.get(),limit=limit.get())
    if not PREF.exists() or PREF.read_text('utf8')!=json.dumps(cfg,ensure_ascii=False):write(PREF,json.dumps(cfg,ensure_ascii=False))
    write(HISTORY,json.dumps([t.record() for t in jobs.items],ensure_ascii=False))
def restore():
    refresh_index()
    if cfg.get('path'):cfg['path']=resolve_old(cfg['path'])
    if HISTORY.exists():
        try:
            for rec in json.loads(HISTORY.read_text('utf8')):
                t=Paper(**rec)
                t.path=resolve_old(t.path)
                if t.state in ('等待中','运行中'):t.state='已暂停';t.detail='点击继续恢复'
                if t.state=='已完成' and not Path(t.path).is_file():t.state='失败';t.detail='译稿已移动或删除'
                if t.detail.startswith('正在') and t.state=='已完成':t.detail='译稿已保存'
                jobs.items.append(t)
        except (ValueError,TypeError,OSError):status.set('历史列表读取失败。')
    elif cfg.get('path') and Path(cfg['path']).is_file():
        jobs.items.append(Paper(cfg['source'],cfg['route'],'已完成','上次译稿',cfg['path']))
def controls(*_):
    t=selected()
    for b in actions:b.pack_forget()
    if not t:
        note.set('选中论文可查看日志或管理任务。');return
    note.set((t.detail or t.source).splitlines()[0][:68])
    if t.log:logs.pack(side='left')
    if t.proc or t.state=='等待中':
        stop.config(text='取消' if t.proc else '移出队列',state='disabled' if t.cancel else 'normal')
        stop.pack(side='right');return
    if t.archiving:return
    remove.pack(side='left',padx=6)
    if t.state=='已完成':
        openbtn.pack(side='right')
        add.pack(side='right',padx=6)
    else:
        retry.config(text='重试' if t.state=='失败' else '继续翻译')
        retry.pack(side='right')
def refresh():
    uids={t.uid for t in jobs.items}
    for uid in table.get_children():
        if uid not in uids:table.delete(uid)
    for i,t in enumerate(jobs.items):
        detail=t.detail.splitlines()[0] if t.detail else '等待空闲进程'
        if not table.exists(t.uid):table.insert('','end',iid=t.uid)
        table.item(t.uid,values=(t.name,t.route,t.state,detail[:48]),tags=(t.state,))
        if table.index(t.uid)!=i:table.move(t.uid,'',i)
    counts.set(f'运行 {len(jobs.active)}    等待 {sum(t.state=="等待中" for t in jobs.items)}    完成 {sum(t.state=="已完成" for t in jobs.items)}')
    store();controls()
def enqueue(*args):
    pairs,bad=parse(entry.get('1.0','end-1c'))
    if not pairs:
        status.set('请粘贴 arXiv 编号、链接或选择 PDF。');return 'break'
    n=0
    recheck=[]
    for src,route in pairs:
        last,created=jobs.add(src,route);n+=int(created)
        if not created and auto.get() and route=='arXiv' and last.state=='已完成' and not last.archiving and last not in recheck:
            recheck.append(last)
    entry.delete('1.0','end');entry.insert('1.0','\n'.join(bad))
    jobs.pump()
    table.selection_set(last.uid);table.see(last.uid)
    status.set(f'已加入 {n} 篇'+(f'，跳过 {len(pairs)-n} 个重复项' if n<len(pairs) else '')+(f'，{len(bad)} 项未识别，已留在输入框' if bad else ''))
    if recheck:
        status.set(f'复用 {len(recheck)} 篇本地译稿，正在核对 Zotero 附件。')
        for task in recheck:archive(task,True)
    return 'break'
def clip():
    try:s=win.clipboard_get()
    except tk.TclError:status.set('剪贴板为空');return
    entry.delete('1.0','end');entry.insert('1.0',s.strip());entry.focus_set()
def pick():
    files=filedialog.askopenfilenames(filetypes=[('PDF','*.pdf')])
    if files:
        if entry.get('1.0','end-1c').strip():entry.insert('end','\n')
        entry.insert('end','\n'.join(files))
def folder():
    LIBRARY.mkdir(exist_ok=True,parents=True);os.startfile(LIBRARY)
def browse():
    async_do(rebuild,os.startfile,lambda msg:messagebox.showerror('译文库',msg,parent=win))
def view(attr):
    t=selected()
    if not t or not getattr(t,attr):return
    try:
        if attr=='log':sp.Popen(['notepad.exe',t.log])
        else:os.startfile(t.path)
    except OSError as e:status.set(str(e))
def completed(t):
    cfg.update(path=t.path,source=t.source,route=t.route)
    if auto.get():archive(t,True)
def archive(t,automatic=False):
    if not t or t.state!='已完成' or t.archiving:return
    if not automatic and any(getattr(r,'manual',False) for r in jobs.items):return
    t.warning=' · 请查排版日志' if '排版日志' in t.detail else ''
    t.manual=not automatic
    t.archiving=True;t.detail='正在匹配 Zotero…';refresh()
    if t.route=='arXiv':
        from zotero_bridge import archive_arxiv
        def progress(text):
            t.detail=text
            refresh()
        def imported(key):
            t.manual=t.archiving=False
            progress('原文和译文已就绪 · '+key+t.warning)
        def failed(msg):
            t.manual=t.archiving=False
            progress('归档失败 · '+msg)
            status.set('译稿已保留。'+msg)
            if not automatic:messagebox.showerror('Zotero',msg,parent=win)
        async_do(lambda:archive_arxiv(t.source,t.path,lambda text:post(progress,text)),imported,failed)
        return
    def find():
        z=Zotero()
        return z,z.match(t.source,ROOT)
    def done(pair):
        z,items=pair;t.manual=False
        if automatic and len(items)==1:attach(z,items[0],t);return
        t.archiving=False
        t.detail='请手动选择 Zotero 条目' if automatic else '译稿已保存'
        refresh()
        if not automatic:picker(z,items,t)
    def offline(e):
        t.manual=False;t.archiving=False;t.detail='Zotero 不可用，译稿已保留';refresh()
        if not automatic:messagebox.showerror('Zotero',e,parent=win)
    async_do(find,done,offline)
def attach(z,item,t):
    t.archiving=True;t.detail='正在归档，请留意 Zotero 授权';refresh()
    def put():
        with mutex('zotero-attach'):
            return z.attach(item['key'],t.path,t.route)
    def done(msg):
        t.archiving=False;t.detail=msg+' · '+item['key']+getattr(t,'warning','');refresh()
    def error(msg):
        t.archiving=False;t.detail='归档失败 · '+msg;refresh()
        status.set('归档失败，点击「添加到 Zotero」可重试。')
    async_do(put,done,error)
def close():
    if any(t.archiving for t in jobs.items):
        status.set('正在归档，完成后可关闭。');return
    if jobs.active:
        if not messagebox.askyesno('暂停翻译','暂停全部任务并退出？已完成的章节会保留，下次打开后可继续。',parent=win):return
        jobs.paused=True
        for task in jobs.active:jobs.stop(task)
        def wait():
            if jobs.active:win.after(120,wait)
            else:store();win.destroy()
        win.after(120,wait)
    else:store();win.destroy()
def change_limit(*_):
    jobs.limit=limit.get()
    jobs.pump()
def drop():
    t=selected()
    if t and not t.archiving and not t.proc:
        jobs.items.remove(t);refresh()

def picker(z,items,t):
    dlg=tk.Toplevel(win,bg=BG);dlg.title('选择 Zotero 条目');dlg.transient(win);dlg.grab_set()
    dlg.geometry('+%d+%d'%(win.winfo_rootx()+8,win.winfo_rooty()+12))
    body=tk.Frame(dlg,bg=BG,padx=20,pady=18);body.pack(fill='both',expand=True)
    tk.Label(body,text='将译稿添加为所选文献的子附件',**label).pack(anchor='w')
    top=tk.Frame(body,bg=BG);top.pack(fill='x',pady=10)
    query=tk.Entry(top,font=font,relief='solid',bd=1);query.pack(side='left',fill='x',expand=True,ipady=5)
    tree=ttk.Treeview(body,show='headings',columns=('title','year'),height=8,selectmode='browse')
    tree.heading('title',text='文献标题',anchor='w');tree.heading('year',text='年份')
    tree.column('title',width=int(435*scale));tree.column('year',width=int(85*scale),anchor='center')
    sc=ttk.Scrollbar(body,orient='vertical',command=tree.yview)
    tree.configure(yscrollcommand=sc.set)
    tree.pack(fill='both',expand=True)
    sc.place(in_=tree,relx=1,rely=0,relheight=1,anchor='ne')
    detail=tk.StringVar()
    tk.Label(body,textvariable=detail,wraplength=int(500*scale),justify='left',**label).pack(fill='x',pady=10)
    rows={}
    def select(*_):
        if tree.selection():
            k=tree.selection()[0];r=rows[k]
            detail.set(r['title']+'  ·  '+k)
    def populate(lst):
        if not dlg.winfo_exists():return
        tree.delete(*tree.get_children());rows.clear()
        for r in lst:
            k=r['key'];rows[k]=r
            tree.insert('','end',iid=k,values=(r.get('title') or '(无标题)',r.get('date','')[:4]))
        detail.set('未找到匹配项，请按标题、作者或编号搜索。' if not lst else '请选中目标文献。')
        if len(lst)==1:tree.selection_set(lst[0]['key']);select()
    def search(*_):
        q=query.get().strip()
        if not q:return
        detail.set('搜索中…');tree.delete(*tree.get_children());rows.clear()
        async_do(lambda:z.search(q),populate,lambda e:detail.set(e) if dlg.winfo_exists() else None)
    def submit(*_):
        if tree.selection():
            r=rows[tree.selection()[0]];dlg.destroy();attach(z,r,t)
    query.bind('<Return>',search);tree.bind('<<TreeviewSelect>>',select)
    btn(top,'搜索',search).pack(side='right',padx=(8,0))
    btn(body,'添加中文 PDF',submit,True).pack(anchor='e')
    populate(items);query.focus_set()
def btn(parent,text,cmd,primary=False):
    return tk.Button(parent,text=text,command=cmd,font=font,bg=GREEN if primary else '#E6EBE9',fg='white' if primary else INK,activebackground='#215D53' if primary else '#DAE4E0',activeforeground='white' if primary else INK,relief='flat',bd=0,cursor='hand2',padx=12,pady=6)

if __name__=='__main__':
    instance=win32event.CreateMutex(None,False,'Local\\LunaPaperQueueWindow')
    if win32api.GetLastError()==winerror.ERROR_ALREADY_EXISTS:
        import win32gui
        hwnd=win32gui.FindWindow(None,'Codex HJFY · 翻译队列')
        if hwnd:
            win32gui.ShowWindow(hwnd,9)
            try:win32gui.SetForegroundWindow(hwnd)
            except Exception:pass
        sys.exit()
    ctypes.windll.user32.SetProcessDPIAware()
    win=tk.Tk();win.title('Codex HJFY · 翻译队列');scale=win.winfo_fpixels('1i')/96
    BG='#F7F8F6';INK='#172F30';GREEN='#116B5D'
    font=('Microsoft YaHei UI',10);label=dict(bg=BG,fg=INK,font=font)
    win.configure(bg=BG);win.protocol('WM_DELETE_WINDOW',close)
    auto=tk.BooleanVar(value=cfg.get('auto',False))
    limit=tk.IntVar(value=max(1,min(6,cfg.get('limit',3))))
    counts=tk.StringVar();note=tk.StringVar()
    status=tk.StringVar(value='使用在线 Codex，按回车加入队列。')
    jobs=Scheduler(ROOT,HOME,post,completed,refresh,limit.get())
    box=tk.Frame(win,bg=BG,padx=round(22*scale),pady=round(17*scale));box.pack(fill='both',expand=True)
    top=tk.Frame(box,bg=BG);top.pack(fill='x')
    tk.Label(top,text='Codex HJFY',bg=BG,fg=INK,font=('Segoe UI Semibold',18)).pack(side='left')
    choices=available_models()
    saved=cfg.get("model","gpt-6-luna")
    jobs.model=saved if saved in choices else choices[0]
    tk.Label(top,text=' · Low',bg=BG,fg=GREEN,font=('Segoe UI',10)).pack(side='right')
    selector=ttk.Combobox(top,values=choices,width=19,state="readonly",font=('Segoe UI',10))
    selector.set(jobs.model)
    selector.pack(side='right')
    def select_model(event):
        jobs.model=selector.get()
        store()
        status.set("后续任务将使用 "+jobs.model+" · Low")
    selector.bind("<<ComboboxSelected>>",select_model)
    from codex_runtime import native_models
    def update_choices(values):
        if values:
            selector.configure(values=values)
            if jobs.model not in values:
                selector.set(values[0])
                select_model(None)
    async_do(native_models,update_choices,lambda msg:status.set("使用本地模型缓存"))
    tk.Label(top,text="翻译模型  ",**label).pack(side="right")
    tk.Label(box,text='粘贴 arXiv 编号或论文链接，每行一篇。也可以多选 PDF。',**label).pack(anchor='w',pady=(12,5))
    row=tk.Frame(box,bg='white',highlightbackground='#C9D6CF',highlightthickness=1);row.pack(fill='x')
    entry=tk.Text(row,width=40,height=2,font=('Segoe UI',11),bd=0,fg=INK,wrap='none',undo=True)
    entry.pack(side='left',fill='x',expand=True,padx=9,pady=5)
    entry.bind('<Return>',enqueue);entry.bind('<Shift-Return>',lambda e:None);entry.focus_set()
    btn(row,'粘贴',clip).pack(side='left')
    btn(row,'选 PDF',pick).pack(side='left',padx=4)
    go=btn(row,'加入队列',enqueue,True);go.pack(side='left',padx=(0,6))
    row=tk.Frame(box,bg=BG);row.pack(fill='x',pady=(8,13))
    tk.Checkbutton(row,text='自动归档到 Zotero（arXiv 自动建条目）',variable=auto,command=store,activebackground=BG,**label).pack(side='left')
    parallel=ttk.Combobox(row,textvariable=limit,values=list(range(1,7)),width=3,state='readonly',font=font)
    parallel.pack(side='right');parallel.bind('<<ComboboxSelected>>',change_limit)
    tk.Label(row,text='并行篇数  ',**label).pack(side='right')
    row=tk.Frame(box,bg=BG);row.pack(fill='x',pady=(0,5))
    tk.Label(row,textvariable=counts,bg=BG,fg=GREEN,font=font).pack(side='left')
    tk.Button(row,text='打开文件夹',command=folder,relief='flat',cursor='hand2',bd=0,bg=BG,fg=GREEN,font=font).pack(side='right')
    tk.Button(row,text='译文库',command=browse,relief='flat',cursor='hand2',bd=0,bg=BG,fg=GREEN,font=font).pack(side='right')
    style=ttk.Style();style.theme_use('clam')
    style.configure('Treeview',font=font,rowheight=round(32*scale),background='white',foreground=INK,fieldbackground='white',borderwidth=0)
    style.configure('Treeview.Heading',font=font,background='#E9EFEC',foreground=INK,relief='flat',padding=5)
    style.map('Treeview',background=[('selected','#D8EDE7')],foreground=[('selected','#124F43')])
    frame=tk.Frame(box,bg=BG);frame.pack(fill='both',expand=True)
    table=ttk.Treeview(frame,columns=('id','kind','state','stage'),height=6,show='headings',selectmode='browse')
    for c,h,w in zip(table['columns'],['论文','来源','状态','进度与结果'],[185,75,84,285]):
        table.heading(c,text=h,anchor='w');table.column(c,width=int(w*scale),anchor='w',stretch=c in ('id','stage'))
    scroll=ttk.Scrollbar(frame,orient='vertical',command=table.yview)
    table.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');table.pack(fill='both',expand=True)
    table.tag_configure('失败',foreground='#AE4227');table.tag_configure('运行中',foreground=GREEN)
    table.bind('<<TreeviewSelect>>',controls);table.bind('<Double-Button-1>',lambda e:view('path'))
    tk.Label(box,textvariable=note,width=1,anchor='w',**label).pack(fill='x',pady=(10,5))
    tools=tk.Frame(box,bg=BG,height=round(38*scale));tools.pack(fill='x');tools.pack_propagate(False)
    logs=btn(tools,'日志',lambda:view('log'));openbtn=btn(tools,'打开 PDF',lambda:view('path'),True)
    add=btn(tools,'添加到 Zotero…',lambda:archive(selected()))
    stop=btn(tools,'取消',lambda:jobs.stop(selected()));retry=btn(tools,'重试',lambda:jobs.retry(selected()),True)
    remove=btn(tools,'移除记录',drop);actions=[logs,openbtn,add,stop,retry,remove]
    tk.Label(box,textvariable=status,anchor='w',width=1,fg='#506564',bg=BG,font=('Microsoft YaHei UI',9)).pack(fill='x',pady=(8,0))
    restore();refresh()
    if jobs.items:table.selection_set(jobs.items[-1].uid);table.see(jobs.items[-1].uid)
    win.minsize(int(640*scale),int(420*scale))
    win.after(100,tick);win.mainloop()
