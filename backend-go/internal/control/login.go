package control

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/jackc/pgx/v5"
	"golang.org/x/crypto/argon2"
)

type LoginConfig struct {
	TTL, Threshold, Base, Cap, IPMax, Window int
	Secure                                   bool
}

func LoginSettings() (LoginConfig, error) {
	c := LoginConfig{43200, 5, 60, 900, 20, 300, true}
	for name, ptr := range map[string]*int{"SESSION_TTL_SECONDS": &c.TTL, "LOGIN_LOCK_THRESHOLD": &c.Threshold, "LOGIN_LOCK_BASE_SECONDS": &c.Base, "LOGIN_LOCK_MAX_SECONDS": &c.Cap, "LOGIN_IP_MAX_ATTEMPTS": &c.IPMax, "LOGIN_IP_WINDOW_SECONDS": &c.Window} {
		if raw := os.Getenv("TFCC_" + name); raw != "" {
			n, err := strconv.Atoi(raw)
			if err != nil || n < 1 || n > 1<<30 {
				return c, fmt.Errorf("invalid TFCC_%s", name)
			}
			*ptr = n
		}
	}
	if raw := os.Getenv("TFCC_COOKIE_SECURE"); raw != "" {
		b, err := strconv.ParseBool(raw)
		if err != nil {
			return c, errors.New("invalid cookie setting")
		}
		c.Secure = b
	}
	if os.Getenv("TFCC_ENV") == "production" && !c.Secure {
		return c, errors.New("production requires secure session cookie")
	}
	return c, nil
}
func token() string {
	b := make([]byte, 32)
	rand.Read(b)
	return base64.RawURLEncoding.EncodeToString(b)
}
func verifyPHC(password, encoded string) bool {
	p := strings.Split(encoded, "$")
	if len(p) != 6 || p[1] != "argon2id" || p[2] != "v=19" {
		return false
	}
	var m, t uint32
	var threads uint8
	if _, err := fmt.Sscanf(p[3], "m=%d,t=%d,p=%d", &m, &t, &threads); err != nil || threads < 1 || threads > 16 || m < 8*uint32(threads) || m > 128*1024 || t < 1 || t > 12 {
		return false
	}
	salt, err := base64.RawStdEncoding.DecodeString(p[4])
	if err != nil || len(salt) < 8 || len(salt) > 64 {
		return false
	}
	digest, err := base64.RawStdEncoding.DecodeString(p[5])
	if err != nil || len(digest) < 16 || len(digest) > 64 {
		return false
	}
	got := argon2.IDKey([]byte(password), salt, t, m, threads, uint32(len(digest)))
	return subtle.ConstantTimeCompare(got, digest) == 1
}

type logins struct {
	api   API
	cfg   LoginConfig
	slots chan struct{}
}

func (l logins) serve(w http.ResponseWriter, r *http.Request) {
	var body struct{ Username, Password *string }
	r.Body = http.MaxBytesReader(w, r.Body, 8192)
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.Username == nil || body.Password == nil || utf8.RuneCountInString(*body.Username) > 64 || utf8.RuneCountInString(*body.Password) > 256 {
		invalid(w)
		return
	}
	if !l.reserve(w) {
		return
	}
	defer func() { <-l.slots }()
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()
	tx, err := l.api.DB.Begin(ctx)
	if err != nil {
		dbError(w)
		return
	}
	defer tx.Rollback(ctx)
	ip, _, _ := net.SplitHostPort(r.RemoteAddr)
	// Serialize checks for a peer across transactions. Count only failed checks,
	// including failures written by the v5 API, in the configured sliding window.
	if _, err = tx.Exec(ctx, "SELECT pg_advisory_xact_lock(hashtext($1))", "devyn_login:"+ip); err != nil {
		dbError(w)
		return
	}
	var limited bool
	err = tx.QueryRow(ctx, `SELECT count(*) >= $3 FROM (SELECT 1 FROM audit_logs WHERE ip=$1 AND occurred_at>now()-make_interval(secs=>$2) AND action IN ('auth.login_failed','auth.login_blocked') AND coalesce(details->>'reason','')!='ip_rate_limit' LIMIT $3) recent`, ip, l.cfg.Window, l.cfg.IPMax).Scan(&limited)
	if err != nil {
		dbError(w)
		return
	}
	var id *string
	var username *string
	audit := func(action string, details map[string]any) error {
		_, err := tx.Exec(ctx, "INSERT INTO audit_logs (occurred_at,actor_user_id,actor_username,ip,action,request_id,details) VALUES(now(),$1::uuid,$2,$3,$4,$5,$6)", id, username, ip, action, w.Header().Get("X-Request-ID"), details)
		return err
	}
	if limited {
		if audit("auth.login_blocked", map[string]any{"reason": "ip_rate_limit"}) != nil || tx.Commit(ctx) != nil {
			dbError(w)
			return
		}
		fail(w, 429, "too_many_attempts", "Quá nhiều lần thử. Vui lòng thử lại sau.")
		return
	}
	var hash string
	var active, locked bool
	var failures int
	err = tx.QueryRow(ctx, `SELECT id::text,username,password_hash,is_active,coalesce(locked_until>now(),false),failed_login_count FROM users WHERE username=$1 FOR UPDATE`, strings.ToLower(strings.TrimSpace(*body.Username))).Scan(&id, &username, &hash, &active, &locked, &failures)
	missing := errors.Is(err, pgx.ErrNoRows)
	if err != nil && !missing {
		dbError(w)
		return
	}
	if missing || !active || locked {
		// Same Argon2id cost as the Python default. The comparison is ignored.
		hash = "$argon2id$v=19$m=65536,t=3,p=4$c3ludGhldGljLXNhbHQ$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
	}
	ok := verifyPHC(*body.Password, hash)
	if missing || !active || locked || !ok {
		reason, action := "bad_password", "auth.login_failed"
		switch {
		case missing:
			reason = "unknown_user"
		case !active:
			reason, action = "inactive", "auth.login_blocked"
		case locked:
			reason, action = "locked", "auth.login_blocked"
		}
		details := map[string]any{"reason": reason}
		if reason == "bad_password" {
			failures++
			details["failed_count"] = failures
			wait := 0
			if failures >= l.cfg.Threshold {
				wait = min(l.cfg.Base, l.cfg.Cap)
				for n := l.cfg.Threshold; n < failures && wait < l.cfg.Cap; n++ {
					wait = min(l.cfg.Cap, 2*wait)
				}
			}
			if _, err = tx.Exec(ctx, "UPDATE users SET failed_login_count=$2,locked_until=CASE WHEN $3::int>0 THEN now()+make_interval(secs=>$3::int) ELSE NULL END,updated_at=now() WHERE id=$1::uuid", id, failures, wait); err != nil {
				dbError(w)
				return
			}
			if wait > 0 && audit("auth.account_locked", map[string]any{"lock_seconds": wait}) != nil {
				dbError(w)
				return
			}
		}
		if audit(action, details) != nil || tx.Commit(ctx) != nil {
			dbError(w)
			return
		}
		fail(w, 401, "invalid_credentials", "Sai tên đăng nhập hoặc mật khẩu, hoặc tài khoản đang bị khóa tạm thời.")
		return
	}
	var user json.RawMessage
	err = tx.QueryRow(ctx, "WITH changed AS (UPDATE users SET failed_login_count=0,locked_until=NULL,last_login_at=now(),updated_at=now() WHERE id=$1::uuid RETURNING "+publicUser+") SELECT row_to_json(changed) FROM changed", id).Scan(&user)
	if err != nil {
		dbError(w)
		return
	}
	raw, csrf := token(), token()
	sum := sha256.Sum256([]byte(raw))
	agent := []rune(r.UserAgent())
	if len(agent) > 255 {
		agent = agent[:255]
	}
	_, err = tx.Exec(ctx, `INSERT INTO web_sessions(id,user_id,token_hash,csrf_token,created_at,last_seen_at,expires_at,ip,user_agent)
 VALUES(gen_random_uuid(),$1::uuid,$2,$3,now(),now(),now()+make_interval(secs=>$4),$5,nullif($6,''))`, id, hex.EncodeToString(sum[:]), csrf, l.cfg.TTL, ip, string(agent))
	if err != nil || audit("auth.login", nil) != nil || tx.Commit(ctx) != nil {
		dbError(w)
		return
	}
	http.SetCookie(w, &http.Cookie{Name: "tfcc_session", Value: raw, Path: "/", MaxAge: l.cfg.TTL, Secure: l.cfg.Secure, HttpOnly: true, SameSite: http.SameSiteLaxMode})
	write(w, 200, map[string]any{"user": user, "csrf_token": csrf})
}
