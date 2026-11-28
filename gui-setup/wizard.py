"""Vietnamese setup for a fresh preview, using Windows as the installation console."""
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser
import uuid
from access import verify, WebPending

import engine
from windows_install import connect_remote, install as install_windows

LOCAL = 'http://localhost:8788'


def checked(values, vps, online, local_ready=False):
    out = dict(values)
    if not local_ready:
        password = out['password']
        if len(password) < 12 or len(password) > 128 or len(set(password)) < 5 or 'admin' in password.lower():
            raise ValueError('Đặt mật khẩu từ 12 đến 128 ký tự, có ít nhất 5 ký tự khác nhau và tránh dùng chữ admin.')
        if out.pop('confirm') != password:
            raise ValueError('Hai mật khẩu chưa khớp. Hãy nhập lại.')
    if online or vps:
        url = engine.base.origin(out['dashboard'].replace('\u200b', ''))
        if not re.fullmatch(r'https://(?:[a-zA-Z0-9-]+\.)+[a-zA-Z0-9-]+',url):
            raise ValueError('Nhập địa chỉ web HTTPS của bạn, ví dụ https://devyn.tenmien.vn.')
        token = out['token'].strip()
        if not re.fullmatch(r'[A-Za-z0-9+/=_-]{20,8192}', token):
            raise ValueError('Dán riêng mã kết nối Cloudflare Tunnel, không dán cả câu lệnh.')
        out.update(api=url, dashboard=url, token=token)
    else:
        out.update(dashboard='', token='')
    if vps:
        if not re.fullmatch(r'[a-zA-Z0-9.:-]+',out['host']) or not re.fullmatch(r'[a-z_][a-z0-9_-]*',out['ssh_user']):
            raise ValueError('Kiểm tra địa chỉ VPS và tên đăng nhập SSH.')
        if not out['ssh_port'].isdigit() or not 0 < int(out['ssh_port']) <= 65535 or not out['ssh_password']:
            raise ValueError('Cần cổng SSH hợp lệ và mật khẩu VPS.')
        out['ssh_port'] = int(out['ssh_port'])
    return out


class Wizard:
    def __init__(self, root, vps):
        self.root, self.vps, self.running = root, vps, False
        self.result = None
        self.pending = None
        self.local_ready = not vps and (engine.base.STATE/'installed').is_file()
        self.diagnostic = ''
        self.events, self.fields = queue.Queue(), {}
        root.title('Cài đặt DEVYN GO')
        root.columnconfigure(0,weight=1)
        pane = ttk.Frame(root,padding=18)
        pane.grid(sticky='nsew')
        pane.columnconfigure(0,weight=1)
        title = 'Cài trên VPS Ubuntu' if vps else 'Cài trên máy Windows này'
        ttk.Label(pane,text=title,font=('Segoe UI',16,'bold')).grid(row=0,sticky='w')
        ttk.Label(pane,text='Bản thử nghiệm dùng thư mục và dữ liệu riêng. Tên đăng nhập dashboard là admin.',
                  wraplength=500).grid(row=1,sticky='w',pady=(3,10))
        def section(row):
            box = ttk.Frame(pane)
            box.grid(row=row,sticky='ew')
            box.columnconfigure(1,weight=1)
            return box
        def field(frame,key,label,default='',secret=False):
            row = frame.grid_size()[1]
            ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w',padx=(0,12),pady=3)
            var = tk.StringVar(value=default)
            ttk.Entry(frame,textvariable=var,show='●' if secret else '',width=31).grid(row=row,column=1,sticky='ew')
            self.fields[key] = var
        common = section(2)
        self.common = common
        field(common,'password','Mật khẩu dashboard',secret=True)
        field(common,'confirm','Nhập lại mật khẩu',secret=True)
        ttk.Label(common,text='Ít nhất 12 ký tự. Nếu thử cài lại, dùng mật khẩu lần đầu.',foreground='#555').grid(columnspan=2,sticky='w')
        if vps:
            ssh=section(3)
            field(ssh,'host','Địa chỉ VPS')
            field(ssh,'ssh_user','Tên đăng nhập VPS','root')
            field(ssh,'ssh_password','Mật khẩu VPS',secret=True)
            field(ssh,'ssh_port','Cổng SSH','22')
            field(ssh,'sudo_password','Mật khẩu sudo (nếu khác)',secret=True)
        self.online = tk.BooleanVar(value=vps or self.local_ready)
        self.web = section(5)
        field(self.web,'dashboard','Địa chỉ web HTTPS')
        field(self.web,'token','Mã Cloudflare Tunnel',secret=True)
        ttk.Label(self.web,text='Điền đúng tên miền đã gán cho Tunnel. Nếu dùng tên miền gốc, để trống Subdomain trên Cloudflare. Dịch vụ đích là http://127.0.0.1:8788.',
                  wraplength=500).grid(columnspan=2,sticky='w',pady=5)
        if not vps:
            ttk.Checkbutton(pane,text='Dùng cả trên điện thoại qua Cloudflare',variable=self.online,
                            command=lambda:self.web.grid() if self.online.get() else self.web.grid_remove()).grid(row=4,sticky='w',pady=6)
            if not self.online.get():
                self.web.grid_remove()
        self.status = tk.StringVar(value='Điền thông tin rồi bấm Cài đặt.')
        ttk.Label(pane,textvariable=self.status,wraplength=510).grid(row=6,pady=(12,4),sticky='w')
        self.bar = ttk.Progressbar(pane,mode='indeterminate')
        self.bar.grid(row=7,sticky='ew')
        actions=section(8)
        self.button=ttk.Button(actions,text='Cài đặt',command=self.start)
        self.button.pack(side='right',pady=10)
        self.open=ttk.Button(actions,text='Mở dashboard',command=lambda:webbrowser.open(self.result),state='disabled')
        self.open.pack(side='right',padx=8)
        self.copy=ttk.Button(actions,text='Sao chép lỗi',command=self.copy_error)
        if not vps:
            self.panel=ttk.Button(actions,text='Bảng điều khiển',command=self.open_panel)
        if self.local_ready:
            self.local_installed()
            config = engine.base.read_config()
            if config.get('remote'):
                self.fields['dashboard'].set(config['dashboard_url'])
            self.status.set('Đã cài trên PC. Bạn có thể mở dashboard hoặc kết nối điện thoại.')
            self.button.configure(text='Kết nối')
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(150,self.poll)

    def local_installed(self):
        self.local_ready = True
        self.result = LOCAL
        self.common.grid_remove()
        for key in ('password','confirm'):
            self.fields[key].set('')
        self.open.configure(text='Mở trên máy này',state='normal')
        self.panel.pack(side='right')

    def open_panel(self):
        script = engine.base.STATE/'application/deploy/oneclick/control_panel.py'
        subprocess.Popen([str(engine.base.python_exe().with_name('pythonw.exe')),str(script)])

    def copy_error(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.diagnostic)

    def close(self):
        if self.running:
            messagebox.showinfo('Đang cài đặt','Vui lòng giữ cửa sổ này mở tới khi cài xong.')
        else:
            self.root.destroy()

    def start(self):
        if self.running:
            return
        if self.pending:
            self.running=True
            self.button.configure(state='disabled')
            self.bar.start(15)
            def retry():
                try:
                    verify(*self.pending)
                    self.events.put(('ok',self.pending[0]))
                except WebPending:
                    self.events.put(('pending',self.pending))
            threading.Thread(target=retry,daemon=True).start()
            return
        try:
            values=checked({k:v.get().strip() if k not in ('password','confirm','ssh_password','sudo_password') else v.get()
                            for k,v in self.fields.items()},self.vps,self.online.get(),self.local_ready)
        except ValueError as exc:
            messagebox.showerror('Kiểm tra thông tin', str(exc))
            return
        self.running=True
        local_ready = self.local_ready
        self.copy.pack_forget()
        self.button.configure(state='disabled')
        self.bar.start(15)
        def progress(text):
            # Package manager output stays out of the UI. Credentials never enter the progress log.
            if text.startswith(('Đang ','1/4','2/4','3/4','4/4','Kiem tra API','Dang cai thu vien','Worker da ket noi')):
                self.events.put(('status', text))
        def confirm(host,key):
            done=threading.Event()
            answer=[]
            self.events.put(('confirm',(host,key,done,answer)))
            done.wait()
            return answer[0]
        def work():
            values['install_id']=uuid.uuid4().hex
            installed = local_ready
            try:
                if self.vps:
                    result=engine.install_vps(values,progress,confirm,request_keys=('dashboard','password','token','install_id'))
                else:
                    if not installed:
                        install_windows(values,progress)
                        installed=True
                        self.events.put(('local',None))
                    result=LOCAL
                    if values['token']:
                        result=values['dashboard']
                        values['install_id']=connect_remote(result,values['token'],progress)
                if values['token']:
                    self.events.put(('status','Đang kiểm tra địa chỉ web…'))
                    verify(result, values['install_id'])
                self.events.put(('ok',result))
            except WebPending as exc:
                if installed:
                    self.events.put(('web_issue',str(exc)))
                else:
                    self.events.put(('pending',(values['dashboard'],values['install_id'])))
            except Exception as exc:
                message=str(exc)
                for key in ('token','password','ssh_password','sudo_password'):
                    value=values.get(key)
                    if value:
                        message=message.replace(value,'[ẩn]')
                self.events.put(('web_issue' if installed else 'error',message))
        threading.Thread(target=work,daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, value=self.events.get_nowait()
                if kind=='confirm':
                    host,key,done,answer=value
                    answer.append(messagebox.askyesno('Xác nhận VPS',f'Đối chiếu mã nhận dạng này với nhà cung cấp VPS trước khi kết nối.\n\n{host}\n{key}',default='no'))
                    done.set()
                elif kind=='status':
                    self.status.set(value)
                elif kind=='local':
                    self.local_installed()
                else:
                    self.running=False
                    self.bar.stop()
                    if kind=='pending':
                        self.pending=value
                        self.status.set('Đã cài API và worker. Kiểm tra đích Tunnel 127.0.0.1:8788 và cấu hình Pages, rồi bấm Kiểm tra lại.')
                        self.button.configure(text='Kiểm tra lại',state='normal')
                        if not self.vps:
                            self.result=LOCAL
                            self.open.configure(text='Mở trên máy này',state='normal')
                    elif kind=='ok':
                        self.pending=None
                        self.result=value
                        self.status.set('Đã sẵn sàng. Đăng nhập bằng admin và mật khẩu dashboard của bạn.')
                        for key in self.fields:
                            if 'password' in key or key in ('token','confirm'):
                                self.fields[key].set('')
                        self.open.configure(text='Mở dashboard',state='normal')
                        if self.local_ready:
                            self.button.configure(text='Kết nối',state='normal')
                        webbrowser.open(value)
                    else:
                        web_issue = kind=='web_issue'
                        self.diagnostic = value
                        self.copy.pack(side='left',padx=3)
                        self.status.set(('Đã cài trên PC. ' if web_issue else '') + value)
                        self.button.configure(text='Kết nối lại' if web_issue else 'Thử lại',state='normal')
                        if web_issue:
                            self.result=LOCAL
                            self.open.configure(text='Mở trên máy này',state='normal')
                        else:
                            messagebox.showerror('DEVYN GO',value)
        except queue.Empty:
            pass
        self.root.after(150,self.poll)


if __name__=='__main__':
    root=tk.Tk()
    Wizard(root,sys.argv[1]=='vps')
    root.mainloop()
