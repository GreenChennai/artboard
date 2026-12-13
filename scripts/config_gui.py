"""Artboard 快速设置。--locate 输出配置位置，不启动界面。"""
import json
import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

if not getattr(sys, 'frozen', False):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _config as c
from _runtime import discover


class App(tk.Tk):
    def __init__(self, path=None):
        super().__init__()
        self.title('Artboard 2.2 · 快速设置')
        self.minsize(680, 334)
        self.path = path or c.CONFIG_PATH
        self.old = c.read_config(self.path)
        self.vars, self.initial, self.notes = {}, {}, {}
        self.clear = set()
        main = ttk.Frame(self, padding=16)
        main.pack(fill='both', expand=True)
        ttk.Label(main, text='工作环境', font=('Microsoft YaHei UI', 14, 'bold')).pack(anchor='w')
        ttk.Label(main, text=str(self.path), foreground='#51645c', wraplength=650).pack(anchor='w', pady=(2, 12))
        core = ttk.Frame(main)
        core.pack(fill='x')
        self.more = ttk.Frame(main)
        for frame in (core, self.more):
            frame.columnconfigure(1, weight=1)
        for i, (key, (name, kind)) in enumerate(c.FIELDS.items()):
            frame = core if i < 4 else self.more
            row = i if i < 4 else i - 4
            ttk.Label(frame, text=name, width=17).grid(row=row, column=0, sticky='w', pady=3)
            v = self.old.get(key, c.DEFAULTS.get(key, ''))
            if kind == 'secret':
                v = ''
            var = tk.BooleanVar(value=v) if kind == 'bool' else tk.StringVar(value=v)
            self.vars[key] = var
            self.initial[key] = var.get()
            if kind == 'bool':
                w = ttk.Checkbutton(frame, variable=var)
            elif kind == 'mode':
                w = ttk.Combobox(frame, textvariable=var, values=['auto', 'local'], state='readonly')
            else:
                w = ttk.Entry(frame, textvariable=var, width=43, show='*' if kind == 'secret' else '')
            w.grid(row=row, column=1, sticky='ew', pady=2)
            note = ttk.Label(frame, width=14, foreground='#137454')
            note.grid(row=row, column=2, padx=6)
            self.notes[key] = note
            if kind in ('dir', 'file'):
                pick = filedialog.askdirectory if kind == 'dir' else filedialog.askopenfilename
                ttk.Button(frame, text='选择', width=7, command=lambda v=var, f=pick: v.set(f() or v.get())).grid(row=row, column=3)
            if kind == 'secret':
                note.configure(text='已配置' if self.old.get(key) else '可选')
                ttk.Button(frame, text='清除', width=7, command=lambda k=key: self.erase(k)).grid(row=row, column=3)
            var.trace_add('write', self.preview)
        self.bar = ttk.Frame(main)
        self.bar.pack(fill='x', pady=12)
        for label, fn in [('重新检测', self.detect), ('粘贴配置', self.paste), ('高级设置', self.toggle)]:
            ttk.Button(self.bar, text=label, command=fn).pack(side='left', padx=(0, 6))
        ttk.Button(self.bar, text='保存', command=self.save).pack(side='right')
        self.status = ttk.Label(main, wraplength=650)
        self.status.pack(anchor='w')
        self.detect()

    def toggle(self):
        if self.more.winfo_manager():
            self.more.pack_forget()
        else:
            self.more.pack(before=self.bar, fill='x', pady=(8, 0))

    def detect(self):
        for k, item in discover(self.old).items():
            if self.vars[k].get() == self.initial[k] and item['source'] == 'auto':
                self.vars[k].set(item['path'])
            label = {'auto': '自动识别', 'config': '本地设置', 'env': '环境覆盖'}[item['source']]
            self.notes[k].configure(text=label if item['available'] else '未检测到')
        self.preview()

    def erase(self, key):
        self.clear.add(key)
        self.vars[key].set('')
        self.notes[key].configure(text='待清除')

    def changes(self):
        return {k: v.get() for k, v in self.vars.items() if v.get() != self.initial[k] or k in self.clear}

    def preview(self, *_):
        self.status.configure(text='待保存：' + ('、'.join(c.FIELDS[k][0] for k in self.changes()) or '无变更'))

    def paste(self, text=None):
        try:
            for k, v in c.parse_updates(self.clipboard_get() if text is None else text).items():
                self.clear.discard(k)
                self.vars[k].set(v)
        except (tk.TclError, ValueError) as e:
            self.status.configure(text=str(e) if type(e) is ValueError else '剪贴板中没有有效配置')

    def save(self):
        try:
            changes = c.parse_updates(json.dumps(self.changes()))
            for k in self.clear:
                if not self.vars[k].get():
                    changes[k] = ''
            if changes:
                c.write_config(changes, self.path)
            self.old = c.read_config(self.path)
            self.clear.clear()
            for k, v in self.vars.items():
                if c.FIELDS[k][1] == 'secret':
                    v.set('')
                    self.notes[k].configure(text='已配置' if self.old.get(k) else '可选')
                self.initial[k] = v.get()
            self.status.configure(text=f'已保存 {len(changes)} 项')
        except (OSError, ValueError) as e:
            self.status.configure(text=str(e) if type(e) is ValueError else '未保存，请检查文件格式或写入权限')


if __name__ == '__main__':
    if set(sys.argv[1:]) & {'--locate', '-h', '--help'}:
        if sys.stdout:
            print('config.json =', c.CONFIG_PATH)
        raise SystemExit(0 if c.SKILL_DIR else 1)
    try:
        if not c.SKILL_DIR:
            raise ValueError('未找到技能目录')
        App().mainloop()
    except (ValueError, OSError, tk.TclError):
        messagebox.showerror('未打开设置', '请核对技能位置及 config.json 格式。原文件未修改。')
        raise SystemExit(1)
