import {useEffect, useRef, useState} from 'react';
import {api, ApiError} from '../api/client';
import type {WorkCluster, WorkClusterSeed} from '../api/types';
import {Modal} from '../components/Modal';
import {Alert, SelectField, TextArea, TextField} from '../components/ui';
import {postDraftKey, usePostDraft, type PostDraft} from '../hooks/usePostDraft';
import {useAccountSelection} from '../state/accountSelection';
import {SenderPicker, type Sender} from './SenderPicker';
import {TargetIssues, targetIssues, selectTargetLine, type TargetIssuesData} from './TargetIssues';

interface Props {
  owner: string;
  cluster?: WorkCluster;
  seed?: WorkClusterSeed;
  fromAccounts?: boolean;
  onClose: () => void;
  onSaved?: (cluster: WorkCluster) => void;
}

export function ClusterDraftForm({owner, cluster, seed, fromAccounts, onClose, onSaved}: Props) {
  const scope = cluster ? cluster.id + ':' + cluster.revision : seed ? 'import:' + seed.seed_key : 'new';
  const draft = usePostDraft(postDraftKey(owner, 'cluster:' + scope), {
    name: cluster?.name ?? seed?.name ?? '', link: cluster?.post_link ?? '',
    targets: (cluster?.targets ?? seed?.targets ?? []).join('\n'),
    senders: cluster?.senders ?? seed?.senders ?? [], mode: cluster?.mode ?? seed?.mode ?? 'forward',
    delay: String(cluster?.delay_seconds ?? seed?.delay_seconds ?? 150),
    delayMax: String(cluster?.delay_max_seconds ?? cluster?.delay_seconds ?? Math.max(seed?.delay_seconds ?? 0, 180)),
    requestId: crypto.randomUUID(),
  });
  const d = draft.draft;
  const {saved} = useAccountSelection();
  const [operation, setOperation] = useState('');
  const [selecting, setSelecting] = useState(false);
  const [error, setError] = useState('');
  const [issues, setIssues] = useState<TargetIssuesData | null>(null);
  const [count, setCount] = useState<number | null>(null);
  const targetInput = useRef<HTMLTextAreaElement>(null);
  const locked = !!operation;
  const update = draft.update;

  useEffect(() => {
    if (!fromAccounts || !saved) return;
    let cancelled = false;
    setOperation('accounts');
    api.post<{items: Sender[]; skipped_count: number}>('/api/post-routes/senders', saved.selection)
      .then(result => {
        if (cancelled) return;
        update({senders: result.items});
        if (result.skipped_count) setError(`${result.skipped_count} tài khoản đã bị xóa.`);
      })
      .catch(e => { if (!cancelled) setError(e instanceof ApiError ? e.message : 'Không đọc được các tài khoản đã chọn.'); })
      .finally(() => { if (!cancelled) setOperation(''); });
    return () => { cancelled = true; };
  }, [fromAccounts, saved, update]);

  function change(patch: Partial<PostDraft>) {
    update(patch);
    setError('');
    if ('targets' in patch) { setIssues(null); setCount(null); }
  }

  function report(e: unknown) {
    const issue = e instanceof ApiError ? targetIssues(e) : null;
    setIssues(issue);
    if (issue) { setError(''); return; }
    if (!(e instanceof ApiError)) { setError('Không lưu được cấu hình cụm.'); return; }
    const fields = e.fields.map(field => field.field).join(', ');
    setError([e.message, fields && `Trường cần kiểm tra: ${fields}.`, e.requestId && `Mã yêu cầu: ${e.requestId}`].filter(Boolean).join(' '));
  }

  async function validate() {
    setOperation('check'); setIssues(null); setCount(null); setError('');
    try {
      const data = await api.post<{count: number}>('/api/post-routes/validate-targets', {targets_text: d.targets});
      setCount(data.count);
    } catch (e) { report(e); } finally { setOperation(''); }
  }

  async function importFile(file?: File) {
    if (!file) return;
    if (file.size > 500000) { setError('File nhóm tối đa 500 KB.'); return; }
    setOperation('file');
    try { change({targets: await file.text()}); }
    catch { setError('Không đọc được file TXT.'); }
    finally { setOperation(''); }
  }

  async function save() {
    const name = d.name?.trim();
    if (!name) { setError('Nhập tên cụm để lưu cấu hình.'); return; }
    if (!d.targets.trim()) { setError('Nhập ít nhất một nhóm nhận bài.'); return; }
    if (!d.senders.length) { setError('Chọn tài khoản cho cụm.'); return; }
    const min = Number(d.delay), max = Number(d.delayMax ?? d.delay);
    if (!Number.isInteger(min) || min < 5 || min > 86400) { setError('Mốc nghỉ từ phải nằm trong khoảng 5–86.400 giây.'); return; }
    if (!Number.isInteger(max) || max < min || max > 86400) { setError('Mốc nghỉ đến phải từ mốc bắt đầu đến 86.400 giây.'); return; }
    const body = {name, targets_text: d.targets, account_ids: d.senders.map(s => s.id),
      mode: d.mode, post_link: d.link.trim(), delay_seconds: min, delay_max_seconds: max};
    setOperation('save'); setError('');
    draft.saveNow();
    try {
      const result = cluster
        ? await api.patch<WorkCluster>(`/api/work-clusters/${cluster.id}`, {...body, revision: cluster.revision})
        : await api.post<WorkCluster>('/api/work-clusters', {...body, request_id: d.requestId});
      draft.complete();
      onSaved?.(result);
    } catch (e) { report(e); } finally { setOperation(''); }
  }

  return <Modal wide title={cluster ? 'Sửa cụm làm việc' : 'Tạo cụm làm việc'} onClose={onClose} dismissible={!locked}
    footer={<><button className="btn" disabled={locked} onClick={onClose}>Đóng</button>
      <button className="btn primary" disabled={locked || selecting} onClick={save}>{operation === 'save' ? 'Đang lưu…' : cluster ? 'Lưu cụm' : 'Tạo cụm'}</button></>}>
    <p>Lưu cấu hình rồi chuẩn bị từng lượt để kiểm tra trước khi gửi.</p>
    <TextField label="Tên cụm làm việc" value={d.name ?? ''} maxLength={64} disabled={locked} onChange={e => change({name: e.target.value})}/>
    <TextField label="Liên kết bài viết Telegram" value={d.link} maxLength={500} disabled={locked} hint="Có thể bổ sung bài viết sau khi tạo cụm." onChange={e => change({link: e.target.value})}/>
    <div className="post-form-grid">
      <div className="stack tight">
        <TextArea label="Nhóm nhận bài" rows={7} inputRef={targetInput} value={d.targets} maxLength={500000} disabled={locked} onChange={e => change({targets: e.target.value})}/>
        <label className="field">Nhập danh sách từ tệp TXT<input type="file" accept=".txt,text/plain" disabled={locked} onChange={e => void importFile(e.target.files?.[0])}/></label>
        <button className="btn sm" disabled={locked || !d.targets.trim()} onClick={validate}>Kiểm tra danh sách</button>
        {count !== null && <p role="status">{count} nhóm đúng định dạng</p>}
        {issues && <TargetIssues data={issues} onLocate={line => selectTargetLine(targetInput.current, d.targets, line)}/>}
      </div>
      <div className="stack tight">
        <SenderPicker value={d.senders} onChange={senders => change({senders})} onBusyChange={setSelecting} disabled={locked}/>
        {!!cluster?.missing_account_ids.length && <button className="btn sm" disabled={locked} onClick={() => change({senders: d.senders.filter(s => !cluster.missing_account_ids.includes(s.id))})}>Bỏ SS đã xóa ({cluster.missing_account_ids.length})</button>}
        <SelectField label="Cách gửi bài" value={d.mode} disabled={locked} onChange={e => change({mode: e.target.value as PostDraft['mode']})}><option value="forward">Chuyển tiếp · giữ nguồn</option><option value="copy">Sao chép nội dung</option></SelectField>
        <fieldset className="cluster-delay"><legend>Nghỉ giữa hai nhóm (giây)</legend><div>
          <TextField label="Từ" type="number" min={5} max={86400} value={d.delay} disabled={locked} onChange={e => change({delay: e.target.value})}/>
          <TextField label="Đến" type="number" min={Number(d.delay) || 5} max={86400} value={d.delayMax ?? d.delay} disabled={locked} onChange={e => change({delayMax: e.target.value})}/>
        </div></fieldset>
        {seed?.mixed_settings && <Alert>Các dòng đã chọn có cài đặt khác nhau. Kiểm tra cách gửi và khoảng nghỉ trước khi lưu.</Alert>}
      </div>
    </div>
    <div className="row"><button className="btn sm" disabled={locked} onClick={draft.saveNow}>Lưu tạm</button>
      <button className="btn ghost sm" disabled={locked} onClick={() => {draft.clear(); setError(''); setIssues(null); setCount(null);}}>Xóa bản tạm</button>
      {draft.savedAt && <span className="hint">Đã lưu tạm trên trình duyệt lúc {new Date(draft.savedAt).toLocaleTimeString('vi-VN')}</span>}
    </div>
    {draft.storageError && <Alert tone="bad">{draft.storageError}</Alert>}
    {error && <Alert tone="bad">{error}</Alert>}
  </Modal>;
}
