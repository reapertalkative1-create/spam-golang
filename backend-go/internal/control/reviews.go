package control

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"strconv"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgtype"
)

type targetReview struct {
	Revision int      `json:"revision"`
	Targets  []string `json:"targets"`
	Token    string   `json:"review_token"`
	Approved bool     `json:"approved"`
}

func (a API) review(w http.ResponseWriter, r *http.Request, s session) {
	var id pgtype.UUID
	if id.Scan(r.PathValue("id")) != nil {
		fail(w, 422, "validation_error", "Mã cụm không hợp lệ.")
		return
	}
	ctx := r.Context()
	tx, err := a.DB.Begin(ctx)
	if err != nil {
		dbError(w)
		return
	}
	defer tx.Rollback(ctx)
	var result targetReview
	// Serialize changes to the cluster and its confirmation in the same order.
	err = tx.QueryRow(ctx, "SELECT revision,targets FROM work_clusters WHERE id=$1 FOR UPDATE", id).Scan(&result.Revision, &result.Targets)
	if errors.Is(err, pgx.ErrNoRows) {
		fail(w, 404, "not_found", "Không tìm thấy cụm.")
		return
	}
	if err != nil {
		dbError(w)
		return
	}
	err = tx.QueryRow(ctx, "SELECT EXISTS(SELECT FROM devyn_go_approved_clusters WHERE cluster_id=$1)", id).Scan(&result.Approved)
	if err != nil {
		dbError(w)
		return
	}
	targets, err := json.Marshal(result.Targets)
	if err != nil {
		dbError(w)
		return
	}
	hash := sha256.Sum256([]byte(id.String() + "|" + strconv.Itoa(result.Revision) + "|" + string(targets)))
	result.Token = hex.EncodeToString(hash[:])
	if r.Method == "PUT" {
		var body struct {
			Approved *bool  `json:"approved"`
			Token    string `json:"review_token"`
		}
		decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1024))
		decoder.DisallowUnknownFields()
		if decoder.Decode(&body) != nil || decoder.Decode(&struct{}{}) != io.EOF || body.Approved == nil {
			fail(w, 422, "validation_error", "Cần lựa chọn xác nhận hoặc thu hồi.")
			return
		}
		if result.Token != body.Token {
			fail(w, 409, "cluster_changed", "Danh sách đã thay đổi. Mở lại để kiểm tra.")
			return
		}
		if *body.Approved && len(result.Targets) == 0 {
			fail(w, 422, "no_targets", "Cụm chưa có nhóm nhận.")
			return
		}
		if *body.Approved != result.Approved {
			action := "work_cluster.review_revoke"
			if *body.Approved {
				action = "work_cluster.review_confirm"
				_, err = tx.Exec(ctx, `INSERT INTO devyn_go_target_reviews(cluster_id,revision,targets,reviewed_by)
VALUES($1,$2,$3::jsonb,$4) ON CONFLICT(cluster_id) DO UPDATE SET revision=excluded.revision,
targets=excluded.targets,reviewed_by=excluded.reviewed_by,reviewed_at=clock_timestamp()`, id, result.Revision, string(targets), s.UserID)
			} else {
				_, err = tx.Exec(ctx, "DELETE FROM devyn_go_target_reviews WHERE cluster_id=$1", id)
			}
			if err == nil {
				_, err = tx.Exec(ctx, `INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,target_type,target_id,request_id)
SELECT now(),id,username,$2,'work_cluster',$3,$4 FROM users WHERE id=$1`, s.UserID, action, id.String(), w.Header().Get("X-Request-ID"))
			}
			if err != nil {
				dbError(w)
				return
			}
			result.Approved = *body.Approved
		}
	}
	if err = tx.Commit(ctx); err != nil {
		dbError(w)
		return
	}
	write(w, 200, result)
}
