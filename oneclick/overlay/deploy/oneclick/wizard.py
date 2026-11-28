"""Vietnamese desktop installer: users enter fields, never edit code/configuration."""
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
import engine

GUIDE='https://github.com/reapertalkative1-create/assssss/blob/main/HUONG_DAN_1_CLICK.md'

class Wizard:
    def __init__(self, root, mode):
        self.root=root;self.mode=mode;self.events=queue.Queue();self.running=False;self.fields={}
        root.title('DEVYN — Cài đặt tự động '+('Windows' if mode=='windows' else 'VPS Ubuntu'))
        root.geometry(f'850x{min(820, max(680, root.winfo_screenheight()-90))}');root.minsize(760,680)
        outer=ttk.Frame(root,padding=18);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Cài toàn bộ DEVYN '+('trên Windows' if mode=='windows' else 'lên VPS'),
                  font=('Segoe UI',18,'bold')).pack(anchor='w')
        hint=('Tự cài Python, PostgreSQL riêng, API, worker và Tunnel. Lần đầu tải khoảng 500 MB.'
              if mode=='windows' else 'Nhập thông tin SSH. Bộ cài tự cài PostgreSQL, API, HTTPS và worker 24/7 trên VPS.')
        ttk.Label(outer,text=hint,wraplength=780).pack(anchor='w',pady=(6,12))
        form=ttk.Frame(outer);form.pack(fill='x');form.columnconfigure(1,weight=1)
        definitions=[('dashboard','Địa chỉ dashboard Cloudflare Pages','https://TEN-PROJECT.pages.dev',False),
            ('api','Tên miền API (HTTPS)','https://api.example.com',False),
            ('username','Tên admin DEVYN','admin',False),('password','Mật khẩu admin (ít nhất 12 ký tự)','',True),
            ('confirmation','Nhập lại mật khẩu admin','',True)]
        if mode=='windows': definitions += [('token','Cloudflare Tunnel token','',True)]
        else: definitions = [('host','IP / hostname VPS','',False),('ssh_port','Cổng SSH','22',False),
            ('ssh_user','SSH user','root',False),('ssh_password','Mật khẩu SSH','',True),
            ('sudo_password','Mật khẩu sudo (để trống nếu giống SSH)','',True),('email','Email nhận chứng chỉ HTTPS','',False)] + definitions
        for n,(name,label,default,secret) in enumerate(definitions):
            ttk.Label(form,text=label).grid(row=n,column=0,sticky='w',padx=(0,12),pady=3)
            value=tk.StringVar(value=default);self.fields[name]=value
            ttk.Entry(form,textvariable=value,show='●' if secret else '').grid(row=n,column=1,sticky='ew',pady=3)
        if mode=='windows' and engine.base.CONFIG.exists():
            try:
                cfg=engine.base.read_config()
                self.fields['dashboard'].set(cfg['dashboard_url']);self.fields['api'].set(cfg['api_public_origin'])
            except Exception: pass
        notice=('Tunnel cần trỏ tới HTTP 127.0.0.1:8787. Chưa có Pages/Tunnel? Bấm Hướng dẫn Cloudflare.'
                if mode=='windows' else 'VPS cần Ubuntu 24.04. DNS tên miền API phải trỏ tới VPS; mở cổng 80/443 ở nhà cung cấp.')
        ttk.Label(outer,text=notice,wraplength=780).pack(anchor='w',pady=(10,7))
        ttk.Label(outer,text='Cập nhật bản cũ: nhập đúng admin/mật khẩu hiện tại. Hãy dừng tool và sao lưu dữ liệu trước.',
                  wraplength=780).pack(anchor='w')
        buttons=ttk.Frame(outer);buttons.pack(fill='x',pady=10)
        self.install=ttk.Button(buttons,text='CÀI ĐẶT TỰ ĐỘNG',command=self.start);self.install.pack(side='left')
        ttk.Button(buttons,text='Hướng dẫn Cloudflare',command=lambda:webbrowser.open(GUIDE)).pack(side='left',padx=8)
        self.open_web=ttk.Button(buttons,text='Mở dashboard',command=self.open_dashboard);self.open_web.pack(side='left')
        self.bar=ttk.Progressbar(outer,mode='indeterminate');self.bar.pack(fill='x')
        self.status=tk.StringVar(value='Điền thông tin rồi bấm CÀI ĐẶT TỰ ĐỘNG. Không cần sửa code.')
        ttk.Label(outer,textvariable=self.status,wraplength=780).pack(anchor='w',pady=6)
        self.log=tk.Text(outer,height=14,wrap='word',font=('Consolas',9));self.log.pack(fill='both',expand=True)
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(100,self.poll)

    def open_dashboard(self):
        try:webbrowser.open(engine.base.origin(self.fields['dashboard'].get()))
        except ValueError as exc:messagebox.showerror('Địa chỉ chưa hợp lệ',str(exc))

    def start(self):
        if self.running:return
        try: values=engine.validate({k:v.get() for k,v in self.fields.items()},self.mode)
        except (ValueError,KeyError) as exc:messagebox.showerror('Kiểm tra thông tin',str(exc));return
        if 'example.com' in values['api'] or 'TEN-PROJECT' in values['dashboard']:
            messagebox.showerror('Chưa nhập địa chỉ thật','Hãy thay các địa chỉ ví dụ bằng tên miền và dashboard của bạn.');return
        self.running=True;self.install.configure(state='disabled');self.bar.start(15)
        self.log.delete('1.0','end')
        self.status.set('Đang cài. Hãy giữ cửa sổ này mở và kết nối Internet.')
        threading.Thread(target=self.worker,args=(values,),daemon=True).start()

    def worker(self,values):
        secrets=[values.get(k,'') for k in ('password','confirmation','token','ssh_password','sudo_password')]
        def progress(text):
            text=str(text)
            for value in secrets:
                if value:text=text.replace(value,'[ẩn]')
            self.events.put(('log',text))
        def confirm_host(host,key):
            event=threading.Event();answer=[]
            self.events.put(('host',(host,key,event,answer)));event.wait()
            return bool(answer and answer[0])
        try:
            result=engine.install_windows(values,progress) if self.mode=='windows' else engine.install_vps(values,progress,confirm_host)
            self.events.put(('done',result))
        except Exception as exc:
            text=str(exc)
            for value in secrets:
                if value:text=text.replace(value,'[ẩn]')
            self.events.put(('error',text))
        finally:
            values.clear()

    def poll(self):
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=='log':self.log.insert('end',value+'\n');self.log.see('end')
                elif kind=='host':
                    host,key,event,answer=value
                    answer.append(messagebox.askyesno('Xác nhận máy chủ SSH',
                        f'Kết nối lần đầu tới {host}.\nFingerprint: {key}\n\nĐối chiếu fingerprint trong bảng quản lý VPS. Bạn xác nhận đúng máy chủ này?',default='no'))
                    event.set()
                else:
                    self.running=False;self.install.configure(state='normal');self.bar.stop()
                    for key in ('password','confirmation','token','ssh_password','sudo_password'):
                        if key in self.fields:self.fields[key].set('')
                    if kind=='done':
                        self.status.set('Đã cài xong. Mở dashboard, đăng nhập và nhập tài khoản Telegram cần dùng.')
                        messagebox.showinfo('Đã cài xong','Admin và worker đã được tạo tự động. Mở dashboard để quản lý.');webbrowser.open(value)
                    else:
                        self.status.set('Chưa cài xong. Đọc lỗi bên dưới; sửa thông tin rồi có thể chạy lại.')
                        self.log.insert('end','\nLỖI: '+value+'\n');self.log.see('end');messagebox.showerror('Chưa cài xong',value)
        except queue.Empty:pass
        self.root.after(100,self.poll)

    def close(self):
        if self.running:
            messagebox.showinfo('Đang cài đặt','Hãy chờ hoàn tất. Đóng lúc này có thể làm quá trình cài bị gián đoạn.');return
        self.root.destroy()

if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'windows'
    if mode not in {'windows','vps'}:raise SystemExit('Invalid mode')
    root=tk.Tk();Wizard(root,mode);root.mainloop()
