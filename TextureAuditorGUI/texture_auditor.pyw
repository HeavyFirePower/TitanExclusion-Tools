import csv
import locale
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import audit

T = {
    "title": ("TitanExclusion · Source Texture Audit", "TitanExclusion · 源图入库质检"),
    "choose": ("Choose folder…", "选择文件夹…"), "recursive": ("Include subfolders", "递归扫描子目录"),
    "include_legacy": ("Include Legacy", "包含 Legacy"),
    "start": ("Start audit", "开始质检"), "export": ("Export CSV report…", "导出 CSV 报告…"),
    "open": ("Open containing folder", "打开所在文件夹"), "status": ("Status", "状态"),
    "name": ("File name", "文件名"), "size": ("Dimensions / bits per channel", "尺寸 / 每通道位深"),
    "details": ("Findings and suggested fixes", "问题描述与修复建议"), "path": ("Full path", "完整路径"),
    "counts": ("Scanned  {0}      Passed  {1}      Warnings  {2}      Failed  {3}", "扫描总数  {0}      通过  {1}      警告  {2}      违规  {3}"),
    "warn": ("WARN", "警告"),
    "albedo": ("[Rule 26] Albedo range · dark {0} | bright dielectric {1} ({2})", "[Rule 26] 反照率范围 · 死黑 {0} | 非金属过曝 {1}（{2}）"),
    "no_mask": ("No ORM: all visible pixels tested.", "无同名 ORM，按全部可见像素计算。"),
    "no_dielectric": ("N/A (all metallic)", "不适用（全部为金属）"),
    "transparent": ("[Rule 26] Fully transparent; no eligible pixels.", "[Rule 26] 全透明，无可测像素。"),
    "pixel_read": ("[Rule 26] No reliable measurement. Check BC/ORM readability, format and duplicate ORM files.", "[Rule 26] 未获得可靠读数。请检查底色与 ORM 的可读性、格式及是否有多个同名 ORM。"),
    "pass": ("PASS", "通过"), "fail": ("FAIL", "违规"), "clean": ("Meets source-image rules.", "符合源图入库规范。"),
    "format": ("Use T_AssetName_PartOrVariant_Channel. Write words in PascalCase and variants with two digits.",
               "使用 T_主体名_部件或变体_通道，英文词组用 PascalCase，变体编号用两位数字。"),
    "prefix": ("Use the T_ texture prefix.", "贴图须使用 T_ 前缀。"),
    "abbreviation": ("Replace mixed abbreviations ({abbr}) with their full words.", "请将混排缩写（{abbr}）改为完整英文单词。"),
    "suffix": ("Use a supported channel suffix: {suffixes}.", "请改用合法通道后缀：{suffixes}。"),
    "height": ("POM height maps are disabled. Exclude unused _H textures from submission; keep source archives separately.",
               "项目禁用 POM 高度图。请将未使用的 _H 贴图移出提交集，原始素材可单独归档。"),
    "directory": ("Move the file out of the forbidden Meshes/ directory.", "请将文件移出违规的 Meshes/ 子目录。"),
    "pot": ("Resize each dimension to a power of two.", "请将宽、高分别调整为 2 的幂次。"),
    "depth": ("Use at least {minimum} bits per channel.", "请使用每通道至少 {minimum} 位的源图。"),
    "normal": ("Accepted. For in-house normal maps, export at {normal_bits} bits per channel.",
               "位深合规。自产法线建议导出为每通道 {normal_bits} 位。"),
    "header": ("Cannot read image metadata. Check the file type, header and read permissions.",
               "无法读取图像元数据。请检查真实文件格式、文件头与读取权限。"),
    "unsupported": ("Header reader unavailable for this format. Provide a supported source for verification.",
                    "暂不支持读取此格式的文件头，请提供支持的源图格式以供核验。"),
    "folder": ("Choose an existing, readable folder.", "请选择存在且可读的目录。"),
    "scanning": ("Scanning…", "扫描中…"), "ready": ("Ready", "就绪"),
    "finished": ("Scan complete", "扫描完成"), "incomplete": ("Incomplete scan · access or read error", "扫描未完成 · 存在访问或读取错误"),
    "empty": ("Scan complete · No source images found", "扫描完成 · 未找到源图"),
    "select": ("Select a result first.", "请先选择一条结果。"), "report": ("CSV report", "CSV 报告"),
    "written": ("Report saved", "报告已保存"), "access": ("Scan error", "扫描异常"),
}

class Auditor:
    def __init__(self, root):
        self.root = root
        root.geometry("1080x590")
        root.minsize(760, 380)
        system_locale = (locale.getlocale()[0] or "").lower()
        self.zh = system_locale.startswith(("zh", "chinese"))
        self.results, self.errors = [], []
        self.passed = self.warned = 0
        self.state, self.busy = "ready", False
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.path = tk.StringVar()
        self.recursive = tk.BooleanVar(value=True)
        self.include_legacy = tk.BooleanVar(value=False)
        self.widgets = {}
        frame = ttk.Frame(root, padding=10)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        location = ttk.Frame(frame)
        location.grid(row=0, column=0, sticky="ew")
        location.columnconfigure(0, weight=1)
        self.entry = ttk.Entry(location, textvariable=self.path)
        self.entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.widgets["choose"] = ttk.Button(location, command=self.choose)
        self.widgets["choose"].grid(row=0, column=1)
        self.languages = ttk.Combobox(location, values=("English", "简体中文"), state="readonly", width=10)
        self.languages.grid(row=0, column=2, padx=(10,0))
        self.languages.current(int(self.zh))
        self.languages.bind("<<ComboboxSelected>>", lambda _: self.set_language(self.languages.current() == 1))
        toolbar = ttk.Frame(frame)
        toolbar.grid(row=1, column=0, sticky="ew", pady=8)
        self.widgets["recursive"] = ttk.Checkbutton(toolbar, variable=self.recursive)
        self.widgets["include_legacy"] = ttk.Checkbutton(toolbar, variable=self.include_legacy)
        for key, fn in (("start", self.start), ("export", self.export), ("open", self.open_folder)):
            self.widgets[key] = ttk.Button(toolbar, command=fn)
        for key in ("recursive", "include_legacy", "start", "export", "open"):
            self.widgets[key].pack(side="left", padx=(0,6))
        info = ttk.Frame(frame)
        info.grid(row=2, column=0, sticky="ew", pady=(0,7))
        self.counter, self.progress = ttk.Label(info), ttk.Label(info)
        self.counter.pack(side="left")
        self.progress.pack(side="right")
        table = ttk.Frame(frame)
        table.grid(row=3, column=0, sticky="nsew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        self.cols = ("status", "name", "size", "details", "path")
        self.tree = ttk.Treeview(table, show="headings", selectmode="browse", columns=self.cols)
        for col, width in zip(self.cols, (76, 236, 194, 520, 290)):
            self.tree.column(col, width=width, stretch=col in ("details","path"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sy = ttk.Scrollbar(table, command=self.tree.yview)
        sx = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.tree.tag_configure("warn", foreground="#936100")
        self.tree.tag_configure("fail", foreground="#a22c24")
        self.tree.tag_configure("pass", foreground="#22703a")
        self.tree.bind("<Double-1>", lambda _: self.open_folder())
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.detail_text())
        self.detail = ttk.Label(frame, wraplength=900, justify="left")
        self.detail.grid(row=4, column=0, sticky="ew", pady=(7,0))
        self.set_language(self.zh)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def t(self, key):
        return T[key][int(self.zh)]

    def set_language(self, zh):
        self.zh = zh
        self.languages.current(int(zh))
        self.root.title(self.t("title"))
        for key, widget in self.widgets.items():
            widget.config(text=self.t(key))
        for key in self.cols:
            self.tree.heading(key, text=self.t(key))
        for i, result in enumerate(self.results):
            self.tree.item(str(i), values=self.values(result))
        self.refresh()
        self.detail_text()

    def values(self, r):
        config = audit.te_rules.TEXTURES
        params = dict(abbr=", ".join(audit.te_rules.NAMING["abbreviation_replacements"]),
                      suffixes=", ".join(config["suffixes"]), minimum=config["minimum_channel_bits"],
                      normal_bits=config["recommended_normal_bits"])
        issues = " ".join(self.t(key).format(**params) for key in r.errors + r.warnings + r.notes)
        if r.albedo:
            m=r.albedo
            def ratio(count,total):
                return f"{100*count/total:.6f}% ({count:,}/{total:,})"
            if m.visible:
                high=self.t("pixel_read") if m.mask_unreadable else (ratio(m.bright,m.dielectric) if m.dielectric else self.t("no_dielectric"))
                info=self.t("albedo").format(ratio(m.dark,m.visible),high,m.status.upper())
                if m.mask or not m.mask_unreadable:
                    info+="  "+(m.mask or self.t("no_mask"))
            else:
                info=self.t("transparent")
            issues=" ".join(filter(None,(info,issues)))
        issues=issues or self.t("clean")
        bits = "/".join(str(n) for n in dict.fromkeys(r.bits))
        size = f"{r.width} × {r.height} / {bits} bit" if r.width else "—"
        return self.t(r.status), r.path.name, size, issues, str(r.path)

    def detail_text(self):
        selected = self.tree.selection()
        self.detail.config(text=self.values(self.results[int(selected[0])])[3] if selected else "")

    def refresh(self):
        self.counter.config(text=self.t("counts").format(len(self.results), self.passed, self.warned, len(self.results)-self.passed-self.warned))
        self.progress.config(text=self.t(self.state))
        for w in (self.entry, *(self.widgets[k] for k in ("start","choose","recursive","include_legacy"))):
            w.state(["disabled"] if self.busy else ["!disabled"])
        self.widgets["export"].state(["disabled"] if self.busy or self.state == "ready" else ["!disabled"])

    def choose(self):
        folder = filedialog.askdirectory(parent=self.root, title=self.t("choose"))
        if folder:
            self.path.set(folder)

    def start(self):
        if self.busy:
            return
        folder = Path(self.path.get().strip()).expanduser()
        if not self.path.get().strip() or not folder.is_dir():
            messagebox.showwarning(self.t("title"), self.t("folder"), parent=self.root)
            return
        self.tree.delete(*self.tree.get_children())
        self.results.clear()
        self.errors.clear()
        self.passed, self.warned, self.state, self.busy = 0, 0, "scanning", True
        self.detail.config(text="")
        self.refresh()
        recursive = self.recursive.get()
        include_legacy = self.include_legacy.get()
        def worker():
            try:
                audit.scan(folder.absolute(), recursive, lambda r: self.events.put(("row", r)),
                           lambda e: self.events.put(("error", e)), self.stop.is_set, include_legacy=include_legacy)
            except Exception as exc:
                self.events.put(("error", str(exc)))
            finally:
                self.events.put(("end", None))
        threading.Thread(target=worker, daemon=True).start()
        self.root.after(15, self.poll)

    def poll(self):
        for _ in range(200):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "row":
                idx = len(self.results)
                self.results.append(value)
                self.passed += int(value.status=="pass")
                self.warned += int(value.status=="warn")
                self.tree.insert("", "end", iid=str(idx), values=self.values(value),
                                 tags=(value.status,))
            elif kind == "error":
                self.errors.append(value)
            else:
                self.busy = False
                self.state = "incomplete" if self.errors else "finished" if self.results else "empty"
                if self.errors:
                    messagebox.showwarning(self.t("incomplete"), "\n".join(self.errors[:5]), parent=self.root)
                break
        self.refresh()
        if self.busy:
            self.root.after(20, self.poll)

    def open_folder(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo(self.t("title"), self.t("select"), parent=self.root)
            return
        path = self.results[int(selected[0])].path.parent
        try:
            if os.name == "nt":
                os.startfile(path)
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        except OSError as exc:
            messagebox.showerror(self.t("title"), str(exc), parent=self.root)

    def write_report(self, destination):
        def cell(value):
            return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value
        with open(destination, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow([self.t(key) for key in self.cols])
            for r in self.results:
                writer.writerow([cell(value) for value in self.values(r)])
            for error in self.errors:
                writer.writerow((self.t("access"), "", "", cell(error), ""))

    def export(self):
        dest = filedialog.asksaveasfilename(parent=self.root, title=self.t("export"), defaultextension=".csv",
                     initialfile="TextureAudit.csv", filetypes=[(self.t("report"), "*.csv")])
        if dest:
            try:
                self.write_report(dest)
                messagebox.showinfo(self.t("written"), dest, parent=self.root)
            except OSError as exc:
                messagebox.showerror(self.t("title"), str(exc), parent=self.root)

    def close(self):
        self.stop.set()
        self.root.destroy()

if __name__ == "__main__":
    window = tk.Tk()
    Auditor(window)
    window.mainloop()
