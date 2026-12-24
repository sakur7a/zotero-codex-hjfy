"""Codex HJFY · Windows, Python 3.12"""

import os, sys, json, threading, subprocess as sp, ctypes
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from zotero_local import Zotero
from desktop_ui import (
    Theme,
    Action,
    Choice,
    Switch,
    QueueView,
    usage_dialog,
    cached_titles,
    theme_caption,
    DARK,
    row_group,
    BG,
    PAPER,
    INK,
    BLUE,
    MUTED,
    LINE,
    TEXT,
)

ROOT = Path(os.getenv("HJFY_DATA", Path(__file__).resolve().parent))
HOME = Path(os.environ["LOCALAPPDATA"]) / "LunaPaper"
HOME.mkdir(exist_ok=True, parents=True)
PREF = HOME / "settings.json"
try:
    cfg = json.loads(PREF.read_text("utf8"))
except (ValueError, OSError):
    cfg = {}

from translation_library import LIBRARY, resolve_old, refresh_index, rebuild
from paperqueue import Paper, Scheduler, parse
from codex_runtime import cached_models, native_models
from jobfiles import mutex, write
from queue import SimpleQueue
import win32event, win32api, winerror

EVENTS = SimpleQueue()
HISTORY = HOME / "queue.json"


def post(fn, *args):
    EVENTS.put((fn, args))


def tick():
    try:
        while not EVENTS.empty():
            fn, args = EVENTS.get()
            fn(*args)
    finally:
        if win.winfo_exists():
            win.after(100, tick)


def async_do(fn, ok, err):
    def run():
        try:
            post(ok, fn())
        except Exception as exc:
            post(err, str(exc))

    threading.Thread(target=run, daemon=True).start()


def selected():
    return next((t for t in jobs.items if t.uid == table.key), None)


def show_usage():
    if selected():
        return usage_dialog(win, ui, selected())


def primary_action():
    t = selected()
    if not t or t.archiving:
        return
    if t.state == "已完成":
        view("path")
    elif t.proc or t.state == "等待中":
        if t.usage:
            show_usage()
    else:
        set_filter("全部")
        jobs.retry(t)


def show_details():
    t = selected()
    if not t:
        return
    title = titles.get(Path(t.path).name) if t.path else None
    text = [title, t.source, t.state + "   ·   " + (t.detail or "等待处理"), t.usage, t.path]
    messagebox.showinfo("任务详情", "\n\n".join(x for x in text if x), parent=win)


def store():
    cfg.update(model=jobs.model, auto=auto.get(), limit=limit.get())
    if not PREF.exists() or PREF.read_text("utf8") != json.dumps(cfg, ensure_ascii=False):
        write(PREF, json.dumps(cfg, ensure_ascii=False))
    write(HISTORY, json.dumps([t.record() for t in jobs.items], ensure_ascii=False))


def restore():
    refresh_index()
    if cfg.get("path"):
        cfg["path"] = resolve_old(cfg["path"])
    if HISTORY.exists():
        try:
            for rec in json.loads(HISTORY.read_text("utf8")):
                t = Paper(**rec)
                t.path = resolve_old(t.path)
                if t.state in ("等待中", "运行中"):
                    t.state = "已暂停"
                    t.detail = "点击继续恢复"
                if t.state == "已完成" and not Path(t.path).is_file():
                    t.state = "失败"
                    t.detail = "译稿已移动或删除"
                if t.detail.startswith("正在") and t.state == "已完成":
                    t.detail = "译稿已保存"
                jobs.items.append(t)
        except (ValueError, TypeError, OSError):
            status.set("历史列表读取失败。")
    elif cfg.get("path") and Path(cfg["path"]).is_file():
        jobs.items.append(Paper(cfg["source"], cfg["route"], "已完成", "上次译稿", cfg["path"]))


def controls(*_):
    t = selected()
    for b in actions:
        b.pack_forget()
    if not t:
        if footer.winfo_manager():
            footer.pack_forget()
        return
    if not footer.winfo_manager():
        footer.pack(side="bottom", fill="x", before=listframe)
    details.pack(side="left")
    if t.log and Path(t.log).is_file():
        logs.pack(side="left")
    if t.usage:
        usagebtn.pack(side="left", padx=p(4))
    if t.proc or t.state == "等待中":
        stop.update_label("取消翻译" if t.proc else "移出队列", disabled=t.cancel)
        stop.pack(side="right")
        return
    if t.archiving:
        return
    remove.pack(side="left", padx=p(3))
    if t.state == "已完成":
        openbtn.pack(side="right")
        add.pack(side="right", padx=p(9))
    else:
        retry.update_label(
            "重试" if t.state == "失败" else "继续翻译", icon="retry" if t.state == "失败" else "play"
        )
        retry.pack(side="right")


def set_filter(name):
    global current_filter
    current_filter = name
    table.offset = 0
    show_queue()


def show_queue():
    by_state = {name: [] for name in filters}
    by_state["全部"] = list(reversed(jobs.items))
    for t in by_state["全部"]:
        by_state[row_group(t)].append(t)
    for name, tab in filters.items():
        tab.update_label(f"{name}  {len(by_state[name])}", active=name == current_filter)
    table.filtered = current_filter != "全部"
    table.set_rows(by_state[current_filter], titles)


def refresh():
    store()
    show_queue()


def enqueue(*args):
    pairs, bad = parse(entry.get("1.0", "end-1c"))
    if not pairs:
        status.set("请粘贴 arXiv 编号、链接或选择 PDF。")
        return "break"
    n = 0
    recheck = []
    for src, route in pairs:
        last, created = jobs.add(src, route)
        n += int(created)
        if (
            not created
            and auto.get()
            and route == "arXiv"
            and last.state == "已完成"
            and not last.archiving
            and last not in recheck
        ):
            recheck.append(last)
    entry.delete("1.0", "end")
    entry.insert("1.0", "\n".join(bad))
    set_filter("全部")
    jobs.pump()
    table.select(last.uid)
    status.set(
        f"已加入 {n} 篇"
        + (f"，跳过 {len(pairs)-n} 个重复项" if n < len(pairs) else "")
        + (f"，{len(bad)} 项未识别，已留在输入框" if bad else "")
    )
    if recheck:
        status.set(f"复用 {len(recheck)} 篇本地译稿，正在核对 Zotero 附件。")
        for task in recheck:
            archive(task, True)
    return "break"


def clip():
    try:
        s = win.clipboard_get()
    except tk.TclError:
        status.set("剪贴板为空")
        return
    entry.delete("1.0", "end")
    entry.insert("1.0", s.strip())
    entry.focus_set()


def pick():
    files = filedialog.askopenfilenames(filetypes=[("PDF", "*.pdf")])
    if files:
        if entry.get("1.0", "end-1c").strip():
            entry.insert("end", "\n")
        entry.insert("end", "\n".join(files))


def folder():
    LIBRARY.mkdir(exist_ok=True, parents=True)
    os.startfile(LIBRARY)


def browse():
    async_do(rebuild, os.startfile, lambda msg: messagebox.showerror("译文库", msg, parent=win))


def view(attr):
    t = selected()
    if not t or not getattr(t, attr):
        return
    try:
        if attr == "log":
            sp.Popen(["notepad.exe", t.log])
        else:
            os.startfile(t.path)
    except OSError as e:
        status.set(str(e))


def completed(t):
    titles.update(cached_titles(HOME))
    cfg.update(path=t.path, source=t.source, route=t.route)
    if auto.get():
        archive(t, True)


def archive(t, automatic=False):
    if not t or t.state != "已完成" or t.archiving:
        return
    if not automatic and any(getattr(r, "manual", False) for r in jobs.items):
        return
    t.warning = " · 请查排版日志" if "排版日志" in t.detail else ""
    t.manual = not automatic
    t.archiving = True
    t.detail = "正在匹配 Zotero…"
    refresh()
    if t.route == "arXiv":
        from zotero_bridge import archive_arxiv

        def progress(text):
            t.detail = text
            refresh()

        def imported(key):
            t.manual = t.archiving = False
            progress("原文和译文已就绪 · " + key + t.warning)

        def failed(msg):
            t.manual = t.archiving = False
            progress("归档失败 · " + msg)
            status.set("译稿已保留。" + msg)
            if not automatic:
                messagebox.showerror("Zotero", msg, parent=win)

        async_do(
            lambda: archive_arxiv(t.source, t.path, lambda text: post(progress, text)), imported, failed
        )
        return

    def find():
        z = Zotero()
        return z, z.match(t.source, ROOT)

    def done(pair):
        z, items = pair
        t.manual = False
        if automatic and len(items) == 1:
            attach(z, items[0], t)
            return
        t.archiving = False
        t.detail = "请手动选择 Zotero 条目" if automatic else "译稿已保存"
        refresh()
        if not automatic:
            picker(z, items, t)

    def offline(e):
        t.manual = False
        t.archiving = False
        t.detail = "Zotero 不可用，译稿已保留"
        refresh()
        if not automatic:
            messagebox.showerror("Zotero", e, parent=win)

    async_do(find, done, offline)


def attach(z, item, t):
    t.archiving = True
    t.detail = "正在归档，请留意 Zotero 授权"
    refresh()

    def put():
        with mutex("zotero-attach"):
            return z.attach(item["key"], t.path, t.route)

    def done(msg):
        t.archiving = False
        t.detail = msg + " · " + item["key"] + getattr(t, "warning", "")
        refresh()

    def error(msg):
        t.archiving = False
        t.detail = "归档失败 · " + msg
        refresh()
        status.set("归档失败，点击「添加到 Zotero」可重试。")

    async_do(put, done, error)


def close():
    if any(t.archiving for t in jobs.items):
        status.set("正在归档，完成后可关闭。")
        return
    if jobs.active:
        if not messagebox.askyesno(
            "暂停翻译", "暂停全部任务并退出？已完成的章节会保留，下次打开后可继续。", parent=win
        ):
            return
        jobs.paused = True
        for task in jobs.active:
            jobs.stop(task)

        def wait():
            if jobs.active:
                win.after(120, wait)
            else:
                store()
                win.destroy()

        win.after(120, wait)
    else:
        store()
        win.destroy()


def change_limit(*_):
    jobs.limit = limit.get()
    jobs.pump()


def drop():
    t = selected()
    if t and not t.archiving and not t.proc:
        jobs.items.remove(t)
        refresh()


def picker(z, items, t):
    dlg = tk.Toplevel(win, bg=BG)
    dlg.title("选择 Zotero 条目")
    dlg.transient(win)
    dlg.grab_set()
    dlg.geometry("+%d+%d" % (win.winfo_rootx() + 8, win.winfo_rooty() + 12))
    body = tk.Frame(dlg, bg=BG, padx=20, pady=18)
    body.pack(fill="both", expand=True)
    tk.Label(body, text="将译稿添加为所选文献的子附件", **label).pack(anchor="w")
    top = tk.Frame(body, bg=BG)
    top.pack(fill="x", pady=10)
    query = tk.Entry(
        top,
        font=font,
        relief="flat",
        bg=PAPER,
        fg=INK,
        insertbackground=BLUE,
        highlightbackground=LINE,
        highlightcolor=BLUE,
        highlightthickness=1,
        bd=2,
    )
    query.pack(side="left", fill="x", expand=True, ipady=p(6))
    tree = ttk.Treeview(body, show="headings", columns=("title", "year"), height=8, selectmode="browse")
    tree.heading("title", text="文献标题", anchor="w")
    tree.heading("year", text="年份")
    tree.column("title", width=int(435 * scale))
    tree.column("year", width=int(85 * scale), anchor="center")
    sc = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sc.set)
    tree.pack(fill="both", expand=True)
    sc.place(in_=tree, relx=1, rely=0, relheight=1, anchor="ne")
    detail = tk.StringVar()
    tk.Label(body, textvariable=detail, wraplength=int(500 * scale), justify="left", **label).pack(
        fill="x", pady=10
    )
    rows = {}

    def select(*_):
        if tree.selection():
            k = tree.selection()[0]
            r = rows[k]
            detail.set(r["title"] + "  ·  " + k)

    def populate(lst):
        if not dlg.winfo_exists():
            return
        tree.delete(*tree.get_children())
        rows.clear()
        for r in lst:
            k = r["key"]
            rows[k] = r
            tree.insert("", "end", iid=k, values=(r.get("title") or "(无标题)", r.get("date", "")[:4]))
        detail.set("未找到匹配项，请按标题、作者或编号搜索。" if not lst else "请选中目标文献。")
        if len(lst) == 1:
            tree.selection_set(lst[0]["key"])
            select()

    def search(*_):
        q = query.get().strip()
        if not q:
            return
        detail.set("搜索中…")
        tree.delete(*tree.get_children())
        rows.clear()
        async_do(lambda: z.search(q), populate, lambda e: detail.set(e) if dlg.winfo_exists() else None)

    def submit(*_):
        if tree.selection():
            r = rows[tree.selection()[0]]
            dlg.destroy()
            attach(z, r, t)

    query.bind("<Return>", search)
    tree.bind("<<TreeviewSelect>>", select)
    btn(top, "搜索", search).pack(side="right", padx=(8, 0))
    btn(body, "添加中文 PDF", submit, True).pack(anchor="e")
    populate(items)
    theme_caption(dlg)
    query.focus_set()


def btn(parent, text, cmd, primary=False):
    return Action(parent, ui, text, cmd, kind="primary" if primary else "line")


def focus_next(event):
    event.widget.tk_focusNext().focus_set()
    return "break"


def input_key(event):
    if event.state & 1:
        entry.insert("insert", "\n")
        entry.see("insert")
        return "break"
    return enqueue()


def adapt(event):
    global compact
    if event.widget is not win or compact == (event.height < p(622)):
        return
    compact = not compact
    panel.configure(height=p(103 if compact else 142))
    entry.place_configure(height=p(27 if compact else 72))
    main.configure(pady=p(12 if compact else 20))
    options.pack_configure(pady=(p(8), p(10 if compact else 20)))
    table.row_h = p(58 if compact else 70)
    table.draw()


def draw_composer(*_):
    w, h = panel.winfo_width(), panel.winfo_height()
    if w < 4 or h < 4:
        return
    panel.delete("shell")
    # Keep only the current input background while resizing large windows.
    panel.stamp = ui._shape(w, h, p(13), BG, PAPER, "#84A6FF" if win.focus_get() == entry else LINE)
    panel.create_image(0, 0, image=panel.stamp, anchor="nw", tags="shell")
    panel.tag_lower("shell")


def update_placeholder(*_):
    if entry.get("1.0", "end-1c"):
        hint.place_forget()
    else:
        hint.place(x=p(6), y=0)
    entry.edit_modified(False)


def select_model():
    jobs.model = model.get()
    store()
    status.set("后续任务使用 " + jobs.model + " · Low")


def update_choices(values):
    if values:
        selector.choices = values
        if jobs.model not in values:
            selector.choose(values[0])


def notify(*_):
    global clear_status
    if clear_status:
        win.after_cancel(clear_status)
    if status.get():
        feedback.place(relx=0.5, y=p(15), anchor="n")
        feedback.lift()
        clear_status = win.after(4800, lambda: status.set(""))
    else:
        feedback.place_forget()
        clear_status = None


if __name__ == "__main__":
    instance = win32event.CreateMutex(None, False, "Local\\LunaPaperQueueWindow")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        import win32gui

        hwnd = win32gui.FindWindow(None, "Codex HJFY · 翻译队列")
        if hwnd:
            win32gui.ShowWindow(hwnd, 9)
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
        sys.exit()
    ctypes.windll.user32.SetProcessDPIAware()
    win = tk.Tk()
    win.title("Codex HJFY · 翻译队列")
    scale = win.winfo_fpixels("1i") / 96
    ui = Theme(win)
    p, f = ui.p, ui.font
    font = f(13)
    label = dict(font=font, bg=BG, fg=TEXT)
    win.configure(bg=BG)
    win.protocol("WM_DELETE_WINDOW", close)
    win.minsize(p(700), p(526))
    win.geometry(f"{p(942)}x{min(p(699),win.winfo_screenheight()-p(92))}")
    auto = tk.BooleanVar(value=cfg.get("auto", False))
    limit = tk.IntVar(value=max(1, min(6, cfg.get("limit", 3))))
    status = tk.StringVar()
    jobs = Scheduler(ROOT, HOME, post, completed, refresh, limit.get())
    recent = cached_models()
    choices = recent or cached_models(None) or ["gpt-6-luna"]
    saved = cfg.get("model", "gpt-6-luna")
    jobs.model = saved if saved in choices else choices[0]
    model = tk.StringVar(value=jobs.model)

    header = tk.Frame(win, bg=PAPER, padx=p(25), pady=p(15))
    header.pack(fill="x")
    logo = ui.logo[min((32, 40, 48, 64), key=lambda k: abs(k - p(36)))]
    tk.Label(header, image=logo, bd=0, bg=PAPER).pack(side="left")
    tk.Label(
        header, text="Codex HJFY", font=f(22, False, "Segoe UI Variable Display Semib"), bg=PAPER, fg=INK
    ).pack(side="left", padx=p(9))
    Action(header, ui, "打开文件夹", folder, icon="folder").pack(side="right")
    tk.Frame(header, bg=LINE, width=1, height=p(16)).pack(side="right", padx=p(8))
    Action(header, ui, "译文库", browse, icon="library").pack(side="right")
    tk.Frame(win, bg=LINE, height=1).pack(fill="x")
    main = tk.Frame(win, bg=BG, padx=p(25), pady=p(20))
    main.pack(fill="both", expand=True)

    panel = tk.Canvas(main, bg=BG, width=1, height=p(142), bd=0, highlightthickness=0)
    panel.pack(fill="x")
    panel.bind("<Configure>", draw_composer)
    entry = tk.Text(
        panel,
        bg=PAPER,
        fg=INK,
        bd=0,
        highlightthickness=0,
        font=f(15),
        insertbackground=BLUE,
        selectbackground="#344D7B" if DARK else "#C5D8FF",
        selectforeground=INK,
        wrap="word",
        undo=True,
        spacing3=p(3),
    )
    entry.place(x=p(17), y=p(15), relwidth=1, width=-p(34), height=p(72))
    entry.bind("<Return>", input_key)
    entry.bind("<Tab>", focus_next)
    entry.bind("<FocusIn>", draw_composer)
    entry.bind("<FocusOut>", draw_composer)
    hint = tk.Label(
        entry,
        text="输入 arXiv 编号、论文链接或 PDF 路径，每行一篇",
        font=f(15),
        bg=PAPER,
        fg=MUTED,
        cursor="xterm",
        padx=0,
        pady=0,
    )
    hint.bind("<Button-1>", lambda _: entry.focus_set())
    entry.bind("<<Modified>>", update_placeholder)
    update_placeholder()
    entry.focus_set()
    toolbar = tk.Frame(panel, bg=PAPER)
    toolbar.place(x=p(10), rely=1, y=-p(53), relwidth=1, width=-p(24), height=p(39))
    Action(toolbar, ui, "粘贴", clip, icon="paste").pack(side="left")
    Action(toolbar, ui, "选择 PDF", pick, icon="pdf").pack(side="left", padx=p(3))
    go = Action(toolbar, ui, "加入队列", enqueue, icon="add", kind="primary", height=38, size=14)
    go.pack(side="right")

    def scroll_entry(first, last):
        if float(first) <= 0 and float(last) >= 1:
            entry_scroll.place_forget()
        else:
            entry_scroll.set(first, last)
            entry_scroll.place(in_=entry, relx=1, relheight=1, anchor="ne")
            entry_scroll.lift()

    entry_scroll = ttk.Scrollbar(panel, orient="vertical", command=entry.yview)
    entry.configure(yscrollcommand=scroll_entry)
    entry.place_configure(width=-p(47))
    options = tk.Frame(main, bg=BG)
    options.pack(fill="x", pady=(p(11), p(20)))
    tk.Label(options, text="翻译模型", **label).pack(side="left", padx=(0, p(7)))
    selector = Choice(options, ui, model, choices, select_model, 170)
    selector.pack(side="left")
    tk.Label(options, text="Low", font=f(12, True, "Segoe UI"), fg=MUTED, bg=BG).pack(
        side="left", padx=(p(7), p(18))
    )
    tk.Label(options, text="并行", **label).pack(side="left", padx=(0, p(6)))
    parallel = Choice(options, ui, limit, list(range(1, 7)), change_limit, 76, " 篇")
    parallel.pack(side="left")
    switch = Switch(options, ui, auto, "自动归档到 Zotero", store)
    switch.pack(side="right")
    if saved not in recent:
        async_do(native_models, update_choices, lambda msg: status.set("使用本地模型缓存"))

    current_filter = "全部"
    filters = {}
    strip = tk.Frame(main, bg=BG)
    strip.pack(fill="x", pady=(0, p(10)))
    tk.Label(strip, text="翻译队列", font=f(17, True), bg=BG, fg=INK).pack(side="left")
    for name in reversed(("全部", "进行中", "已完成", "待处理")):
        tab = Action(strip, ui, name, lambda n=name: set_filter(n), height=30, size=13)
        tab.pack(side="right", padx=(p(2), 0))
        filters[name] = tab

    outline = tk.Frame(main, bg=LINE, bd=0, padx=1, pady=1)
    outline.pack(fill="both", expand=True)
    queue = tk.Frame(outline, bg=PAPER)
    queue.pack(fill="both", expand=True)
    listframe = tk.Frame(queue, bg=PAPER)
    listframe.pack(fill="both", expand=True)
    table = QueueView(listframe, ui, controls, primary_action)
    table.pack(fill="both", expand=True)
    footer = tk.Frame(queue, bg=PAPER)
    tk.Frame(footer, bg=LINE, height=1).pack(fill="x")
    tools = tk.Frame(footer, bg=PAPER, padx=p(12), pady=p(13))
    tools.pack(fill="x")
    logs = Action(tools, ui, "日志", lambda: view("log"), icon="log")
    details = Action(tools, ui, "详情", show_details, icon="info")
    usagebtn = Action(tools, ui, "用量", show_usage, icon="stats")
    remove = Action(tools, ui, "移除记录", drop, icon="trash", kind="danger")
    openbtn = Action(tools, ui, "打开 PDF", lambda: view("path"), kind="primary", icon="open", height=36)
    add = Action(
        tools, ui, "添加到 Zotero", lambda: archive(selected()), kind="line", icon="attach", height=36
    )
    stop = Action(tools, ui, "取消", lambda: jobs.stop(selected()), icon="stop", kind="line")
    retry = Action(tools, ui, "重试", primary_action, kind="primary", icon="retry", height=36)
    actions = [logs, details, usagebtn, remove, openbtn, add, stop, retry]
    clear_status = None
    feedback = tk.Label(
        win, textvariable=status, bg=INK, fg=PAPER, font=f(13), padx=p(13), pady=p(8), wraplength=p(485)
    )
    feedback.bind("<Button-1>", lambda _: status.set(""))
    status.trace_add("write", notify)
    restore()
    titles = cached_titles(HOME)
    refresh()
    compact = False
    win.bind("<Configure>", adapt, add="+")
    theme_caption(win)
    win.after(100, tick)
    win.mainloop()
