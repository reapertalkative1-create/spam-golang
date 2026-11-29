package control

import (
	"encoding/json"
	"net/http"

	"github.com/jackc/pgx/v5/pgtype"
)

// Count the latest result per route and destination. A route can also fail
// during preparation, before any delivery exists, so report those separately.
const clusterErrorsSQL = `
WITH routes AS MATERIALIZED (
  SELECT id, link_config->>'start_error_code' AS start_error
  FROM forward_routes
  WHERE link_config->>'work_cluster_id'=$1 AND link_config->>'batch_id'=$2
), latest AS (
  SELECT DISTINCT ON (j.route_id, j.dest_chat_id)
         j.status, j.last_error_code
  FROM forward_jobs j JOIN routes r ON r.id=j.route_id
  ORDER BY j.route_id, j.dest_chat_id, j.created_at DESC, j.id DESC
), issues AS (
  SELECT coalesce(nullif(last_error_code,''),'unknown') AS code, 'delivery' AS scope
  FROM latest WHERE status IN ('failed','dead_letter','retry_wait')
  UNION ALL
  SELECT start_error, 'route' FROM routes WHERE nullif(start_error,'') IS NOT NULL
), counts AS (
  SELECT code,scope,count(*) AS count FROM issues GROUP BY code,scope
)
SELECT EXISTS(SELECT 1 FROM routes),
       coalesce(json_agg(counts ORDER BY count DESC,scope,code),'[]'::json) FROM counts`

func (a API) clusterErrors(w http.ResponseWriter, r *http.Request, _ session) {
	cluster, ok := uuidPath(w, r)
	if !ok {
		return
	}
	var batch pgtype.UUID
	if err := batch.Scan(r.PathValue("batch")); err != nil {
		invalid(w)
		return
	}
	var found bool
	var issues json.RawMessage
	if err := a.DB.QueryRow(r.Context(), clusterErrorsSQL, cluster.String(), batch.String()).Scan(&found, &issues); err != nil {
		dbError(w)
		return
	}
	if !found {
		fail(w, 404, "batch_not_found", "Không tìm thấy lượt này trong cụm.")
		return
	}
	write(w, 200, map[string]any{"issues": issues})
}
