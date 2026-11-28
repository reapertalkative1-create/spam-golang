// Built with the .NET Framework compiler available on Windows 10/11.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;

class Setup : Form {
    readonly Button windows = new Button { Text = "Cài trên máy Windows này", AutoSize = true };
    readonly Button vps = new Button { Text = "Cài lên VPS Ubuntu", AutoSize = true };
    readonly Label status = new Label { AutoSize = true, MaximumSize = new Size(470, 0) };
    bool busy;

    Setup() {
        Text = "Cài đặt DEVYN GO";
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoSize = true; AutoSizeMode = AutoSizeMode.GrowAndShrink;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        StartPosition = FormStartPosition.CenterScreen; MaximizeBox = false;
        var box = new FlowLayoutPanel { AutoSize = true, Padding = new Padding(20),
            FlowDirection = FlowDirection.TopDown, WrapContents = false, Dock = DockStyle.Fill };
        box.Controls.Add(new Label { Text = "Bạn muốn chạy DEVYN GO ở đâu?", Font = new Font(Font.FontFamily, 15, FontStyle.Bold), AutoSize = true });
        box.Controls.Add(new Label { Text = "Bản thử nghiệm cài riêng. Bạn cần có kết nối Internet.", AutoSize = true, Margin = new Padding(3,5,3,15) });
        box.Controls.Add(windows); box.Controls.Add(vps); box.Controls.Add(status);
        Controls.Add(box);
        windows.Click += async (s,e) => await Start("windows");
        vps.Click += async (s,e) => await Start("vps");
        FormClosing += (s,e) => { if (busy) { e.Cancel=true; MessageBox.Show("Vui lòng chờ hoặc đóng cửa sổ hướng dẫn cài đặt trước."); } };
    }

    static void Unpack(string mode, string folder) {
        using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(mode+".zip"))
        using (var input=new ZipArchive(stream,ZipArchiveMode.Read)) {
            string root=Path.GetFullPath(folder)+Path.DirectorySeparatorChar;
            foreach (var entry in input.Entries) {
                string target=Path.GetFullPath(Path.Combine(folder,entry.FullName));
                if (!target.StartsWith(root,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Gói cài không hợp lệ.");
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                using (var output=new FileStream(target,FileMode.CreateNew,FileAccess.Write))
                using (var source=entry.Open()) source.CopyTo(output);
            }
        }
    }

    async Task Start(string mode) {
        if (busy) return;
        busy=true; windows.Enabled=false; vps.Enabled=false;
        string dir=Path.Combine(Path.GetTempPath(),"devyn-go-"+Guid.NewGuid().ToString("N"));
        try {
            status.Text="Đang chuẩn bị bộ cài. Nếu Windows hỏi quyền cài thư viện Microsoft, hãy kiểm tra tên nhà phát hành.";
            await Task.Run(()=>Unpack(mode,dir));
            var ps=Path.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe");
            var args="-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \""+Path.Combine(dir,"bootstrap.ps1")+"\" -Mode "+mode;
            var info=new ProcessStartInfo(ps,args) { UseShellExecute=false, WindowStyle=ProcessWindowStyle.Hidden,
                CreateNoWindow=false, WorkingDirectory=dir, RedirectStandardError=true };
            using (var process=Process.Start(info)) {
                string error=await process.StandardError.ReadToEndAsync();
                await Task.Run(()=>process.WaitForExit());
                if (process.ExitCode!=0) throw new Exception(String.IsNullOrWhiteSpace(error)?"Kiểm tra kết nối Internet và thử lại.":error.Trim());
            }
            status.Text="Đã đóng trình hướng dẫn.";
        } catch(Exception e) {
            MessageBox.Show(e.Message,"DEVYN GO",MessageBoxButtons.OK,MessageBoxIcon.Error);
            status.Text="Chưa cài xong. Bạn có thể thử lại.";
        } finally {
            try { if (Directory.Exists(dir)) Directory.Delete(dir,true); } catch(IOException) {}
            busy=false; windows.Enabled=true; vps.Enabled=true;
        }
    }

    [STAThread] static int Main(string[] args) {
        if (args.Length==3 && args[0]=="--verify-package" && (args[1]=="windows" || args[1]=="vps")) {
            Unpack(args[1],args[2]); return 0;
        }
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Setup()); return 0;
    }
}
