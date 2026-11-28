import {useState} from 'react';
import {api, ApiError} from '../api/client';
import {Modal} from '../components/Modal';
import {Alert} from '../components/ui';
import {useQuery} from '../hooks/useQuery';

interface Review {
  targets: string[];
  revision: number;
  review_token: string;
  approved: boolean;
}

export function TargetReview({id, name, onClose}: {id: string; name: string; onClose: () => void}) {
  const path = `/api/work-clusters/${id}/target-review`;
  const {data, error, reload} = useQuery(signal => api.get<Review>(path, {}, signal), [id]);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil((data?.targets.length ?? 0) / 50));

  async function save(approved: boolean) {
    if (!data || busy) return;
    setBusy(true);
    try {
      await api.put(path, {approved, review_token: data.review_token});
      onClose();
    } catch (e) {
      setNotice(e instanceof Error ? e.message : 'Chưa lưu được xác nhận.');
      if (e instanceof ApiError && e.status === 409) {
        setAccepted(false);
        setPage(0);
        reload();
      }
    } finally {
      setBusy(false);
    }
  }

  return <Modal title={`Danh sách nhóm · ${name}`} onClose={onClose} dismissible={!busy}
    footer={<><button className="btn" disabled={busy} onClick={onClose}>Đóng</button>
      {data && (data.approved
        ? <button className="btn danger" disabled={busy} onClick={() => void save(false)}>Thu hồi xác nhận</button>
        : <button className="btn primary" disabled={!accepted || busy || !data.targets.length} onClick={() => void save(true)}>Lưu xác nhận</button>)}</>}>
    {error && <Alert tone="bad">{error.message}</Alert>}
    {notice && <Alert tone="bad">{notice}</Alert>}
    {!data && !error && <p role="status">Đang tải danh sách…</p>}
    {data && <><p>{data.targets.length} nhóm · {data.approved ? 'Đã xác nhận' : 'Chờ xác nhận'}</p>
      <ul className="cluster-live-results">{data.targets.slice(page*50, (page+1)*50).map(ref => <li key={ref}>{ref}</li>)}</ul>
      {pages > 1 && <div className="row"><button className="btn sm" disabled={!page} onClick={() => setPage(page-1)}>Trước</button>
        <span>{page+1} / {pages}</span><button className="btn sm" disabled={page+1 >= pages} onClick={() => setPage(page+1)}>Sau</button></div>}
      {!data.approved && <label><input type="checkbox" checked={accepted} onChange={e => setAccepted(e.target.checked)}/> Tôi đã kiểm tra danh sách và xác nhận tất cả các nhóm này đã đồng ý nhận bài tự động.</label>}
      <p className="hint">Dùng mục Sửa cụm để bỏ nhóm đã rút lại sự đồng ý.</p></>}
  </Modal>;
}
