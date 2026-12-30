import queue, threading
import tkinter as tk
from tkinter import filedialog, messagebox
from . import core
BG = "#f4f7fb"; ACC = "#3b82f6"

def run():
    root = tk.Tk(); root.title("小狗抠图 v1.0.1"); root.geometry("860x620"); root.configure(bg=BG)
    q = core.BatchQueue(); done_q = queue.Queue()
    tk.Label(root, text="小狗抠图", font=("", 18, "bold"), bg=BG).pack(anchor="w", padx=14, pady=8)
    tk.Label(root, text="导入图片或文件夹，批量抠成透明 PNG，或一键出白底商品方图。本地处理，不上传。",
             bg=BG, fg="#555").pack(anchor="w", padx=14)
    lst = tk.Listbox(root, height=13); lst.pack(fill="both", expand=True, padx=14, pady=6)
    row = tk.Frame(root, bg=BG); row.pack(fill="x", padx=14, pady=4)
    tk.Label(row, text="纯色容差", bg=BG).pack(side="left")
    tol = tk.Scale(row, from_=0, to=120, orient="horizontal", bg=BG); tol.set(32); tol.pack(side="left")
    white = tk.BooleanVar(); trim_v = tk.BooleanVar(value=True)
    square = tk.BooleanVar(); shadow_v = tk.BooleanVar(); overwrite_v = tk.BooleanVar()
    for text, var in [("换白底（否则透明）", white), ("自动裁剪主体", trim_v),
                      ("商品方图 1000×1000", square), ("柔和阴影", shadow_v),
                      ("覆盖已有输出", overwrite_v)]:
        tk.Checkbutton(row, text=text, variable=var, bg=BG).pack(side="left", padx=6)
    status = tk.Label(root, text="", bg=BG, fg="#555", wraplength=820, justify="left")
    status.pack(anchor="w", padx=14)
    buttons = []
    def refresh():
        lst.delete(0, "end")
        for i in q.items:
            extra = i.get("error") or i.get("warning") or ""
            lst.insert("end", f"[{i['status']}] {i['input']} {extra}")
    def add_files():
        before = len(q.items)
        for p in filedialog.askopenfilenames(filetypes=[("图片", "*.png *.jpg *.jpeg *.ppm *.pgm *.webp *.bmp")]):
            q.add(p)
        status.config(text=f"已导入 {len(q.items)-before} 张（重复自动去重），队列共 {len(q.items)} 张")
        refresh()
    def add_folder():
        d = filedialog.askdirectory()
        if d:
            n = q.add_folder(d, recursive=True)
            status.config(text=f"已导入 {n} 张（含子文件夹），队列共 {len(q.items)} 张"); refresh()
    def clear_queue():
        status.config(text=f"已清空队列 {q.clear()} 张"); refresh()
    def poll_done(out):
        try:
            done = done_q.get_nowait()
        except queue.Empty:
            status.config(text="处理中…（大图/方图在纯 Python 下需数秒，请稍候）")
            root.after(300, poll_done, out); return
        for b in buttons: b.config(state="normal")
        refresh()
        warned = sum(1 for i in q.items if i.get("warning"))
        status.config(text=f"完成 {done}/{len(q.items)} 张 -> {out}"
                           + (f"；{warned} 张有提示（见列表）" if warned else ""))
    def run_all():
        if not q.items: messagebox.showinfo("提示", "先导入图片"); return
        out = filedialog.askdirectory(title="选择输出文件夹")
        if not out: return
        for b in buttons: b.config(state="disabled")
        opts = dict(trim_flag=trim_v.get(), canvas=(1000, 1000) if square.get() else None,
                    shadow=shadow_v.get())
        bg = (255, 255, 255) if white.get() or square.get() else None
        def work():
            done_q.put(q.run(out, tol.get(), bg, overwrite=overwrite_v.get(), **opts))
        threading.Thread(target=work, daemon=True).start()
        root.after(300, poll_done, out)
    bar = tk.Frame(root, bg=BG); bar.pack(pady=8)
    for label, fn in [("导入图片", add_files), ("导入文件夹", add_folder),
                      ("清空队列", clear_queue), ("开始批量抠图", run_all)]:
        b = tk.Button(bar, text=label, command=fn, bg=ACC, fg="white", padx=12, pady=5)
        b.pack(side="left", padx=5); buttons.append(b)
    eng = ("rembg 已安装，将优先用 AI 模型" if core.detect_rembg()
           else "未装 rembg：将用纯色/渐变背景算法（适合纯色底；复杂照片请 pip install rembg[cpu]）")
    tk.Label(root, text=eng + "。无广告无会员无水印。", bg=BG, fg="#888").pack()
    root.mainloop()
