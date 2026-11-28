package control

import (
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgtype"
)

const jobFields = "id,route_id,account_id,source_chat_id,message_id,dest_chat_id,status,priority,attempts,max_attempts,available_at,last_error_code,result,created_at,finished_at"

func invalid(w http.ResponseWriter) {
	fail(w, 422, "validation_error", "Dữ liệu không hợp lệ.")
}
func positive(value string, fallback int, maximum int) (int, bool) {
	if value == "" {
		return fallback, true
	}
	parsed, err := strconv.Atoi(value)
	return parsed, err == nil && parsed >= 1 && parsed <= maximum
}

// Projection/filter/order strings are compile-time server choices. All user
// values, including pagination and literal substring searches, are parameters.
func (a API) page(w http.ResponseWriter, r *http.Request, filtered string, order string, args []any, defaultSize int) {
	q := r.URL.Query()
	page, ok := positive(q.Get("page"), 1, 1<<30)
	size, sizeOK := positive(q.Get("page_size"), defaultSize, 100)
	if !ok || !sizeOK {
		invalid(w)
		return
	}
	limit, offset := "$"+strconv.Itoa(len(args)+1), "$"+strconv.Itoa(len(args)+2)
	// NOT MATERIALIZED lets PostgreSQL use an order index for the bounded page
	// independently of the count while returning one consistent MVCC snapshot.
	query := "WITH filtered AS NOT MATERIALIZED (" + filtered + "), page AS (SELECT * FROM filtered ORDER BY " + order + " LIMIT " + limit + " OFFSET " + offset + ") SELECT (SELECT count(*) FROM filtered),coalesce((SELECT json_agg(page ORDER BY " + order + ") FROM page),'[]'::json)"
	var total int64
	var items json.RawMessage
	if err := a.DB.QueryRow(r.Context(), query, append(args, size, int64(page-1)*int64(size))...).Scan(&total, &items); err != nil {
		dbError(w)
		return
	}
	write(w, 200, map[string]any{"items": items, "total": total, "page": page, "page_size": size})
}
func (a API) users(w http.ResponseWriter, r *http.Request, s session) {
	q := r.URL.Query().Get("q")
	if utf8.RuneCountInString(q) > 32 {
		invalid(w)
		return
	}
	a.page(w, r, "SELECT "+publicUser+" FROM users WHERE strpos(username,$1)>0", "created_at DESC,username", []any{strings.ToLower(strings.TrimSpace(q))}, 20)
}
func (a API) jobs(w http.ResponseWriter, r *http.Request, s session) {
	q := r.URL.Query()
	status := q.Get("status")
	switch status {
	case "", "pending", "claimed", "running", "succeeded", "retry_wait", "failed", "cancelled", "dead_letter":
	default:
		invalid(w)
		return
	}
	args := []any{status}
	for _, key := range []string{"route_id", "account_id"} {
		value := q.Get(key)
		if value == "" {
			args = append(args, nil)
			continue
		}
		var id pgtype.UUID
		if err := id.Scan(value); err != nil {
			invalid(w)
			return
		}
		args = append(args, id)
	}
	a.page(w, r, "SELECT "+jobFields+" FROM forward_jobs WHERE ($1='' OR status=$1) AND ($2::uuid IS NULL OR route_id=$2) AND ($3::uuid IS NULL OR account_id=$3)", "created_at DESC,id", args, 50)
}
func (a API) job(w http.ResponseWriter, r *http.Request, s session) {
	var id pgtype.UUID
	if err := id.Scan(r.PathValue("id")); err != nil {
		invalid(w)
		return
	}
	var result json.RawMessage
	err := a.DB.QueryRow(r.Context(), "SELECT row_to_json(j) FROM (SELECT "+jobFields+" FROM forward_jobs WHERE id=$1) j", id).Scan(&result)
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Không tìm thấy tác vụ.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, result)
}
func (a API) audit(w http.ResponseWriter, r *http.Request, s session) {
	q := r.URL.Query()
	action, actor := q.Get("action"), q.Get("actor")
	if utf8.RuneCountInString(action) > 64 || utf8.RuneCountInString(actor) > 32 {
		invalid(w)
		return
	}
	var since *time.Time
	if value := q.Get("since"); value != "" {
		t, err := time.Parse(time.RFC3339Nano, value)
		if err != nil {
			invalid(w)
			return
		}
		since = &t
	}
	a.page(w, r, `SELECT id,occurred_at,actor_user_id,actor_username,action,target_type,target_id,ip,request_id,details FROM audit_logs WHERE
 ($1='' OR action=$1 OR (right($1,1)='.' AND starts_with(action,$1))) AND ($2='' OR actor_username=$2) AND ($3::timestamptz IS NULL OR occurred_at >= $3)`,
		"occurred_at DESC,id DESC", []any{action, strings.ToLower(strings.TrimSpace(actor)), since}, 50)
}
