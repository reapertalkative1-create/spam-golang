"""Report the failing installation step without exposing subprocess output or arguments."""
import re
import subprocess
from contextlib import contextmanager


class SetupFailure(RuntimeError):
    pass


# These messages are safe to copy. Child output may include a database URL,
# pip proxy credentials, a token, or user input, so never forward a raw line.
HINTS = (
    (('installer library checksum mismatch',), 'Tệp thư viện bị hỏng. Hãy tải lại bộ cài.'),
    (('tai khoan quan tri hien tai', 'da co admin.'), 'Nhập lại mật khẩu admin đã dùng trong lần cài đầu.'),
    (('mật khẩu quá phổ biến', 'mật khẩu quá đơn giản'), 'Chọn mật khẩu dashboard khó đoán hơn.'),
    (('password authentication failed', 'invalidpassworderror'), 'PostgreSQL từ chối thông tin đăng nhập đã lưu.'),
    (('worker chua online',), 'Worker chưa kết nối. Kiểm tra worker.log trong thư mục nhật ký.'),
    (('worker cu da bi thu hoi', 'worker tu dong da bi thu hoi'), 'Kiểm tra trạng thái worker đã tạo trên dashboard.'),
    (('checksum postgresql khong khop', 'sha-256 cloudflared khong khop'), 'Tệp tải xuống chưa khớp mã kiểm tra. Thử tải lại.'),
    (('thieu khoa quan tri',), 'Thiếu tệp quản trị của PostgreSQL đã cài. Cần khôi phục cấu hình từ bản sao lưu.'),
    (('khoi tao postgresql truoc do bi gian doan',), 'Lần khởi tạo PostgreSQL trước bị gián đoạn. Giữ thư mục pgdata để kiểm tra.'),
    (('winerror 10048', 'address already in use'), 'Cổng mạng đang được một chương trình khác sử dụng.'),
    (('winerror 10013',), 'Windows từ chối kết nối mạng.'),
    (('permission denied', 'access is denied','winerror 5]'), 'Windows từ chối quyền truy cập.'),
    (('no space left', 'disk full', 'winerror 112'), 'Ổ đĩa cài đặt đã hết dung lượng.'),
    (('certificate_verify_failed','certificate verify failed'), 'Lỗi xác minh chứng chỉ HTTPS khi tải thành phần.'),
    (('failed to establish a new connection','getaddrinfo failed','name resolution','read timed out','network is unreachable'),
     'Không thể kết nối máy chủ tải xuống. Kiểm tra Internet của PC rồi thử lại.'),
    (('no matching distribution', 'could not find a version'), 'Không tải được phiên bản thư viện Python cần thiết.'),
    (('failed building wheel', 'could not build wheels'), 'Không thể cài gói phụ thuộc Python.'),
    (('backend đang khởi động nhưng api chưa sẵn sàng','không khởi động được backend'),
     'API chưa khởi động xong. Xem background.log, go.log và companion.log.'),
    (('winerror 32', 'being used by another process'), 'Một chương trình khác đang giữ tệp cài đặt.'),
)


def reason(line):
    lower = line.lower()
    for markers, message in HINTS:
        if any(marker in lower for marker in markers):
            return message
    code = re.search(r'\[(WinError|Errno) (\d{1,6})\]', line, re.I)
    if code:
        return f'Mã hệ thống {code[1]} {code[2]}.'
    return ''


@contextmanager
def step(title, progress):
    progress('Đang ' + title + '…')
    detail = ''
    def observe(line):
        nonlocal detail
        detail = reason(line) or detail
    try:
        yield observe
    except Exception as exc:
        status = f' (mã {exc.returncode})' if isinstance(exc, subprocess.CalledProcessError) else ''
        hint = detail or reason(str(exc))
        if not hint and isinstance(exc, OSError) and exc.errno is not None:
            hint = f'Mã hệ thống {exc.errno}.'
        raise SetupFailure(f'Lỗi khi {title}{status}.' + (' ' + hint if hint else '')) from None
