package control

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgtype"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/reapertalkative1-create/spam-golang/backend-go/internal/secrets"
	"log/slog"
	"net/http"
	"net/http/httputil"
	"net/url"
	"strings"
	"time"
)

const version = "0.6.0"

type API struct {
	MediaDir, InstallationID                  string
	LeaseTTL, WorkerFailureLimit, WorkerGrace int
	Box                                       *secrets.Box
	Origins                                   []string
	HeartbeatSeconds                          int
	Login                                     LoginConfig
	DB                                        *pgxpool.Pool
	IdleSeconds                               int
}
type session struct {
	ID, UserID, Role, CSRF string
	User                   json.RawMessage
}

func write(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
func fail(w http.ResponseWriter, status int, code, message string) {
	write(w, status, map[string]any{"error": map[string]string{"code": code, "message": message}, "request_id": w.Header().Get("X-Request-ID")})
}

func (a API) Handler(legacy *url.URL) http.Handler {
	m := http.NewServeMux()
	client := localClient()
	passwords := logins{a, a.Login, make(chan struct{}, 2)}
	m.HandleFunc("POST /api/auth/login", passwords.serve)
	m.HandleFunc("POST /api/auth/change-password", a.protect(false, passwords.changePassword))
	m.HandleFunc("POST /api/users", a.protect(true, passwords.createUser))
	m.HandleFunc("PATCH /api/users/{id}", a.protect(true, passwords.updateUser))
	m.HandleFunc("GET /health/live", func(w http.ResponseWriter, r *http.Request) {
		write(w, 200, map[string]string{"status": "ok", "version": version})
	})
	m.HandleFunc("GET /health/ready", func(w http.ResponseWriter, r *http.Request) {
		ctx, cancel := context.WithTimeout(r.Context(), 2*time.Second)
		defer cancel()
		if err := a.DB.Ping(ctx); err != nil {
			write(w, 503, map[string]string{"status": "degraded", "database": "down"})
			return
		}
		if legacy != nil && !a.legacyReady(ctx, legacy, client) {
			write(w, 503, map[string]string{"status": "degraded", "database": "up", "companion": "unavailable"})
			return
		}
		if a.InstallationID != "" {
			w.Header().Set("X-DEVYN-Installation", a.InstallationID)
		}
		write(w, 200, map[string]string{"status": "ok", "database": "up", "version": version})
	})
	m.HandleFunc("GET /api/work-clusters/{id}/batches/{batch}/errors", a.protect(false, a.clusterErrors))
	m.HandleFunc("GET /api/work-clusters/{id}/target-review", a.protect(true, a.review))
	m.HandleFunc("PUT /api/work-clusters/{id}/target-review", a.protect(true, a.review))
	m.HandleFunc("GET /api/auth/me", a.protect(false, func(w http.ResponseWriter, r *http.Request, s session) {
		write(w, 200, map[string]any{"user": s.User, "csrf_token": s.CSRF})
	}))
	m.HandleFunc("POST /api/auth/logout-others", a.protect(false, a.logoutOthers))
	m.HandleFunc("GET /api/settings/telegram-api", a.protect(true, a.telegramSetting))
	m.HandleFunc("PUT /api/settings/telegram-api", a.protect(true, a.telegramSetting))
	m.HandleFunc("POST /api/worker/v1/accounts/{id}/lease", a.lease)
	m.HandleFunc("POST /api/worker/v1/accounts/{id}/lease/renew", a.lease)
	m.HandleFunc("POST /api/worker/v1/accounts/{id}/lease/release", a.lease)
	if a.MediaDir != "" {
		m.HandleFunc("POST /api/work-clusters/{id}/message-media", a.protectFor(true, 2*time.Minute, a.saveMedia))
		m.HandleFunc("DELETE /api/work-clusters/{id}/message-media", a.protect(true, a.saveMedia))
		m.HandleFunc("GET /api/work-clusters/{id}/message-media", a.protect(false, a.clusterMedia))
		m.HandleFunc("GET /api/worker/v1/cluster-media/{id}", a.workerMedia)
	}
	m.HandleFunc("POST /api/workers", a.protect(true, a.workerAdmin))
	m.HandleFunc("PATCH /api/workers/{id}", a.protect(true, a.workerAdmin))
	m.HandleFunc("POST /api/workers/{id}/rotate-credential", a.protect(true, a.workerAdmin))
	m.HandleFunc("POST /api/workers/{id}/revoke", a.protect(true, a.workerAdmin))
	m.HandleFunc("GET /api/workers", a.protect(false, a.workers))
	m.HandleFunc("GET /api/workers/{id}", a.protect(false, a.worker))
	m.HandleFunc("GET /api/account-groups", a.protect(false, a.groups))
	m.HandleFunc("POST /api/account-groups", a.protect(true, a.groupChange))
	m.HandleFunc("PATCH /api/account-groups/{id}", a.protect(true, a.groupChange))
	m.HandleFunc("DELETE /api/account-groups/{id}", a.protect(true, a.groupChange))
	m.HandleFunc("POST /api/auth/logout", a.protect(false, a.logout))
	m.HandleFunc("GET /api/queue/metrics", a.protect(false, a.metrics))
	m.HandleFunc("GET /api/users/{id}", a.protect(true, a.user))
	m.HandleFunc("GET /api/users", a.protect(true, a.users))
	m.HandleFunc("GET /api/audit", a.protect(true, a.audit))
	m.HandleFunc("GET /api/ws/events", a.stream)
	m.HandleFunc("GET /api/events/recent", a.protect(false, a.events))
	m.HandleFunc("GET /api/dashboard/summary", a.protect(false, a.summary))
	m.HandleFunc("GET /api/jobs", a.protect(false, a.jobs))
	m.HandleFunc("GET /api/jobs/{id}", a.protect(false, a.job))
	if legacy != nil {
		proxy := &httputil.ReverseProxy{Transport: client.Transport, Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(legacy)
			p.Out.Host = p.In.Host
			p.Out.Header.Del("X-Real-IP")
		}, ModifyResponse: func(res *http.Response) error {
			res.Header.Del("Access-Control-Allow-Origin")
			res.Header.Del("Access-Control-Allow-Credentials")
			return nil
		}, ErrorHandler: func(w http.ResponseWriter, r *http.Request, err error) {
			fail(w, 502, "api_unreachable", "Backend chưa sẵn sàng.")
		}}
		m.HandleFunc("/api/", func(w http.ResponseWriter, r *http.Request) {
			if r.Method != http.MethodGet && r.Method != http.MethodHead && !a.legacyReady(r.Context(), legacy, client) {
				fail(w, 503, "companion_unavailable", "API tương thích chưa sẵn sàng.")
				return
			}
			proxy.ServeHTTP(w, r)
		})
	}
	workerHandler := a.workerAccess(m)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var id [16]byte
		rand.Read(id[:])
		w.Header().Set("X-Request-ID", hex.EncodeToString(id[:]))
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("Referrer-Policy", "no-referrer")
		if !a.originHeaders(w, r) {
			return
		}
		if strings.HasPrefix(r.URL.Path, "/api/worker/v1/") {
			workerHandler.ServeHTTP(w, r)
			return
		}
		m.ServeHTTP(w, r)
	})
}

const publicUser = "id,username,role,is_active,locked_until,last_login_at,created_at"

func (a API) protect(admin bool, next func(http.ResponseWriter, *http.Request, session)) http.HandlerFunc {
	return a.protectFor(admin, 5*time.Second, next)
}
func (a API) protectFor(admin bool, limit time.Duration, next func(http.ResponseWriter, *http.Request, session)) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		c, err := r.Cookie("tfcc_session")
		if err != nil || c.Value == "" {
			unauthorized(w)
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), limit)
		defer cancel()
		s, err := a.loadSession(ctx, c.Value)
		if errors.Is(err, pgx.ErrNoRows) {
			unauthorized(w)
			return
		}
		if err != nil {
			dbError(w)
			return
		}
		if admin && s.Role != "admin" {
			fail(w, 403, "forbidden", "Bạn không có quyền thực hiện thao tác này.")
			return
		}
		if r.Method != "GET" && r.Method != "HEAD" && subtle.ConstantTimeCompare([]byte(r.Header.Get("X-CSRF-Token")), []byte(s.CSRF)) != 1 {
			fail(w, 403, "csrf_failed", "Thiếu hoặc sai mã CSRF.")
			return
		}
		next(w, r.WithContext(ctx), s)
	}
}
func (a API) loadSession(parent context.Context, raw string) (session, error) {
	hash := sha256.Sum256([]byte(raw))
	var s session
	ctx, cancel := context.WithTimeout(parent, 5*time.Second)
	defer cancel()
	// Touch only sessions idle for over a minute. Never resurrect an expired session.
	err := a.DB.QueryRow(ctx, `WITH valid AS MATERIALIZED (
 SELECT s.id,s.csrf_token,s.last_seen_at,u.id AS uid,u.role,
 json_build_object('id',u.id,'username',u.username,'role',u.role,'is_active',u.is_active,
 'locked_until',u.locked_until,'last_login_at',u.last_login_at,'created_at',u.created_at) AS public_user
 FROM web_sessions s JOIN users u ON u.id=s.user_id
 WHERE s.token_hash=$1 AND u.is_active AND s.revoked_at IS NULL AND s.expires_at>now()
 AND s.last_seen_at>=now()-make_interval(secs=>$2)),
 touched AS (UPDATE web_sessions s SET last_seen_at=now() FROM valid v WHERE s.id=v.id AND s.last_seen_at<now()-interval '60 seconds' AND s.revoked_at IS NULL)
 SELECT id::text,uid::text,role,csrf_token,public_user FROM valid`, hex.EncodeToString(hash[:]), a.IdleSeconds).Scan(&s.ID, &s.UserID, &s.Role, &s.CSRF, &s.User)
	return s, err
}
func unauthorized(w http.ResponseWriter) {
	fail(w, 401, "unauthenticated", "Bạn chưa đăng nhập hoặc phiên đã hết hạn.")
}
func dbError(w http.ResponseWriter) {
	slog.Warn("database_request_failed")
	fail(w, 503, "database_unavailable", "Database chưa sẵn sàng.")
}
func (a API) logout(w http.ResponseWriter, r *http.Request, s session) {
	_, err := a.DB.Exec(r.Context(), `WITH revoked AS (UPDATE web_sessions SET revoked_at=now() WHERE id=$1 AND revoked_at IS NULL RETURNING user_id)
 INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,request_id) SELECT now(),u.id,u.username,'auth.logout',$2 FROM users u JOIN revoked ON revoked.user_id=u.id`, s.ID, w.Header().Get("X-Request-ID"))
	if err != nil {
		dbError(w)
		return
	}
	http.SetCookie(w, &http.Cookie{Name: "tfcc_session", Path: "/", MaxAge: -1, HttpOnly: true, Secure: true, SameSite: http.SameSiteLaxMode})
	w.WriteHeader(204)
}
func (a API) user(w http.ResponseWriter, r *http.Request, s session) {
	var id pgtype.UUID
	if err := id.Scan(r.PathValue("id")); err != nil {
		fail(w, 422, "validation_error", "Mã người dùng không hợp lệ.")
		return
	}
	var result json.RawMessage
	err := a.DB.QueryRow(r.Context(), "SELECT row_to_json(u) FROM (SELECT "+publicUser+" FROM users WHERE id=$1) u", id).Scan(&result)
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Không tìm thấy người dùng.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, result)
}
func (a API) metrics(w http.ResponseWriter, r *http.Request, s session) {
	metrics, err := a.queueMetrics(r.Context())
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, metrics)
}
func (a API) queueMetrics(ctx context.Context) (map[string]any, error) {
	rows, err := a.DB.Query(ctx, `SELECT status,count(*), extract(epoch FROM now()-min(created_at))::float8,
 count(*) FILTER(WHERE finished_at>=now()-interval '5 minutes') FROM forward_jobs GROUP BY status`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	counts := map[string]int{}
	for _, k := range strings.Fields("pending claimed running succeeded retry_wait failed cancelled dead_letter") {
		counts[k] = 0
	}
	var oldest *float64
	var done int
	for rows.Next() {
		var k string
		var n, recent int
		var age float64
		if err := rows.Scan(&k, &n, &age, &recent); err != nil {
			return nil, err
		}
		counts[k] = n
		if k == "pending" {
			oldest = &age
		}
		if k == "succeeded" {
			done = recent
		}
	}
	if rows.Err() != nil {
		return nil, rows.Err()
	}
	return map[string]any{"by_status": counts, "oldest_pending_age_seconds": oldest, "succeeded_last_5m": done, "needs_attention": counts["failed"] + counts["dead_letter"]}, nil
}
