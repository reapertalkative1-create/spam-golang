# DEVYN Quản lý cho Windows

Giải nén `DEVYN-QuanLy-Windows-20261205.zip` và mở `DEVYN-Manager.exe` trên máy Windows có DEVYN đang chạy ở cổng 8788 và .NET Framework 4.8. Đăng nhập bằng tài khoản dashboard.

Bạn có thể xem danh sách tài khoản, cụm làm việc và tác vụ. Tài khoản quản trị có thể chọn SS và lưu cấu hình cụm chuyển tiếp ở dạng nháp. Gói tải chỉ chứa ứng dụng khách, mã nguồn và hướng dẫn.

Bấm “Mở trang Tài khoản Telegram” để mở http://localhost:8788/accounts trong trình duyệt mặc định. Các chức năng quản lý tài khoản phụ thuộc vào phiên bản dashboard trên máy. Trình duyệt có thể yêu cầu đăng nhập riêng.

## Biên dịch mã nguồn

Trong PowerShell trên Windows, tại thư mục chứa `DEVYN-Manager.cs`, chạy

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /out:DEVYN-Manager.exe /reference:System.Net.Http.dll /reference:System.Web.Extensions.dll /reference:System.Drawing.dll /reference:System.Windows.Forms.dll DEVYN-Manager.cs
```
