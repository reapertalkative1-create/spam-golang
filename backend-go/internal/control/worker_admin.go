package control

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net/http"
	"strings"
	"unicode/utf8"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgtype"
	"golang.org/x/text/cases"
	"golang.org/x/text/language"
)

func newID() pgtype.UUID {
	var u pgtype.UUID
	rand.Read(u.Bytes[:])
	u.Bytes[6] = u.Bytes[6]&15 | 64
	u.Bytes[8] = u.Bytes[8]&63 | 128
	u.Valid = true
	return u
}

func workerCredential(id pgtype.UUID) (string, string) {
	raw := "tfw_" + hex.EncodeToString(id.Bytes[:]) + "." + token()
	sum := sha256.Sum256([]byte(raw))
	return raw, hex.EncodeToString(sum[:])
}

// v5 stores Python str.lower() in name_key, including multi-code-point mappings.
func workerNameKey(name string) string { return cases.Lower(language.Und).String(name) }

func cleanName(value string) (string, bool) {
	n := strings.Join(strings.Fields(value), " ")
	return n, n != "" && utf8.RuneCountInString(n) <= 64
}

// Read and validate the small request body before acquiring a connection or row lock.
type workerChange struct {
	name      *string
	platform  string
	reporting *bool
	grace     int
}

func (a API) readWorkerChange(w http.ResponseWriter, r *http.Request) (workerChange, bool) {
	change := workerChange{grace: a.WorkerGrace}
	switch r.Pattern {
	case "POST /api/workers":
		var body struct{ Name, Platform string }
		if !bodyJSON(w, r, &body, true) {
			return change, false
		}
		change.name = &body.Name
		change.platform = body.Platform
		if change.platform != "linux" && change.platform != "windows" {
			invalid(w)
			return change, false
		}
	case "PATCH /api/workers/{id}":
		var body *struct {
			Name      *string
			Reporting *bool `json:"resource_reporting_enabled"`
		}
		if !bodyJSON(w, r, &body, true) {
			return change, false
		}
		if body == nil {
			invalid(w)
			return change, false
		}
		change.name, change.reporting = body.Name, body.Reporting
	case "POST /api/workers/{id}/rotate-credential":
		var body struct {
			Grace *int `json:"grace_seconds"`
		}
		if r.ContentLength != 0 && !bodyJSON(w, r, &body, true) {
			return change, false
		}
		if body.Grace != nil {
			change.grace = *body.Grace
			if change.grace < 0 || change.grace > 3600 {
				invalid(w)
				return change, false
			}
		}
	}
	if change.name != nil {
		name, ok := cleanName(*change.name)
		if !ok {
			invalid(w)
			return change, false
		}
		change.name = &name
	}
	return change, true
}

func (a API) workerAdmin(w http.ResponseWriter, r *http.Request, s session) {
	create := r.Pattern == "POST /api/workers"
	var id pgtype.UUID
	if create {
		id = newID()
	} else if id.Scan(r.PathValue("id")) != nil {
		invalid(w)
		return
	}
	change, ok := a.readWorkerChange(w, r)
	if !ok {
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
	var name, raw, action string
	var reporting, revoked bool
	var details map[string]any
	if !create {
		err = tx.QueryRow(ctx, "SELECT name,resource_reporting_enabled,revoked_at IS NOT NULL FROM workers WHERE id=$1 FOR UPDATE", id).Scan(&name, &reporting, &revoked)
		if errors.Is(err, pgx.ErrNoRows) {
			fail(w, 404, "not_found", "Không tìm thấy worker.")
			return
		}
		if err != nil {
			dbError(w)
			return
		}
	}
	switch r.Pattern {
	case "POST /api/workers":
		name = *change.name
		var hash string
		raw, hash = workerCredential(id)
		_, err = tx.Exec(ctx, `INSERT INTO workers(id,name,name_key,platform,credential_hash,credential_issued_at,status,health,created_by,created_at,updated_at)
 VALUES($1,$2,$3,$4,$5,now(),'offline','ok',$6,now(),now())`, id, name, workerNameKey(name), change.platform, hash, s.UserID)
		action = "worker.create"
		details = map[string]any{"name": name, "platform": change.platform}
	case "PATCH /api/workers/{id}":
		var changes []string
		if change.name != nil && *change.name != name {
			name = *change.name
			changes = append(changes, "name")
		}
		clearResources := change.reporting != nil && reporting && !*change.reporting
		if change.reporting != nil && *change.reporting != reporting {
			reporting = *change.reporting
			changes = append(changes, "resource_reporting_enabled")
		}
		if len(changes) > 0 {
			_, err = tx.Exec(ctx, `UPDATE workers SET name=$2,name_key=$3,resource_reporting_enabled=$4,
 cpu_percent=CASE WHEN $5 THEN NULL ELSE cpu_percent END,memory_percent=CASE WHEN $5 THEN NULL ELSE memory_percent END,updated_at=now() WHERE id=$1`, id, name, workerNameKey(name), reporting, clearResources)
			action = "worker.update"
			details = map[string]any{"changed": changes}
		}
	case "POST /api/workers/{id}/rotate-credential":
		if revoked {
			fail(w, 409, "worker_revoked", "Worker đã bị thu hồi. Hãy tạo worker mới.")
			return
		}
		var hash string
		raw, hash = workerCredential(id)
		_, err = tx.Exec(ctx, `UPDATE workers SET previous_credential_hash=CASE WHEN $3::int>0 THEN credential_hash END,
 previous_valid_until=CASE WHEN $3::int>0 THEN now()+make_interval(secs=>$3::int) END,credential_hash=$2,credential_issued_at=now(),updated_at=now() WHERE id=$1`, id, hash, change.grace)
		action = "worker.rotate_credential"
		details = map[string]any{"grace_seconds": change.grace}
	case "POST /api/workers/{id}/revoke":
		if !revoked {
			_, err = tx.Exec(ctx, "UPDATE workers SET revoked_at=now(),status='revoked',previous_credential_hash=NULL,previous_valid_until=NULL,updated_at=now() WHERE id=$1", id)
			action = "worker.revoke"
		}
	}
	var dup *pgconn.PgError
	if errors.As(err, &dup) && dup.Code == "23505" {
		fail(w, 409, "name_taken", "Tên worker đã tồn tại.")
		return
	}
	if err == nil && action != "" {
		_, err = tx.Exec(ctx, `INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,target_type,target_id,details,request_id)
 SELECT now(),id,username,$2,'worker',$3,$4,$5 FROM users WHERE id=$1`, s.UserID, action, id.String(), details, w.Header().Get("X-Request-ID"))
	}
	var result map[string]json.RawMessage
	if err == nil {
		err = tx.QueryRow(ctx, "SELECT row_to_json(w) FROM (SELECT "+workerColumns+" FROM workers WHERE id=$2) w", a.HeartbeatSeconds, id).Scan(&result)
	}
	if err != nil || tx.Commit(ctx) != nil {
		dbError(w)
		return
	}
	if raw != "" {
		result["credential"], _ = json.Marshal(raw)
	}
	status := 200
	if create {
		status = 201
	}
	write(w, status, result)
}
