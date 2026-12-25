"""Windows desktop controls for Codex HJFY. No webview or third-party widget runtime."""

import json
import math
import re
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import font as tkfont, ttk
from zipfile import ZipFile


BG = PAPER = "#FFFFFF"
INK = "#191919"
TEXT = "#494949"
MUTED = "#707070"
LINE = "#DFDFDF"
FAINT = "#EEEEEE"
TINT = "#F6F6F6"
RED = "#AE3932"


def row_group(t):
    if t.archiving or t.state in ("运行中", "等待中"):
        return "进行中"
    if t.state == "已完成" and not t.detail.startswith("归档失败"):
        return "已完成"
    return "待处理"


def describe(t):
    msg = (t.detail or "").split("\n", 1)[0].strip()
    if t.archiving:
        return "归档中", msg
    if t.state == "已完成" and msg.startswith("归档失败"):
        return "待归档", "PDF 已保存，归档失败"
    if t.state == "失败" and re.search(
        r"Traceback|subprocess\.|CalledProcessError|^[\w.]+Error:|[A-Z]:\\", msg
    ):
        msg = "翻译中断，查看日志" if t.log else "翻译中断，可重试"
    if msg.startswith(("原文和译文已就绪", "已添加并核验中文附件")) and "排版" not in msg:
        msg = "已归档到 Zotero"
    if msg in ("上次译稿", "译稿已保存"):
        msg = "已保存至译文库"
    if msg == "点击继续恢复":
        msg = "可从上次进度继续"
    return t.state, msg or ("等待空闲进程" if t.state == "等待中" else "准备中")


def cached_titles(home):
    try:
        items = json.loads((home / "data/library-titles.json").read_text("utf8"))
        return {Path(k.split(":", 1)[0]).name: v for k, v in items.items() if isinstance(v, str)}
    except (OSError, ValueError, AttributeError):
        return {}


def _rgb(value):
    return tuple(bytes.fromhex(value[1:]))


def _blend(a, b, coverage):
    t = max(0, min(1, coverage))
    return bytes(round(x + (y - x) * t) for x, y in zip(a, b))


def _rounded(w, h, radius, outside, fill, stroke=None, weight=1):
    """Render only a small corner per scan line. The flat centre is a byte repeat."""
    r = min(radius, w // 2, h // 2)
    edge = min(w // 2, max(r, weight))
    pad, bg = _rgb(outside), _rgb(fill)
    line = _rgb(stroke) if stroke else bg
    rows = []
    for j in range(min(h, max(r, weight) + 1)):
        y = max(0, r - j - 0.5)
        pixel = lambda d: _blend(pad, _blend(line, bg, d - weight + 0.5), d + 0.5)
        left = [pixel(r - math.hypot(r - i - 0.5, y)) for i in range(edge)]
        rows.append(b"".join(left) + pixel(r - y) * (w - 2 * edge) + b"".join(reversed(left)))
    return f"P6\n{w} {h}\n255\n".encode() + b"".join(
        rows[min(j, h - 1 - j, len(rows) - 1)] for j in range(h)
    )


class Theme:
    def __init__(self, root):
        self.root = root
        self.scale = root.winfo_fpixels("1i") / 96
        self.font = lru_cache(40)(self._font)
        self.shape = lru_cache(64)(self._shape)
        self.logo = {}
        here = Path(__file__).resolve().parent
        for size in [16, 32, 40, 48, 64, 128]:
            name = f"assets/mark{size}.png"
            if here.is_file():
                with ZipFile(here) as z:
                    data = z.read(name)
            else:
                data = (here.parent / name).read_bytes()
            self.logo[size] = tk.PhotoImage(master=root, data=data)
        root.iconphoto(True, *self.logo.values())
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(
            "Treeview",
            font=self.font(13),
            rowheight=self.p(36),
            background=PAPER,
            fieldbackground=PAPER,
            foreground=INK,
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            font=self.font(12, True),
            background=BG,
            foreground=MUTED,
            relief="flat",
            padding=self.p(7),
        )
        style.map("Treeview", background=[("selected", TINT)], foreground=[("selected", INK)])
        style.configure(
            "Vertical.TScrollbar",
            background=LINE,
            troughcolor=PAPER,
            arrowcolor=MUTED,
            borderwidth=0,
            width=self.p(12),
            arrowsize=self.p(12),
            gripcount=0,
            lightcolor=PAPER,
            darkcolor=PAPER,
        )

    def p(self, n):
        return round(n * self.scale)

    def _font(self, size, strong=False, family=None):
        return tkfont.Font(
            root=self.root,
            family=family or "Microsoft YaHei UI",
            size=-self.p(size),
            weight="bold" if strong else "normal",
        )

    def _shape(self, w, h, r, bg, fill, border=None):
        return tk.PhotoImage(
            master=self.root, format="PPM", data=_rounded(w, h, r, bg, fill, border, max(1, self.p(1)))
        )

    def fit(self, text, width, font):
        if font.measure(text) <= width:
            return text
        a, b = 0, len(text)
        while a < b:
            m = (a + b + 1) // 2
            if font.measure(text[:m] + "…") <= width:
                a = m
            else:
                b = m - 1
        return text[:a] + "…" if a else ""


class Action(tk.Canvas):
    def __init__(self, parent, theme, text, cmd, *, kind="plain", height=34, width=None, size=13):
        self.ui, self.title, self.cmd, self.kind = theme, text, cmd, kind
        self.hover = self.pressed = self.disabled = self.active = False
        self.font = theme.font(size, kind == "primary")
        self.fixed = width
        p = theme.p
        super().__init__(
            parent,
            width=self.needed(),
            height=p(height),
            highlightthickness=0,
            bd=0,
            takefocus=1,
            bg=parent.cget("bg"),
            cursor="hand2",
        )
        self.bind("<Configure>", self.paint)
        self.bind("<Enter>", lambda _: self.point(True))
        self.bind("<Leave>", lambda _: self.point(False))
        self.bind("<FocusIn>", self.paint)
        self.bind("<FocusOut>", self.paint)
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<ButtonRelease-1>", self.release)
        for event in ("<Return>", "<space>"):
            self.bind(event, self.invoke)

    def needed(self):
        if self.fixed:
            return self.ui.p(self.fixed)
        return self.font.measure(self.title) + self.ui.p(32 if self.kind == "primary" else 22)

    def update_label(self, text, *, disabled=False, active=False):
        self.title, self.disabled, self.active = text, disabled, active
        self.configure(
            cursor="arrow" if disabled else "hand2", width=self.needed(), takefocus=int(not disabled)
        )
        self.paint()

    def point(self, inside):
        self.hover = inside
        self.paint()

    def press(self, event):
        self.pressed = True
        self.paint()

    def release(self, event):
        pressed, self.pressed = self.pressed, False
        self.paint()
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self, event=None):
        if not self.disabled:
            self.cmd()
        return "break"

    def paint(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 3 or h < 3:
            return
        p = self.ui.p
        outer = self["bg"]
        bg, fg, edge = outer, TEXT, None
        if self.kind == "primary":
            bg, fg = ("#000000" if self.pressed else "#373737" if self.hover else INK), PAPER
        elif self.active:
            fg = INK
        elif self.hover or self.pressed:
            bg, fg = (TINT, RED) if self.kind == "danger" else (TINT, INK)
        elif self.kind == "line":
            bg, edge = PAPER, LINE
        if self.disabled:
            bg, fg = FAINT, MUTED
        if self.focus_get() == self:
            edge = "#999999"
        self.delete("all")
        self.image = self.ui.shape(w, h, p(6), outer, bg, edge)
        self.create_image(0, 0, image=self.image, anchor="nw")
        if self.active:
            self.create_line(p(10), h - p(2), w - p(10), h - p(2), fill=INK, width=p(2))
        self.create_text(w // 2, h // 2, text=self.title, font=self.font, fill=fg)


class Choice(Action):
    def __init__(self, parent, theme, variable, choices, on_change, width, suffix=""):
        self.var, self.choices, self.on_change, self.suffix = variable, choices, on_change, suffix
        super().__init__(parent, theme, "", self.open, kind="plain", width=width, height=30)
        self.bind("<Down>", self.invoke)
        self.bind("<Alt-Down>", self.invoke)
        variable.trace_add("write", lambda *_: self.paint())

    def paint(self, event=None):
        super().paint(event)
        w, h = self.winfo_width(), self.winfo_height()
        if w < 3:
            return
        p = self.ui.p
        name = self.ui.fit(str(self.var.get()) + self.suffix, w - p(34), self.font)
        self.create_text(p(11), h // 2, text=name, anchor="w", font=self.font, fill=INK)
        x, y = w - p(14), h // 2
        self.create_line(
            x - p(4), y - p(2), x, y + p(2), x + p(4), y - p(2), fill=MUTED, width=max(1, p(1))
        )

    def choose(self, name):
        self.var.set(name)
        self.on_change()

    def open(self):
        if hasattr(self, "menu"):
            self.menu.destroy()
        menu = tk.Menu(self, tearoff=False)
        self.menu = menu
        for name in self.choices:
            menu.add_radiobutton(
                label=str(name) + self.suffix, value=name, variable=self.var, command=self.on_change
            )
        try:
            menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        finally:
            menu.grab_release()


class Switch(Action):
    def __init__(self, parent, theme, variable, text, changed):
        self.variable, self.changed = variable, changed
        super().__init__(
            parent, theme, text, self.toggle, width=theme.font(13).measure(text) / theme.scale + 55
        )
        variable.trace_add("write", lambda *_: self.paint())

    def toggle(self):
        self.variable.set(not self.variable.get())
        self.changed()

    def paint(self, event=None):
        if self.winfo_width() < 3:
            return
        self.delete("all")
        p = self.ui.p
        on = self.variable.get()
        tint = INK if on else "#BDBDBD"
        w, h = p(33), p(19)
        y = self.winfo_height() // 2
        self.image = self.ui.shape(w, h, h // 2, self["bg"], tint)
        self.create_image(p(6), y - h // 2, image=self.image, anchor="nw")
        r = p(7)
        x = p(29 if on else 15)
        self.knob = self.ui.shape(2 * r, 2 * r, r, tint, PAPER)
        self.create_image(x - r, y - r, image=self.knob, anchor="nw")
        self.create_text(
            p(49), y, anchor="w", text=self.title, font=self.font, fill=INK if self.hover else TEXT
        )
        if self.focus_get() == self:
            self.create_rectangle(1, 1, self.winfo_width() - 2, 2 * y - 1, outline=INK, dash=(2, 2))


class QueueView(tk.Canvas):
    """A single virtual list. Selection belongs to a task, never to a row number."""

    def __init__(self, parent, theme, on_select, on_action):
        super().__init__(
            parent, highlightthickness=0, bd=0, background=PAPER, width=1, height=1, takefocus=1
        )
        self.ui, self.on_select, self.on_action = theme, on_select, on_action
        self.rows, self.names, self.images = [], {}, []
        self.filtered = False
        self.action_x = 0
        self.key = self.hot = None
        self.offset = 0
        self.row_h = theme.p(66)
        self.bar = ttk.Scrollbar(parent, orient="vertical", command=self.scroll)
        self.bind("<Configure>", self.draw)
        self.bind(
            "<MouseWheel>", lambda e: self.shift(-int(e.delta / 120) or (-1 if e.delta > 0 else 1))
        )
        self.bind("<Motion>", self.point)
        self.bind("<Leave>", self.leave)
        self.bind("<Button-1>", self.click)
        self.bind("<Double-Button-1>", self.double)
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)
        self.bind("<Return>", lambda _: self.activate())
        for key, step in [("Up", -1), ("Down", 1), ("Home", -(10**7)), ("End", 10**7)]:
            self.bind("<" + key + ">", lambda _, d=step: self.move_by(d))
        self.bind("<Prior>", lambda _: self.move_by(-self.capacity()))
        self.bind("<Next>", lambda _: self.move_by(self.capacity()))

    def activate(self):
        if self.key:
            self.on_action()

    def capacity(self):
        return max(1, self.winfo_height() // self.row_h)

    def scroll(self, op, n, *args):
        if op == "moveto":
            self.offset = round(float(n) * len(self.rows))
            self.draw()
        else:
            self.shift(int(n) * (self.capacity() if args[0] == "pages" else 1))

    def shift(self, n):
        self.offset += n
        self.draw()

    def index_at(self, y):
        i = self.offset + y // self.row_h
        return i if 0 <= i < len(self.rows) and y >= 0 else None

    def move_by(self, n):
        if self.rows:
            i = next((i for i, t in enumerate(self.rows) if t.uid == self.key), 0)
            self.select(self.rows[max(0, min(i + n, len(self.rows) - 1))].uid)
        return "break"

    def select(self, uid):
        self.key = uid
        for i, t in enumerate(self.rows):
            if uid == t.uid:
                self.offset = max(i - self.capacity() + 1, min(i, self.offset))
                break
        self.draw()
        self.on_select()

    def set_rows(self, rows, names):
        self.rows, self.names = rows, names
        if not any(t.uid == self.key for t in rows):
            self.select(rows[0].uid if rows else None)
        else:
            self.draw()
            self.on_select()

    def point(self, e):
        i = self.index_at(e.y)
        self.configure(cursor="hand2" if i is not None and e.x >= self.action_x else "arrow")
        if i != self.hot:
            self.hot = i
            self.draw()

    def leave(self, e):
        self.hot = None
        self.draw()

    def click(self, e):
        i = self.index_at(e.y)
        if i is not None:
            self.focus_set()
            self.select(self.rows[i].uid)
            if e.x >= self.action_x:
                self.activate()

    def double(self, e):
        i = self.index_at(e.y)
        if i is not None and e.x < self.action_x and self.rows[i].state == "已完成":
            self.activate()

    def badge(self, x, y, w, h, r, bg, fill):
        stamp = self.ui.shape(w, h, r, bg, fill)
        self.images.append(stamp)
        self.create_image(x, y - h // 2, anchor="nw", image=stamp)

    def draw(self, event=None):
        width, h = self.winfo_width(), self.winfo_height()
        if width < 4 or h < 4:
            return
        self.delete("all")
        self.images.clear()
        ui = self.ui
        p, f = ui.p, ui.font
        n = len(self.rows)
        self.offset = max(0, min(self.offset, n - self.capacity()))
        if n > self.capacity():
            self.bar.place(relx=1, anchor="ne", relheight=1)
            self.bar.lift()
            self.bar.set(self.offset / n, (self.offset + self.capacity()) / n)
            width -= p(14)
        else:
            self.bar.place_forget()
        self.action_x = width - p(67)
        if not n:
            y = h // 2
            self.create_text(
                width // 2,
                y,
                text="暂无翻译任务" if not self.filtered else "没有符合筛选条件的任务",
                fill=MUTED,
                font=f(14),
            )
            return
        state_x = max(round(width * 0.475), min(round(width * 0.565), width - p(335)))
        detail_x = state_x + p(83)
        for i in range(self.offset, min(n, self.offset + self.capacity() + 1)):
            t = self.rows[i]
            selected = t.uid == self.key
            y = (i - self.offset) * self.row_h
            mid = y + self.row_h // 2
            bg = TINT if selected else "#FAFAFA" if self.hot == i else PAPER
            self.create_rectangle(0, y, width, y + self.row_h, fill=bg, outline="")
            if selected:
                self.create_rectangle(0, y, p(2), y + self.row_h, fill=INK, outline="")
            if i != self.offset:
                self.create_line(0, y, width, y, fill=FAINT)
            if selected and self.focus_get() == self:
                self.create_rectangle(1, y + 1, width - 1, y + self.row_h - 1, outline="#B5B5B5")
            title = self.names.get(Path(t.path).name) if t.path else None
            name = title or t.name
            if t.route == "arXiv":
                meta = "arXiv  ·  " + t.name if title else "arXiv 论文"
            else:
                meta = t.name if title else "PDF 文档"
            if t.path and t.route == "arXiv":
                slug = Path(t.path).stem.removeprefix(t.source + "-").removesuffix("-zh")
                if slug == "luna":
                    slug = "gpt-6-luna"
                if slug.startswith("gpt-"):
                    meta += "    ·    " + slug
            state, detail = describe(t)
            fg = RED if state in ("失败", "待归档") else TEXT
            left = p(15)
            for s, font, y0, color in [
                (name, f(14), mid - p(11), INK),
                (meta, f(12), mid + p(12), MUTED),
            ]:
                self.create_text(
                    left,
                    y0,
                    text=ui.fit(s, state_x - left - p(16), font),
                    anchor="w",
                    font=font,
                    fill=color,
                )
            self.create_text(state_x, mid, text=state, font=f(13), fill=fg, anchor="w")
            room = self.action_x - detail_x - p(5)
            secondary = t.usage.split(" · ")[0].split("（")[0].replace("全新翻译预计", "预计")
            if " · " in t.usage and t.usage.endswith(" 秒"):
                secondary += " · " + t.usage.split(" · ")[-1]
            self.create_text(
                detail_x,
                mid - (p(10) if secondary else 0),
                text=ui.fit(detail, room, f(13)),
                font=f(13),
                fill=TEXT,
                anchor="w",
            )
            if secondary:
                self.create_text(
                    detail_x,
                    mid + p(11),
                    text=ui.fit(secondary, room, f(12)),
                    anchor="w",
                    fill=MUTED,
                    font=f(12),
                )
            fraction = re.search(r"(\d+)\s*/\s*(\d+)", detail)
            if state == "运行中" and fraction and int(fraction[2]):
                done = min(1, int(fraction[1]) / int(fraction[2]))
                self.badge(state_x, mid + p(15), p(48), p(3), p(1), bg, LINE)
                if done:
                    self.badge(state_x, mid + p(15), max(p(3), round(p(48) * done)), p(3), p(1), bg, INK)
            action = {
                "已完成": "打开",
                "待归档": "打开",
                "失败": "重试",
                "已暂停": "继续",
                "已取消": "继续",
            }.get(state)
            if action:
                self.create_text(width - p(16), mid, anchor="e", text=action, font=f(13), fill=INK)
            elif t.usage and not t.archiving:
                self.create_text(width - p(16), mid, anchor="e", text="用量", font=f(13), fill=INK)


def usage_dialog(parent, ui, task):
    p, f = ui.p, ui.font
    try:
        info = json.loads(Path(task.log + ".usage.json").read_text("utf8"))
        counts = info["usage"]
        rows = info["requests"]
        if not isinstance(counts, dict) or not isinstance(rows, list):
            raise ValueError
    except (OSError, KeyError, TypeError, ValueError):
        info, counts, rows = {}, {}, []
    dlg = tk.Toplevel(parent, background=PAPER)
    dlg.transient(parent)
    dlg.title("Codex HJFY · 翻译用量")
    dlg.resizable(False, False)
    dlg.bind("<Escape>", lambda _: dlg.destroy())
    body = tk.Frame(dlg, bg=PAPER, padx=p(24), pady=p(20))
    body.pack(fill="both", expand=True)

    def text(frame, s, size=13, color=INK, bold=False):
        return tk.Label(
            frame,
            text=s,
            font=f(size, bold),
            fg=color,
            bg=frame["bg"],
            anchor="w",
            wraplength=p(423),
            justify="left",
            padx=0,
            pady=0,
        )

    def pair(frame, k, v, strong=False):
        line = tk.Frame(frame, bg=frame["bg"])
        line.pack(fill="x", pady=p(4))
        text(line, k, 13, TEXT).pack(side="left")
        text(line, v, 13, INK, strong).pack(side="right")

    def total(n):
        return f"{n:,}" if isinstance(n, int) else "—"

    text(body, "翻译用量", 19, INK, True).pack(anchor="w")
    head = task.name + ("   /   " + info["model"] + " · Low" if info.get("model") else "")
    text(body, head, 12, MUTED).pack(anchor="w", pady=(p(4), p(16)))
    msg = info.get("summary") or task.usage or "暂无统计"
    if rows or info.get("status") == "complete":
        summary = tk.Frame(body, bg=PAPER, pady=p(6))
        summary.pack(fill="x")
        text(summary, total(counts.get("total_tokens")) + " token", 22, INK, True).pack(anchor="w")
        text(
            summary, "扣除缓存后 " + total(counts.get("uncached_plus_output")) + " token", 12, TEXT
        ).pack(anchor="w")
        pair(
            body,
            "输入  /  其中缓存",
            total(counts.get("input_tokens")) + "  /  " + total(counts.get("cached_input_tokens")),
        )
        pair(
            body,
            "输出  /  其中推理",
            total(counts.get("output_tokens")) + "  /  " + total(counts.get("reasoning_output_tokens")),
        )
        pair(body, "模型调用  /  其中重试", f"{len(rows)} 次  /  {info.get('retries',0)} 次")
        if info.get("wall_seconds") is not None:
            pair(body, "总耗时", f"{info['wall_seconds']:.1f} 秒", True)
        if rows:
            tk.Frame(body, bg=FAINT, height=1).pack(fill="x", pady=p(9))
            for k, label in (
                ("brief", "术语分析"),
                ("body", "正文翻译"),
                ("repair", "局部补译"),
                ("review", "校对"),
            ):
                selected = [r for r in rows if r.get("stage") == k]
                if not selected:
                    continue
                amount = [r.get("total_tokens") for r in selected]
                amount = total(None if None in amount else sum(amount))
                pair(
                    body,
                    label + f"  × {len(selected)}",
                    amount + " token   ·   " + f"{sum(r['seconds'] for r in selected):.1f} 秒",
                )
        if info.get("unreported"):
            text(body, msg, 12, RED).pack(anchor="w", pady=p(5))
        pair(
            body, "本地复用", f"{info.get('row_hits',0)} 个正文块  ·  {info.get('cache_hits',0)} 个请求"
        )
        text(
            body,
            "缓存与推理分别包含在输入、输出中。扣除缓存后的数字仅供参考，不能据此换算账户额度。",
            12,
            MUTED,
        ).pack(anchor="w", pady=(p(9), 0))
    else:
        text(body, msg, 14, INK).pack(anchor="w")
    Action(body, ui, "关闭", dlg.destroy, kind="line", width=80).pack(anchor="e", pady=(p(14), 0))
    dlg.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - dlg.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - dlg.winfo_reqheight()) // 2
    dlg.geometry(f"+{max(0,x)}+{max(0,y)}")
    dlg.grab_set()
    dlg.focus_set()
    return dlg
