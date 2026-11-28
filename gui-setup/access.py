"""Confirm the HTTPS dashboard points to this installation without sending any credentials."""
import json
import time
import urllib.request


class WebPending(ValueError):
    pass


def verify(address, install_id):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(address+'/health/ready',timeout=4) as result:
                ready=json.loads(result.read(4096))
                if ready.get('database')=='up' and result.headers.get('X-DEVYN-Installation')==install_id:
                    return
        except (OSError, ValueError, AttributeError):
            pass
        if attempt<3:
            time.sleep(1)
    raise WebPending('API và worker đã cài xong. Địa chỉ HTTPS chưa kết nối đến bản này. Trong Cloudflare, kiểm tra Tunnel trỏ đến http://127.0.0.1:8788 và API_ORIGIN của Pages nếu dùng Pages.')
