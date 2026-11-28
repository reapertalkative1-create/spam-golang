"""Closing this window never stops the independently running backend."""
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk,messagebox
import webbrowser
import background as bg


class Panel:
    def __init__(self,root):
        self.root=root;self.queue=queue.Queue();self.busy=False;self.polling=False
        root.title('DEVYN — Điều khiển backend');root.geometry('620x340');root.minsize(580,320)
        body=ttk.Frame(root,padding=22);body.pack(fill='both',expand=True)
        ttk.Label(body,text='DEVYN chạy nền',font=('Segoe UI',19,'bold')).pack(anchor='w')
        self.label=tk.StringVar(value='Đang kiểm tra trạng thái…')
        ttk.Label(body,textvariable=self.label,font=('Segoe UI',11),wraplength=550).pack(anchor='w',pady=14)
        ttk.Label(body,text='Đóng cửa sổ này vẫn chạy. Muốn dừng toàn bộ, bấm Dừng backend.\nGiữ máy bật, có Internet và không Sleep.',wraplength=550).pack(anchor='w')
        buttons=ttk.Frame(body);buttons.pack(fill='x',pady=18)
        self.start_button=ttk.Button(buttons,text='Chạy nền',command=lambda:self.action(lambda:bg.start(True)))
        self.start_button.pack(side='left')
        self.stop_button=ttk.Button(buttons,text='Dừng backend',command=lambda:self.action(bg.stop))
        self.stop_button.pack(side='left',padx=8)
        ttk.Button(buttons,text='Mở dashboard',command=self.dashboard).pack(side='left')
        ttk.Button(buttons,text='Mở logs',command=self.logs).pack(side='left',padx=8)
        self.autostart=tk.BooleanVar(value=bg.read_json(bg.base.STATE/'background-settings.json').get('autostart',True))
        self.auto_button=ttk.Checkbutton(body,text='Tự chạy khi đăng nhập Windows',variable=self.autostart,command=self.change_autostart)
        self.auto_button.pack(anchor='w')
        ttk.Label(body,text='Khóa màn hình vẫn chạy. Tắt máy, đăng xuất hoặc Sleep sẽ gián đoạn backend.',wraplength=550).pack(anchor='w',pady=10)
        root.protocol('WM_DELETE_WINDOW',root.destroy)
        root.after(100,self.poll)
        self.refresh()

    def action(self,operation):
        if self.busy:return
        self.busy=True;self.label.set('Đang xử lý…')
        for button in (self.start_button,self.stop_button,self.auto_button):button.configure(state='disabled')
        def run():
            try:operation();self.queue.put(('done',None))
            except Exception as exc:self.queue.put(('error',str(exc)))
        threading.Thread(target=run,daemon=False).start()

    def change_autostart(self):
        enabled=self.autostart.get()
        self.action(lambda:bg.install_shortcuts(enabled))

    def refresh(self):
        if not self.polling:
            self.polling=True
            def read():
                try:self.queue.put(('status',bg.status()))
                except Exception:self.queue.put(('status',{'running':False,'ready':False}))
            threading.Thread(target=read,daemon=True).start()
        self.root.after(2000,self.refresh)

    def poll(self):
        try:
            while True:
                kind,value=self.queue.get_nowait()
                if kind=='status':
                    self.polling=False
                    if not self.busy:
                        text=('Đang chạy nền — API sẵn sàng.' if value['ready'] else
                              'Backend đang khởi động / kết nối lại. Xem logs nếu chờ lâu.' if value['running'] else
                              'Backend đã dừng. Bấm Chạy nền để mở lại.')
                        self.label.set(text)
                else:
                    self.busy=False
                    for button in (self.start_button,self.stop_button,self.auto_button):button.configure(state='normal')
                    if kind=='error':
                        self.autostart.set(bg.read_json(bg.base.STATE/'background-settings.json').get('autostart',True))
                        self.label.set(value);messagebox.showerror('DEVYN',value)
        except queue.Empty:pass
        self.root.after(150,self.poll)

    def dashboard(self):
        try:webbrowser.open(bg.base.read_config()['dashboard_url'])
        except Exception as exc:messagebox.showerror('DEVYN',str(exc))

    def logs(self):
        folder=bg.base.STATE/'logs';folder.mkdir(exist_ok=True)
        os.startfile(folder)


if __name__=='__main__':
    root=tk.Tk();panel=Panel(root)
    if '--stop' in sys.argv:root.after(100,lambda:panel.action(bg.stop))
    root.mainloop()
