import {useQuery} from '../hooks/useQuery';
import {api} from '../api/client';
import {errorLabel} from '../lib/labels';
import {Alert} from '../components/ui';

const descriptions: Record<string, string> = {
  delivery_uncertain: 'Chưa xác nhận được tin đã đến nhóm. Kiểm tra lịch sử nhóm trước khi quyết định gửi lại.',
  admin_required: 'Telegram yêu cầu quyền quản trị.',
  not_member: 'Tài khoản chưa là thành viên của nhóm.',
  join_failed: 'Không tham gia được nhóm.',
  invite_request_sent: 'Yêu cầu tham gia đang chờ duyệt.',
  peer_not_found: 'Không tìm thấy nhóm.',
  slowmode_wait: 'Nhóm đang bật chế độ chậm.',
  media_forbidden: 'Nhóm không cho phép đăng media.',
  stopped: 'Đã dừng.',
  user_banned_in_channel: 'Tài khoản bị cấm trong nhóm.',
  worker_offline: 'Worker đang ngoại tuyến.',
  chat_write_forbidden: 'Không có quyền gửi',
  destination_forbidden: 'Tài khoản không có quyền đăng tại nhóm này.',
  not_joined: 'Tài khoản chưa là thành viên của nhóm.',
  unknown: 'Backend chưa ghi nhận mã nguyên nhân.',
};

export function clusterReason(code?: string | null, message?: string | null) {
  if (code === 'delivery_uncertain') return descriptions[code];
  if (message && message !== code) return message;
  return descriptions[code || 'unknown'] || errorLabel(code);
}

interface Issue {code: string; scope: 'route' | 'delivery'; count: number}

export function ClusterErrors({id, batch}: {id: string; batch: string}) {
  const result = useQuery(signal => api.get<{issues: Issue[]}>(
    `/api/work-clusters/${id}/batches/${batch}/errors`, undefined, signal
  ), [id, batch], {interval: 5000});
  return <section aria-label="Nguyên nhân trong lượt">
    {result.error && <Alert tone="bad">{result.error.message} <button className="btn sm" onClick={result.reload}>Tải lại</button></Alert>}
    {result.loading && <p role="status">Đang lấy nguyên nhân…</p>}
    {result.data?.issues.length === 0 && <p>Chưa có mã lỗi trong lượt này.</p>}
    {result.data?.issues.map(issue => <p key={issue.scope + issue.code}>
      <strong>{issue.count} {issue.scope === 'route' ? 'tuyến chưa khởi động' : 'lượt gửi'}</strong>
      {' · '}{clusterReason(issue.code)} <code>{issue.code}</code>
    </p>)}
  </section>;
}
