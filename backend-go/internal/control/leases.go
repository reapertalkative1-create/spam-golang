package control

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgtype"
)

func (a API) lease(w http.ResponseWriter, r *http.Request) {
	worker := r.Context().Value(workerContextKey{}).(workerIdentity)
	var id pgtype.UUID
	if id.Scan(r.PathValue("id")) != nil {
		invalid(w)
		return
	}
	var body struct {
		Epoch int `json:"epoch"`
	}
	acquire := r.Pattern == "POST /api/worker/v1/accounts/{id}/lease"
	if !acquire {
		dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1024))
		if dec.Decode(&body) != nil || dec.Decode(&struct{}{}) != io.EOF || body.Epoch < 1 {
			invalid(w)
			return
		}
	}
	ctx, cancel := context.WithTimeout(r.Context(), 4*time.Second)
	defer cancel()
	if r.Pattern == "POST /api/worker/v1/accounts/{id}/lease/release" {
		_, err := a.DB.Exec(ctx, `UPDATE telegram_accounts SET lease_worker_id=NULL,lease_expires_at=NULL,connection_state='disconnected',updated_at=now()
 WHERE id=$1 AND lease_worker_id=$2 AND lease_epoch=$3`, id, worker.ID, body.Epoch)
		if err != nil {
			dbError(w)
			return
		}
		w.WriteHeader(204)
		return
	}
	tx, err := a.DB.Begin(ctx)
	if err != nil {
		dbError(w)
		return
	}
	defer tx.Rollback(ctx)
	// Acquire the assignment lock first, matching the Python account owner boundary.
	var owned bool
	err = tx.QueryRow(ctx, "SELECT true FROM telegram_accounts WHERE id=$1 AND assigned_worker_id=$2 FOR UPDATE", id, worker.ID).Scan(&owned)
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Tài khoản không tồn tại hoặc không được gán cho worker này.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	if acquire {
		err = tx.QueryRow(ctx, `UPDATE telegram_accounts SET lease_worker_id=$2,lease_epoch=lease_epoch+1,
 lease_expires_at=now()+make_interval(secs=>$3),updated_at=now() WHERE id=$1
 AND (lease_worker_id IS NULL OR lease_expires_at<=now() OR lease_worker_id=$2)
 AND (NOT pending_deletion OR EXISTS(SELECT FROM worker_commands WHERE account_id=$1 AND worker_id=$2
 AND type='logout' AND status IN ('pending','delivered') AND expires_at>now())) RETURNING lease_epoch`, id, worker.ID, a.LeaseTTL).Scan(&body.Epoch)
		if errors.Is(err, pgx.ErrNoRows) {
			fail(w, 409, "lease_held", "Session đang được worker khác sử dụng.")
			return
		}
		if err == nil {
			_, err = tx.Exec(ctx, `INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,target_type,target_id,details,request_id)
 VALUES(now(),$1,left('worker:'||$2,32),'account.lease_acquired','account',$3,json_build_object('epoch',$4::integer),$5)`, worker.ID, worker.Name, id.String(), body.Epoch, w.Header().Get("X-Request-ID"))
		}
	} else {
		tag, e := tx.Exec(ctx, `UPDATE telegram_accounts SET lease_expires_at=now()+make_interval(secs=>$4),updated_at=now()
 WHERE id=$1 AND lease_worker_id=$2 AND lease_epoch=$3 AND lease_expires_at>now() AND NOT pending_deletion`, id, worker.ID, body.Epoch, a.LeaseTTL)
		err = e
		if err == nil && tag.RowsAffected() == 0 {
			fail(w, 409, "lease_invalid", "Worker không còn giữ quyền sở hữu session này.")
			return
		}
	}
	if err != nil || tx.Commit(ctx) != nil {
		dbError(w)
		return
	}
	write(w, 200, map[string]int{"epoch": body.Epoch, "ttl_seconds": a.LeaseTTL})
}
