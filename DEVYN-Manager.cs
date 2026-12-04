using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Obj = System.Collections.Generic.Dictionary<string, object>;

namespace DevynManager {
    internal sealed class ApiFailure : Exception {
        public readonly int Status;
        public ApiFailure(int status, string message) : base(message) { Status = status; }
    }

    internal sealed class LocalApi : IDisposable {
        private readonly HttpClient http;
        private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 8 * 1024 * 1024 };
        private string csrf = "";
        public string Role { get; private set; }

        public LocalApi() : this(new HttpClientHandler {
            UseCookies = true, CookieContainer = new CookieContainer(), UseProxy = false,
            AllowAutoRedirect = false, UseDefaultCredentials = false
        }) {}
        internal LocalApi(HttpMessageHandler handler) {
            http = new HttpClient(handler) { BaseAddress = new Uri("http://127.0.0.1:8788/"), Timeout = TimeSpan.FromSeconds(15), MaxResponseContentBufferSize = 8 * 1024 * 1024 };
            http.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        }
        internal static string Field(Obj row, string field) {
            object value;
            return row != null && row.TryGetValue(field, out value) && value != null ? Convert.ToString(value, CultureInfo.InvariantCulture) : "";
        }
        private async Task<Obj> Request(HttpMethod method, string path, Obj body) {
            using (var request = new HttpRequestMessage(method, path)) {
                if (body != null) {
                    request.Content = new StringContent(json.Serialize(body), Encoding.UTF8, "application/json");
                    if (csrf.Length != 0) request.Headers.Add("X-CSRF-Token", csrf);
                }
                using (var response = await http.SendAsync(request)) {
                    string raw = await response.Content.ReadAsStringAsync();
                    Obj data = null;
                    if (raw.Length != 0) {
                        try { data = json.Deserialize<Obj>(raw); }
                        catch (ArgumentException) { }
                        catch (InvalidOperationException) { }
                    }
                    if (!response.IsSuccessStatusCode) {
                        object detail;
                        string message = data != null && data.TryGetValue("error", out detail) ? Field(detail as Obj, "message") : "";
                        throw new ApiFailure((int)response.StatusCode, message.Length == 0 ? "DEVYN trả về HTTP " + (int)response.StatusCode + "." : message);
                    }
                    if (data == null && response.StatusCode != HttpStatusCode.NoContent)
                        throw new InvalidOperationException("Phản hồi của DEVYN không đúng định dạng.");
                    return data ?? new Obj();
                }
            }
        }
        public async Task Login(string username, string password) {
            Obj session = await Request(HttpMethod.Post, "api/auth/login", new Obj { {"username", username}, {"password", password} });
            csrf = Field(session, "csrf_token");
            object user;
            Role = session.TryGetValue("user", out user) ? Field(user as Obj, "role") : "";
            if (csrf.Length == 0 || Role.Length == 0) throw new InvalidOperationException("DEVYN chưa cấp phiên đăng nhập.");
        }
        public async Task Logout() {
            if (csrf.Length == 0) return;
            try { await Request(HttpMethod.Post, "api/auth/logout", new Obj()); }
            finally { csrf = ""; Role = ""; }
        }
        public Task<Obj> List(int view, int page) {
            string[] endpoints = { "api/accounts", "api/work-clusters", "api/jobs" };
            return Request(HttpMethod.Get, endpoints[view] + "?page=" + page + "&page_size=25", null);
        }
        public Task<Obj> SaveDraft(string id, string account, string name, string targets, string link) {
            return Request(HttpMethod.Post, "api/work-clusters", new Obj {
                {"request_id", id}, {"name", name}, {"account_ids", new string[] {account}},
                {"cluster_type","forward"}, {"mode","forward"}, {"targets_text", targets}, {"post_link", link},
                {"delay_seconds",150}, {"delay_max_seconds",180}
            });
        }
        public void Dispose() { http.Dispose(); }
    }

    internal static class Controls {
        public static Label Label(string value) { return new Label { Text = value, AutoSize = true, Anchor = AnchorStyles.Left, Margin = new Padding(3,9,5,4) }; }
        public static Button Button(string value) { return new Button { Text = value, AutoSize = true, Padding = new Padding(6,2,6,2) }; }
        public static TextBox Input() { return new TextBox { Dock = DockStyle.Fill, Margin = new Padding(3,6,3,3) }; }
        public static void Warn(IWin32Window parent, Exception error) {
            string message = error is HttpRequestException || error is TaskCanceledException
                ? "Chưa kết nối được DEVYN tại cổng 8788. Kiểm tra dịch vụ trên máy rồi thử lại."
                : error.Message;
            MessageBox.Show(parent, message, "DEVYN", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    internal sealed class EntryDialog : Form {
        internal readonly TextBox First = DevynManager.Controls.Input(), Second = DevynManager.Controls.Input(), Targets = DevynManager.Controls.Input();
        internal readonly Button Submit;
        private readonly bool login;
        internal EntryDialog(bool isLogin, string account) {
            login = isLogin;
            Text = login ? "Đăng nhập DEVYN" : "Tạo cụm nháp";
            Font = new Font("Segoe UI", 10);
            AutoScaleMode = AutoScaleMode.Font;
            FormBorderStyle = FormBorderStyle.FixedDialog; StartPosition = FormStartPosition.CenterParent;
            MinimizeBox = false; MaximizeBox = false;
            ClientSize = new Size(460, login ? 200 : 380);
            var panel = new TableLayoutPanel {Dock=DockStyle.Fill, Padding=new Padding(15), ColumnCount=1, RowCount=login?6:8};
            Controls.Add(panel);
            panel.Controls.Add(new Label { AutoSize=true, Text=login?"Dịch vụ trên máy này · 127.0.0.1:8788":"SS đã chọn · "+account });
            panel.Controls.Add(DevynManager.Controls.Label(login?"Tên đăng nhập DEVYN":"Tên cụm"));
            panel.Controls.Add(First);
            panel.Controls.Add(DevynManager.Controls.Label(login?"Mật khẩu DEVYN":"Liên kết bài nguồn (tùy chọn)"));
            panel.Controls.Add(Second);
            Second.UseSystemPasswordChar = login;
            if (!login) {
                First.MaxLength=64; Second.MaxLength=500;
                panel.Controls.Add(DevynManager.Controls.Label("Danh sách nhóm nhận · mỗi nhóm một dòng"));
                Targets.Multiline=true; Targets.ScrollBars=ScrollBars.Vertical; Targets.Height=105; panel.Controls.Add(Targets);
            }
            var bar=new FlowLayoutPanel {AutoSize=true,FlowDirection=FlowDirection.RightToLeft,Dock=DockStyle.Fill,WrapContents=false};
            Submit=DevynManager.Controls.Button(login?"Đăng nhập":"Lưu cụm");
            var cancel=DevynManager.Controls.Button("Đóng"); cancel.DialogResult=DialogResult.Cancel;
            bar.Controls.Add(Submit);bar.Controls.Add(cancel);panel.Controls.Add(bar);AcceptButton=Submit;CancelButton=cancel;
        }
        protected override void OnShown(EventArgs e) { base.OnShown(e); First.Focus(); }
        public bool ValidInput() {
            if (String.IsNullOrWhiteSpace(First.Text) || (login ? String.IsNullOrEmpty(Second.Text) : String.IsNullOrWhiteSpace(Targets.Text))) {
                MessageBox.Show(this,login?"Nhập tên đăng nhập và mật khẩu DEVYN.":"Nhập tên cụm và ít nhất một nhóm nhận.","DEVYN");return false;
            }
            return true;
        }
    }

    internal sealed class Window : Form {
        private readonly LocalApi api = new LocalApi();
        private readonly ComboBox view = new ComboBox {DropDownStyle=ComboBoxStyle.DropDownList, Width=172};
        private readonly DataGridView grid = new DataGridView {
            Dock=DockStyle.Fill, ReadOnly=true, AllowUserToAddRows=false, AllowUserToDeleteRows=false, MultiSelect=false,
            SelectionMode=DataGridViewSelectionMode.FullRowSelect, AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,
            RowHeadersVisible=false, AutoGenerateColumns=false, BackgroundColor=SystemColors.Window
        };
        private readonly Button back=DevynManager.Controls.Button("Trước"), next=DevynManager.Controls.Button("Sau"),
            refresh=DevynManager.Controls.Button("Tải lại"), draft=DevynManager.Controls.Button("Tạo cụm từ SS đã chọn");
        private readonly Label info = DevynManager.Controls.Label("");
        private readonly string[][] names = {
            new string[]{"name","group_name","auth_state","connection_state","health_status"},
            new string[]{"name","cluster_type","account_count","target_count","revision"},
            new string[]{"status","attempts","max_attempts","last_error_code","created_at"}
        };
        private readonly string[][] labels = {
            new string[]{"Tài khoản","Nhóm tài khoản","Xác thực","Kết nối","Sức khỏe"},
            new string[]{"Tên cụm","Loại","Số SS","Số nhóm","Phiên bản"},
            new string[]{"Trạng thái","Lần thử","Tối đa","Lỗi gần nhất","Ngày tạo"}
        };
        private int page=1,total=0; private bool busy, closing, ready, updating;
        private static void OpenInBrowser(string address) {
            var start = new ProcessStartInfo(address) { UseShellExecute = true };
            var browser = Process.Start(start);
            if (browser != null) browser.Dispose();
        }

        public Window() : this(OpenInBrowser) {}
        internal Window(Action<string> openInBrowser) {
            Text="DEVYN · Quản lý";Font=new Font("Segoe UI",10);AutoScaleMode=AutoScaleMode.Font;
            Size=new Size(900,540);MinimumSize=new Size(680,400);StartPosition=FormStartPosition.CenterScreen;
            var layout=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=1,RowCount=3,Padding=new Padding(12) };
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            Controls.Add(layout);
            var top=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Fill,WrapContents=true};
            view.Items.AddRange(new object[]{"Tài khoản","Cụm làm việc","Hàng đợi tác vụ"});view.SelectedIndex=0;
            var accountsPage = DevynManager.Controls.Button("Mở trang Tài khoản Telegram");
            accountsPage.Click += delegate {
                try { openInBrowser("http://localhost:8788/accounts"); }
                catch (Exception error) { DevynManager.Controls.Warn(this, error); }
            };
            top.Controls.Add(view);top.Controls.Add(refresh);top.Controls.Add(draft);top.Controls.Add(accountsPage);
            layout.Controls.Add(top,0,0);layout.Controls.Add(grid,0,1);
            var nav=new FlowLayoutPanel {AutoSize=true,Dock=DockStyle.Fill};nav.Controls.Add(back);nav.Controls.Add(next);nav.Controls.Add(info);layout.Controls.Add(nav,0,2);
            Shown+=async delegate { if(await SignIn()) {ready=true;await Reload();} else Close(); };
            view.SelectedIndexChanged+=async delegate {if(!ready||updating)return;page=1;await Reload();};
            refresh.Click+=async delegate {await Reload();};
            back.Click+=async delegate {if(page>1){page--;await Reload();}};
            next.Click+=async delegate {if(25L*page<total){page++;await Reload();}};
            draft.Click+=async delegate {await NewDraft();};
            grid.SelectionChanged+=delegate {Buttons();};
            FormClosing+=async delegate(object sender,FormClosingEventArgs e) {
                if(closing || !ready) return;
                if(busy){e.Cancel=true;return;}
                e.Cancel=true;closing=true;Enabled=false;
                try{await api.Logout();}catch(Exception){ }finally{BeginInvoke(new Action(Close));}
            };
            FormClosed+=delegate{api.Dispose();};
        }
        private async Task<bool> SignIn() {
            using(var box=new EntryDialog(true,"")) {
                box.Submit.Click+=async delegate {
                    if(!box.ValidInput())return;
                    box.Enabled=false;
                    try {await api.Login(box.First.Text.Trim(),box.Second.Text);box.Second.Clear();box.DialogResult=DialogResult.OK;}
                    catch(Exception e){box.Second.Clear();DevynManager.Controls.Warn(box,e);}
                    finally{box.Enabled=true;}
                };
                return await Task.FromResult(box.ShowDialog(this)==DialogResult.OK);
            }
        }
        private void Buttons() {
            view.Enabled=refresh.Enabled=ready&&!busy;
            back.Enabled=ready&&!busy&&page>1;next.Enabled=ready&&!busy&&25L*page<total;
            draft.Visible=ready&&api.Role=="admin"&&view.SelectedIndex==0;
            draft.Enabled=draft.Visible&&!busy&&grid.SelectedRows.Count!=0;
        }
        private async Task Reload() {
            if(busy)return;busy=true;Buttons();int index=view.SelectedIndex;bool expired=false;
            grid.Rows.Clear();grid.Columns.Clear();
            for(int i=0;i<names[index].Length;i++)grid.Columns.Add(names[index][i],labels[index][i]);
            try {
                Obj list=await api.List(index,page);
                total=Convert.ToInt32(list["total"],CultureInfo.InvariantCulture);
                int last=(int)Math.Max(1,(total+24L)/25);
                if(page>last){page=last;list=await api.List(index,page);total=Convert.ToInt32(list["total"]);}
                var rows=list["items"] as System.Collections.IEnumerable;
                if(rows==null)throw new InvalidOperationException("Thiếu danh sách trong phản hồi DEVYN.");
                foreach(object item in rows) {
                    Obj data=(Obj)item;var cells=new object[names[index].Length];
                    for(int i=0;i<cells.Length;i++)cells[i]=LocalApi.Field(data,names[index][i]);
                    var row=grid.Rows[grid.Rows.Add(cells)];row.Tag=LocalApi.Field(data,"id");
                }
                info.Text="Trang "+page+" / "+Math.Max(1,(total+24L)/25)+" · "+total+" mục";
            } catch(Exception e) {
                info.Text="Chưa tải được dữ liệu";total=0;
                var fail=e as ApiFailure;
                if(fail!=null&&fail.Status==401){ready=false;expired=true;}
                else DevynManager.Controls.Warn(this,e);
            } finally{busy=false;if(!IsDisposed)Buttons();}
            if(expired && !IsDisposed) {
                if(await SignIn()){ready=true;await Reload();}else Close();
            }
        }
        private async Task NewDraft() {
            if(grid.SelectedRows.Count==0||view.SelectedIndex!=0||busy)return;
            var row=grid.SelectedRows[0];string account=Convert.ToString(row.Tag);
            Guid parsed;if(!Guid.TryParse(account,out parsed))return;
            using(var box=new EntryDialog(false,Convert.ToString(row.Cells[0].Value))) {
                string id=Guid.NewGuid().ToString();
                box.First.TextChanged+=delegate{id=Guid.NewGuid().ToString();};
                box.Second.TextChanged+=delegate{id=Guid.NewGuid().ToString();};
                box.Targets.TextChanged+=delegate{id=Guid.NewGuid().ToString();};
                box.Submit.Click+=async delegate {
                    if(!box.ValidInput())return;box.Enabled=false;
                    try {
                        await api.SaveDraft(id,account,box.First.Text.Trim(),box.Targets.Text.Trim(),box.Second.Text.Trim());
                        box.DialogResult=DialogResult.OK;
                    } catch(Exception e){DevynManager.Controls.Warn(box,e);}
                    finally{box.Enabled=true;}
                };
                if(box.ShowDialog(this)==DialogResult.OK){page=1;updating=true;view.SelectedIndex=1;updating=false;await Reload();}
            }
        }
    }
    internal static class Program {
        [STAThread] private static void Main() {
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Application.Run(new Window());
        }
    }
}