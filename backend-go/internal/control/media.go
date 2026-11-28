package control

import (
	"bufio"
	"bytes"
	"context"
	"errors"
	"io"
	"log/slog"
	"net/http"
	"os"
	"path/filepath"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgtype"
)

const maxMediaBytes = 20 << 20

type mediaType struct{ extension, kind string }

var mediaTypes = map[string]mediaType{
	"image/jpeg": {".jpg", "photo"}, "image/png": {".png", "photo"}, "image/webp": {".webp", "photo"},
	"video/mp4": {".mp4", "video"}, "video/quicktime": {".mov", "video"},
}

func validMedia(ext string, header []byte) bool {
	switch ext {
	case ".jpg":
		return bytes.HasPrefix(header, []byte{0xff, 0xd8, 0xff})
	case ".png":
		return bytes.HasPrefix(header, []byte("\x89PNG\r\n\x1a\n"))
	case ".webp":
		return len(header) >= 12 && string(header[:4]) == "RIFF" && string(header[8:12]) == "WEBP"
	default:
		return len(header) >= 12 && string(header[4:8]) == "ftyp"
	}
}

func dbDeadline(r *http.Request) (context.Context, context.CancelFunc) {
	return context.WithTimeout(r.Context(), 4*time.Second)
}

func uuidPath(w http.ResponseWriter, r *http.Request) (pgtype.UUID, bool) {
	var id pgtype.UUID
	if id.Scan(r.PathValue("id")) != nil {
		invalid(w)
		return id, false
	}
	return id, true
}

func (a API) clusterMedia(w http.ResponseWriter, r *http.Request, s session) {
	id, ok := uuidPath(w, r)
	if !ok {
		return
	}
	var media *string
	err := a.DB.QueryRow(r.Context(), "SELECT message_media_id FROM work_clusters WHERE id=$1", id).Scan(&media)
	if errors.Is(err, pgx.ErrNoRows) || err == nil && media == nil {
		fail(w, 404, "not_found", "Cụm chưa có media.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	a.download(w, r, *media, false)
}

func (a API) workerMedia(w http.ResponseWriter, r *http.Request) {
	id, ok := uuidPath(w, r)
	if !ok {
		return
	}
	who := r.Context().Value(workerContextKey{}).(workerIdentity)
	var granted bool
	ctx, cancel := dbDeadline(r)
	defer cancel()
	err := a.DB.QueryRow(ctx, `SELECT EXISTS(SELECT FROM work_clusters c JOIN cluster_message_runs m ON m.cluster_id=c.id
 JOIN worker_commands w ON w.message_run_id=m.id WHERE c.message_media_id=$1 AND w.worker_id=$2
 AND w.type='send_message' AND w.status='delivered')`, id.String(), who.ID).Scan(&granted)
	if err != nil {
		dbError(w)
		return
	}
	if !granted {
		fail(w, 404, "not_found", "Không tìm thấy media được cấp cho worker này.")
		return
	}
	a.download(w, r, id.String(), true)
}

func (a API) download(w http.ResponseWriter, r *http.Request, raw string, attachment bool) {
	var id pgtype.UUID
	if id.Scan(raw) != nil {
		fail(w, 404, "not_found", "Không tìm thấy media.")
		return
	}
	dir, err := os.OpenRoot(a.MediaDir)
	if err != nil {
		fail(w, 404, "not_found", "Không tìm thấy media.")
		return
	}
	defer dir.Close()
	var file *os.File
	var info os.FileInfo
	var filename, contentType string
	for mime, kind := range mediaTypes {
		name := id.String() + kind.extension
		st, e := dir.Lstat(name)
		if errors.Is(e, os.ErrNotExist) {
			continue
		}
		if e != nil || !st.Mode().IsRegular() || file != nil {
			fail(w, 404, "not_found", "Không tìm thấy media.")
			return
		}
		f, e := dir.Open(name)
		if e != nil {
			fail(w, 404, "not_found", "Không tìm thấy media.")
			return
		}
		defer f.Close()
		actual, e := f.Stat()
		if e != nil || !os.SameFile(st, actual) {
			fail(w, 404, "not_found", "Không tìm thấy media.")
			return
		}
		file, info, filename, contentType = f, actual, name, mime
	}
	if file == nil {
		fail(w, 404, "not_found", "Không tìm thấy media.")
		return
	}
	if attachment {
		w.Header().Set("Content-Disposition", `attachment; filename="`+filename+`"`)
	}
	w.Header().Set("Content-Type", contentType)
	_ = http.NewResponseController(w).SetWriteDeadline(time.Now().Add(2 * time.Minute))
	http.ServeContent(w, r, filename, info.ModTime(), file)
}

func (a API) saveMedia(w http.ResponseWriter, r *http.Request, s session) {
	cluster, ok := uuidPath(w, r)
	if !ok {
		return
	}
	var id, kind, filename string
	if r.Method == "POST" {
		id = newID().String()
		var ok bool
		filename, kind, ok = a.stageMedia(w, r, id)
		if !ok {
			return
		}
	}
	// Remove files on a definite rollback only. A lost commit acknowledgement
	// may already have published the new file.
	discard := filename != ""
	defer func() {
		if discard {
			os.Remove(filepath.Join(a.MediaDir, filename))
		}
	}()
	// A mobile upload can outlive a web session. Recheck revocation and role
	// before publishing it, then perform the metadata and audit changes together.
	c, err := r.Cookie("tfcc_session")
	if err != nil {
		unauthorized(w)
		return
	}
	current, err := a.loadSession(r.Context(), c.Value)
	if errors.Is(err, pgx.ErrNoRows) {
		unauthorized(w)
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	if current.Role != "admin" {
		fail(w, 403, "forbidden", "Bạn không có quyền thực hiện thao tác này.")
		return
	}
	ctx, cancel := dbDeadline(r)
	defer cancel()
	tx, err := a.DB.Begin(ctx)
	if err != nil {
		dbError(w)
		return
	}
	defer tx.Rollback(ctx)
	var old *string
	err = tx.QueryRow(ctx, "SELECT message_media_id FROM work_clusters WHERE id=$1 FOR UPDATE", cluster).Scan(&old)
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Không tìm thấy cụm.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	var busy bool
	err = tx.QueryRow(ctx, `SELECT EXISTS(SELECT FROM worker_commands w JOIN cluster_message_runs m ON m.id=w.message_run_id
 WHERE m.cluster_id=$1 AND w.status IN ('pending','delivered'))`, cluster).Scan(&busy)
	if err != nil {
		dbError(w)
		return
	}
	if busy {
		fail(w, 409, "media_in_use", "Chờ lượt gửi kết thúc trước khi đổi hoặc xóa media.")
		return
	}
	_, err = tx.Exec(ctx, "UPDATE work_clusters SET message_media_id=nullif($2,''),message_media_type=nullif($3,''),updated_at=now() WHERE id=$1", cluster, id, kind)
	if err == nil && id != "" {
		_, err = tx.Exec(ctx, `INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,target_type,target_id,details,request_id)
 SELECT now(),id,username,'work_cluster.message_media_uploaded','work_cluster',$2,json_build_object('media_type',$3::text),$4 FROM users WHERE id=$1`, s.UserID, cluster.String(), kind, w.Header().Get("X-Request-ID"))
	}
	if err != nil {
		dbError(w)
		return
	}
	discard = false
	if tx.Commit(ctx) != nil {
		dbError(w)
		return
	}
	if old != nil {
		a.removeUnused(r, *old)
	}
	if id == "" {
		write(w, 200, map[string]bool{"deleted": true})
		return
	}
	write(w, 200, map[string]string{"media_id": id, "media_type": kind})
}

func (a API) removeUnused(r *http.Request, raw string) {
	var id pgtype.UUID
	if id.Scan(raw) != nil {
		return
	}
	var used bool
	ctx, cancel := dbDeadline(r)
	defer cancel()
	if err := a.DB.QueryRow(ctx, "SELECT EXISTS(SELECT FROM work_clusters WHERE message_media_id=$1)", raw).Scan(&used); err != nil || used {
		return
	}
	dir, err := os.OpenRoot(a.MediaDir)
	if err != nil {
		return
	}
	defer dir.Close()
	for _, kind := range mediaTypes {
		if err := dir.Remove(id.String() + kind.extension); err != nil && !errors.Is(err, os.ErrNotExist) {
			slog.Warn("media_cleanup_deferred")
		}
	}
}

func (a API) stageMedia(w http.ResponseWriter, r *http.Request, id string) (filename, kind string, ok bool) {
	r.Body = http.MaxBytesReader(w, r.Body, maxMediaBytes+(64<<10))
	reader, err := r.MultipartReader()
	if err != nil {
		invalid(w)
		return
	}
	part, err := reader.NextPart()
	if err != nil || part.FormName() != "file" {
		invalid(w)
		return
	}
	media, okType := mediaTypes[part.Header.Get("Content-Type")]
	if !okType {
		fail(w, 422, "invalid_media_type", "Chỉ nhận ảnh JPEG/PNG/WebP hoặc video MP4/MOV.")
		return
	}
	input := bufio.NewReader(part)
	header, e := input.Peek(12)
	if e != nil && e != io.EOF || !validMedia(media.extension, header) {
		fail(w, 422, "invalid_media", "Nội dung tệp không khớp định dạng đã khai báo.")
		return
	}
	if err = os.MkdirAll(a.MediaDir, 0700); err != nil {
		fail(w, 503, "media_unavailable", "Không mở được thư mục media.")
		return
	}
	name := id + media.extension
	f, err := os.OpenFile(filepath.Join(a.MediaDir, name), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		fail(w, 503, "media_unavailable", "Không ghi được media.")
		return
	}
	defer func() {
		if !ok {
			os.Remove(filepath.Join(a.MediaDir, name))
		}
	}()
	n, copyErr := io.Copy(f, io.LimitReader(input, maxMediaBytes+1))
	if copyErr == nil && n <= maxMediaBytes {
		copyErr = f.Sync()
	}
	closeErr := f.Close()
	var maxErr *http.MaxBytesError
	if n > maxMediaBytes || errors.As(copyErr, &maxErr) {
		fail(w, 413, "media_too_large", "Tệp tối đa 20 MB.")
		return
	}
	if copyErr != nil || closeErr != nil {
		fail(w, 400, "media_upload_failed", "Chưa lưu được toàn bộ tệp.")
		return
	}
	if _, err = reader.NextPart(); err != io.EOF {
		invalid(w)
		return
	}
	return name, media.kind, true
}
