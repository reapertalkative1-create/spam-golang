package control

import (
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"regexp"
	"strings"
	"unicode/utf8"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgtype"
	"golang.org/x/crypto/argon2"
)

var usernamePattern = regexp.MustCompile(`^[a-z0-9][a-z0-9_.-]{2,31}$`)

func validPassword(w http.ResponseWriter, password, username string) bool {
	n := utf8.RuneCountInString(password)
	unique := map[rune]bool{}
	for _, r := range password {
		unique[r] = true
	}
	lower := strings.ToLower(password)
	problem := ""
	switch {
	case n < 12:
		problem = "Mật khẩu phải có ít nhất 12 ký tự."
	case n > 128:
		problem = "Mật khẩu tối đa 128 ký tự."
	case len(unique) < 5:
		problem = "Mật khẩu quá đơn giản."
	case lower == "password1234" || lower == "123456789012" || lower == "qwertyuiop12" || lower == "administrator" || lower == "changeme1234":
		problem = "Mật khẩu quá phổ biến."
	case strings.Contains(lower, strings.ToLower(username)):
		problem = "Mật khẩu không được chứa tên đăng nhập."
	}
	if problem != "" {
		fail(w, 422, "weak_password", problem)
		return false
	}
	return true
}

func hashPassword(password string) string {
	var salt [16]byte
	rand.Read(salt[:])
	digest := argon2.IDKey([]byte(password), salt[:], 3, 65536, 4, 32)
	return "$argon2id$v=19$m=65536,t=3,p=4$" + base64.RawStdEncoding.EncodeToString(salt[:]) + "$" + base64.RawStdEncoding.EncodeToString(digest)
}

func (l logins) reserve(w http.ResponseWriter) bool {
	select {
	case l.slots <- struct{}{}:
		return true
	default:
		fail(w, 429, "too_many_attempts", "Vui lòng thử lại sau.")
		return false
	}
}

func bodyJSON(w http.ResponseWriter, r *http.Request, target any, strict bool) bool {
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 8192))
	if strict {
		dec.DisallowUnknownFields()
	}
	if dec.Decode(target) != nil || dec.Decode(&struct{}{}) != io.EOF {
		invalid(w)
		return false
	}
	return true
}

func (l logins) createUser(w http.ResponseWriter, r *http.Request, s session) {
	var body struct{ Username, Password, Role string }
	body.Role = "operator"
	if !bodyJSON(w, r, &body, true) {
		return
	}
	body.Username = strings.ToLower(strings.TrimSpace(body.Username))
	if !usernamePattern.MatchString(body.Username) || (body.Role != "operator" && body.Role != "admin") || body.Password == "" || utf8.RuneCountInString(body.Password) > 256 {
		invalid(w)
		return
	}
	if !validPassword(w, body.Password, body.Username) || !l.reserve(w) {
		return
	}
	defer func() { <-l.slots }()
	var out json.RawMessage
	err := l.api.DB.QueryRow(r.Context(), `WITH created AS (
 INSERT INTO users(id,username,password_hash,role,is_active,created_at,updated_at)
 SELECT gen_random_uuid(),$2,$3,$4,true,now(),now() FROM users WHERE id=$1 AND is_active AND role='admin'
 RETURNING `+publicUser+`), audit AS (
 INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,target_type,target_id,details,request_id)
 SELECT now(),u.id,u.username,'user.create','user',c.id::text,json_build_object('username',c.username,'role',c.role),$5
 FROM users u,created c WHERE u.id=$1)
 SELECT row_to_json(created) FROM created`, s.UserID, body.Username, hashPassword(body.Password), body.Role, w.Header().Get("X-Request-ID")).Scan(&out)
	var dup *pgconn.PgError
	if errors.As(err, &dup) && dup.Code == "23505" {
		fail(w, 409, "username_taken", "Tên đăng nhập đã tồn tại.")
		return
	}
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 403, "forbidden", "Bạn không có quyền thực hiện thao tác này.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	write(w, 201, out)
}

func (l logins) changePassword(w http.ResponseWriter, r *http.Request, s session) {
	var body struct {
		Current *string `json:"current_password"`
		New     *string `json:"new_password"`
	}
	if !bodyJSON(w, r, &body, false) {
		return
	}
	if body.Current == nil || body.New == nil || utf8.RuneCountInString(*body.Current) > 256 || utf8.RuneCountInString(*body.New) > 256 {
		invalid(w)
		return
	}
	if !l.reserve(w) {
		return
	}
	defer func() { <-l.slots }()
	ctx := r.Context()
	tx, err := l.api.DB.Begin(ctx)
	if err != nil {
		dbError(w)
		return
	}
	defer tx.Rollback(ctx)
	var name, old string
	err = tx.QueryRow(ctx, "SELECT username,password_hash FROM users WHERE id=$1 AND is_active FOR UPDATE", s.UserID).Scan(&name, &old)
	if errors.Is(err, pgx.ErrNoRows) {
		unauthorized(w)
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	ok := verifyPHC(*body.Current, old)
	action := "auth.password_change_failed"
	if ok {
		if !validPassword(w, *body.New, name) {
			return
		}
		action = "auth.password_changed"
		_, err = tx.Exec(ctx, `WITH changed AS (UPDATE users SET password_hash=$3,updated_at=now() WHERE id=$1)
 UPDATE web_sessions SET revoked_at=now() WHERE user_id=$1 AND id<>$2 AND revoked_at IS NULL`, s.UserID, s.ID, hashPassword(*body.New))
	}
	if err == nil {
		_, err = tx.Exec(ctx, "INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,request_id) VALUES(now(),$1,$2,$3,$4)", s.UserID, name, action, w.Header().Get("X-Request-ID"))
	}
	if err != nil || tx.Commit(ctx) != nil {
		dbError(w)
		return
	}
	if !ok {
		fail(w, 400, "wrong_password", "Mật khẩu hiện tại không đúng.")
		return
	}
	w.WriteHeader(204)
}

func (l logins) updateUser(w http.ResponseWriter, r *http.Request, s session) {
	var id pgtype.UUID
	if id.Scan(r.PathValue("id")) != nil {
		invalid(w)
		return
	}
	var body struct {
		Role, Password *string
		Active         *bool `json:"is_active"`
		Unlock         bool
	}
	if !bodyJSON(w, r, &body, false) {
		return
	}
	if (body.Role != nil && *body.Role != "admin" && *body.Role != "operator") || (body.Password != nil && utf8.RuneCountInString(*body.Password) > 256) {
		invalid(w)
		return
	}
	if body.Password != nil {
		if !l.reserve(w) {
			return
		}
		defer func() { <-l.slots }()
	}
	ctx := r.Context()
	tx, err := l.api.DB.Begin(ctx)
	if err != nil {
		dbError(w)
		return
	}
	defer tx.Rollback(ctx)
	// Admin A changing B must serialize with B changing A. Check the actor again
	// after acquiring the lock, so simultaneous writes cannot remove both admins.
	if _, err = tx.Exec(ctx, "SELECT pg_advisory_xact_lock(hashtext('devyn_user_admin_edits'))"); err != nil {
		dbError(w)
		return
	}
	var authorized bool
	if err = tx.QueryRow(ctx, "SELECT EXISTS(SELECT FROM users WHERE id=$1 AND role='admin' AND is_active)", s.UserID).Scan(&authorized); err != nil {
		dbError(w)
		return
	}
	if !authorized {
		fail(w, 403, "forbidden", "Bạn không có quyền thực hiện thao tác này.")
		return
	}
	var username, role string
	var active bool
	err = tx.QueryRow(ctx, "SELECT username,role,is_active FROM users WHERE id=$1 FOR UPDATE", id).Scan(&username, &role, &active)
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Không tìm thấy người dùng.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	if id.String() == s.UserID && ((body.Role != nil && *body.Role != role) || (body.Active != nil && !*body.Active) || body.Password != nil) {
		fail(w, 409, "cannot_modify_self", "Không thể tự đổi vai trò, khóa hoặc đặt lại mật khẩu của chính mình tại đây.")
		return
	}
	var changed []string
	revoke := false
	if body.Role != nil && *body.Role != role {
		role = *body.Role
		changed = append(changed, "role")
	}
	if body.Active != nil && *body.Active != active {
		active = *body.Active
		changed = append(changed, "is_active")
		revoke = !active
	}
	var hash *string
	if body.Password != nil {
		if !validPassword(w, *body.Password, username) {
			return
		}
		value := hashPassword(*body.Password)
		hash = &value
		revoke = true
		changed = append(changed, "password_reset")
	}
	if body.Unlock {
		changed = append(changed, "unlock")
	}
	if len(changed) > 0 {
		_, err = tx.Exec(ctx, `UPDATE users SET role=$2,is_active=$3,password_hash=coalesce($4,password_hash),
 failed_login_count=CASE WHEN $5 THEN 0 ELSE failed_login_count END,locked_until=CASE WHEN $5 THEN NULL ELSE locked_until END,updated_at=now()
 WHERE id=$1`, id, role, active, hash, body.Unlock || hash != nil)
		if err == nil && revoke {
			_, err = tx.Exec(ctx, "UPDATE web_sessions SET revoked_at=now() WHERE user_id=$1 AND revoked_at IS NULL", id)
		}
		if err == nil {
			_, err = tx.Exec(ctx, `INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,target_type,target_id,details,request_id)
 SELECT now(),id,username,'user.update','user',$2,$3,$4 FROM users WHERE id=$1`, s.UserID, id.String(), map[string]any{"changed": changed, "role": role, "is_active": active}, w.Header().Get("X-Request-ID"))
		}
	}
	var out json.RawMessage
	if err == nil {
		err = tx.QueryRow(ctx, "SELECT row_to_json(u) FROM (SELECT "+publicUser+" FROM users WHERE id=$1) u", id).Scan(&out)
	}
	if err != nil || tx.Commit(ctx) != nil {
		dbError(w)
		return
	}
	write(w, 200, out)
}
