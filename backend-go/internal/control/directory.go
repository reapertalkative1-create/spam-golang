package control

import (
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"strings"
	"unicode/utf8"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgtype"
	"golang.org/x/text/cases"
)

const workerStatus = `CASE WHEN revoked_at IS NOT NULL THEN 'revoked'
WHEN last_heartbeat_at IS NULL OR last_heartbeat_at < now()-make_interval(secs=>$1) THEN 'offline'
WHEN health='degraded' THEN 'degraded' ELSE 'online' END`
const workerColumns = "id,name,platform,version,hostname," + workerStatus + " AS status,health,degraded_reason,running_jobs,cpu_percent,memory_percent,resource_reporting_enabled,last_heartbeat_at,last_registered_at,last_ip,credential_issued_at,revoked_at,created_at"

func (a API) workers(w http.ResponseWriter, r *http.Request, s session) {
	q := r.URL.Query()
	name, status, platform := q.Get("q"), q.Get("status"), q.Get("platform")
	switch status {
	case "", "online", "degraded", "revoked", "offline":
	default:
		invalid(w)
		return
	}
	if utf8.RuneCountInString(name) > 64 || (platform != "" && platform != "linux" && platform != "windows") {
		invalid(w)
		return
	}
	a.page(w, r, "SELECT * FROM (SELECT "+workerColumns+" FROM workers WHERE strpos(name_key,$2)>0 AND ($3='' OR platform=$3)) directory WHERE ($4='' OR status=$4)", "created_at DESC,lower(name),id", []any{a.HeartbeatSeconds, workerNameKey(strings.TrimSpace(name)), platform, status}, 20)
}
func (a API) worker(w http.ResponseWriter, r *http.Request, s session) {
	var id pgtype.UUID
	if id.Scan(r.PathValue("id")) != nil {
		invalid(w)
		return
	}
	var item json.RawMessage
	err := a.DB.QueryRow(r.Context(), "SELECT row_to_json(w) FROM (SELECT "+workerColumns+" FROM workers WHERE id=$2) w", a.HeartbeatSeconds, id).Scan(&item)
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Không tìm thấy worker.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, item)
}
func (a API) groups(w http.ResponseWriter, r *http.Request, s session) {
	var items json.RawMessage
	err := a.DB.QueryRow(r.Context(), `SELECT coalesce(json_agg(json_build_object('id',id,'name',name,'count',n) ORDER BY name_key),'[]'::json)
FROM (SELECT g.id,g.name,g.name_key,count(m.account_id) n FROM account_groups g
LEFT JOIN account_group_members m ON m.group_id=g.id GROUP BY g.id) listed`).Scan(&items)
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, items)
}
func (a API) groupChange(w http.ResponseWriter, r *http.Request, s session) {
	var id pgtype.UUID
	var name, key string
	if r.Method != "POST" && id.Scan(r.PathValue("id")) != nil {
		invalid(w)
		return
	}
	if r.Method != "DELETE" {
		var body struct {
			Name string `json:"name"`
		}
		dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1024))
		dec.DisallowUnknownFields()
		if dec.Decode(&body) != nil || dec.Decode(&struct{}{}) != io.EOF || utf8.RuneCountInString(body.Name) > 64 {
			invalid(w)
			return
		}
		name = strings.Join(strings.Fields(body.Name), " ")
		key = cases.Fold().String(name)
		if name == "" || utf8.RuneCountInString(key) > 64 {
			invalid(w)
			return
		}
	}
	ctx := r.Context()
	tx, err := a.DB.Begin(ctx)
	if err != nil {
		dbError(w)
		return
	}
	defer tx.Rollback(ctx)
	status := 200
	action := "account_group.rename"
	response := map[string]any{"name": name}
	details := map[string]any{"name": name}
	switch r.Method {
	case "POST":
		status = 201
		action = "account_group.create"
		err = tx.QueryRow(ctx, "INSERT INTO account_groups(id,name,name_key) VALUES(gen_random_uuid(),$1,$2) RETURNING id", name, key).Scan(&id)
		response["count"] = 0
	case "PATCH":
		err = tx.QueryRow(ctx, "UPDATE account_groups SET name=$2,name_key=$3 WHERE id=$1 RETURNING id", id, name, key).Scan(&id)
	case "DELETE":
		action = "account_group.delete"
		err = tx.QueryRow(ctx, "SELECT id FROM account_groups WHERE id=$1 FOR UPDATE", id).Scan(&id)
		if err == nil {
			var result pgconn.CommandTag
			result, err = tx.Exec(ctx, "DELETE FROM account_group_members WHERE group_id=$1", id)
			response = map[string]any{"accounts_kept": result.RowsAffected()}
			details = response
		}
		if err == nil {
			_, err = tx.Exec(ctx, "DELETE FROM account_groups WHERE id=$1", id)
		}
	}
	var pgError *pgconn.PgError
	if errors.As(err, &pgError) && pgError.Code == "23505" {
		fail(w, 409, "name_taken", "Tên nhóm đã tồn tại.")
		return
	}
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Không tìm thấy nhóm.")
		return
	}
	if err == nil {
		_, err = tx.Exec(ctx, `INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,target_type,target_id,details,request_id)
SELECT now(),id,username,$2,'account_group',$3,$4,$5 FROM users WHERE id=$1`, s.UserID, action, id.String(), details, w.Header().Get("X-Request-ID"))
	}
	if err != nil || tx.Commit(ctx) != nil {
		dbError(w)
		return
	}
	if r.Method != "DELETE" {
		response["id"] = id.String()
	}
	write(w, status, response)
}
func (a API) logoutOthers(w http.ResponseWriter, r *http.Request, s session) {
	var n int64
	err := a.DB.QueryRow(r.Context(), `WITH revoked AS (
 UPDATE web_sessions SET revoked_at=now() WHERE user_id=$1 AND id<>$2 AND revoked_at IS NULL RETURNING expires_at),
 result AS (SELECT count(*) n FROM revoked WHERE expires_at>now()),
 audit AS (INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,details,request_id)
 SELECT now(),u.id,u.username,'auth.logout_others',json_build_object('sessions',result.n),$3 FROM users u,result WHERE u.id=$1)
 SELECT n FROM result`, s.UserID, s.ID, w.Header().Get("X-Request-ID")).Scan(&n)
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, map[string]int64{"revoked": n})
}
