package control

import (
	"context"
	"encoding/json"
	"net/http"
	"strconv"
	"time"
)

// Produce only the event metadata exposed by v5. Filtering in SQL prevents
// operator clients from observing administrator events or their details.
const auditProjection = `SELECT id AS seq,'a:'||id AS key,occurred_at AS ts,'audit' AS kind,action,actor_username AS actor,target_type,target_id,details FROM audit_logs
 WHERE ($1='admin' OR starts_with(action,'account.') OR starts_with(action,'worker.') OR starts_with(action,'route.') OR starts_with(action,'job.')) `
const jobProjection = `SELECT id AS seq,'j:'||id||':'||status||':'||to_char(updated_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US')||'+00:00' AS key,updated_at AS ts,'job' AS kind,'job.'||status AS action,NULL::text AS actor,'job' AS target_type,id::text AS target_id,
 json_build_object('route_id',route_id,'attempts',attempts,'max_attempts',max_attempts,'error',last_error_code) AS details
 FROM forward_jobs WHERE status IN ('succeeded','failed','dead_letter','retry_wait') `
const eventMerge = `), combined AS (SELECT key,ts,kind,action,actor,target_type,target_id,details FROM audits UNION ALL SELECT key,ts,kind,action,actor,target_type,target_id,details FROM jobs),
 events AS (SELECT combined.*,CASE WHEN action IN ('job.dead_letter','job.failed','account.invalidated') THEN 'error'
 WHEN action IN ('worker.offline','worker.degraded','job.retry_wait','worker.revoke','auth.login_failed','auth.account_locked','auth.login_blocked','account.lease_lost') THEN 'warning' ELSE 'info' END AS level FROM combined `
const eventArray = ` SELECT json_build_object('events',coalesce((SELECT json_agg(events ORDER BY ts,key) FROM events),'[]'::json), 'cursor',`
const recentSQL = "WITH audits AS (" + auditProjection + "ORDER BY id DESC LIMIT $2), jobs AS (" + jobProjection + "ORDER BY updated_at DESC,id DESC LIMIT $2" + eventMerge + "ORDER BY ts DESC,key DESC LIMIT $2)" + eventArray + `
 json_build_object('audit',coalesce((SELECT max(id) FROM audit_logs),0),'job',coalesce((SELECT max(ts) FROM jobs),now()),'job_id',(SELECT seq FROM jobs ORDER BY ts DESC,seq DESC LIMIT 1)))`
const afterSQL = "WITH audits AS (" + auditProjection + "AND id>$2 ORDER BY id LIMIT 100), jobs AS (" + jobProjection +
	"AND (updated_at,id)>($3::timestamptz,$4::uuid) ORDER BY updated_at,id LIMIT 100" + eventMerge + ")" + eventArray +
	`json_build_object('audit',coalesce((SELECT max(seq) FROM audits),$2),'job',coalesce((SELECT max(ts) FROM jobs),$3),'job_id',coalesce((SELECT seq FROM jobs ORDER BY ts DESC,seq DESC LIMIT 1),$4)))`

type feed struct {
	Events json.RawMessage `json:"events"`
	Cursor json.RawMessage `json:"cursor"`
}

func (a API) recent(ctx context.Context, role string, limit int) (feed, error) {
	var f feed
	err := a.DB.QueryRow(ctx, recentSQL, role, limit).Scan(&f)
	return f, err
}
func (a API) events(w http.ResponseWriter, r *http.Request, s session) {
	limit := 50
	if raw := r.URL.Query().Get("limit"); raw != "" {
		n, err := strconv.Atoi(raw)
		if err != nil {
			invalid(w)
			return
		}
		limit = max(1, min(200, n))
	}
	f, err := a.recent(r.Context(), s.Role, limit)
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, f)
}

const accountCountsSQL = `SELECT json_build_object('total',count(*),'authorized',count(*) FILTER(WHERE auth_state='authorized'),
 'invalid',count(*) FILTER(WHERE auth_state='invalid'),'running',count(*) FILTER(WHERE desired_state='running'),
 'connected',count(*) FILTER(WHERE desired_state='running' AND connection_state='connected' AND lease_worker_id IS NOT NULL AND lease_expires_at>now())) FROM telegram_accounts`
const workerSummarySQL = `WITH states AS (SELECT id,name,name_key,platform,cpu_percent,memory_percent,running_jobs,last_heartbeat_at,
 ` + workerStatus + ` AS status FROM workers)
 SELECT json_build_object('online',count(*) FILTER(WHERE status='online'),'offline',count(*) FILTER(WHERE status='offline'),
 'degraded',count(*) FILTER(WHERE status='degraded'),'revoked',count(*) FILTER(WHERE status='revoked')),
 coalesce(json_agg(json_build_object('id',id,'name',name,'platform',platform,'status',status,'running_jobs',running_jobs,
 'cpu_percent',CASE WHEN status!='offline' THEN cpu_percent END,'memory_percent',CASE WHEN status!='offline' THEN memory_percent END,
 'last_heartbeat_at',last_heartbeat_at) ORDER BY name_key) FILTER(WHERE status!='revoked'),'[]'::json) FROM states`
const seriesSQL = `WITH buckets AS (SELECT date_trunc('hour',finished_at) AS hour,count(*) FILTER(WHERE status='succeeded') AS succeeded,
 count(*) FILTER(WHERE status IN ('failed','dead_letter')) AS failed FROM forward_jobs WHERE finished_at >= date_trunc('hour',$1::timestamptz)-interval '23 hours'
 AND finished_at <= $1 GROUP BY 1), series AS (SELECT h AS hour,coalesce(succeeded,0) AS succeeded,coalesce(failed,0) AS failed
 FROM generate_series(date_trunc('hour',$1::timestamptz)-interval '23 hours',date_trunc('hour',$1::timestamptz),interval '1 hour') h LEFT JOIN buckets ON hour=h)
 SELECT json_agg(series ORDER BY hour),json_build_object('succeeded',sum(succeeded),'failed',sum(failed)) FROM series`

func (a API) summary(w http.ResponseWriter, r *http.Request, s session) {
	ctx := r.Context()
	now := time.Now().UTC()
	var workers, resources, accounts, routes, series, totals json.RawMessage
	err := a.DB.QueryRow(ctx, workerSummarySQL, a.HeartbeatSeconds).Scan(&workers, &resources)
	if err != nil {
		dbError(w)
		return
	}
	if err = a.DB.QueryRow(ctx, accountCountsSQL).Scan(&accounts); err != nil {
		dbError(w)
		return
	}
	if err = a.DB.QueryRow(ctx, "SELECT json_build_object('active',count(*) FILTER(WHERE status='active'),'paused',count(*) FILTER(WHERE status='paused'),'stopped',count(*) FILTER(WHERE status='stopped')) FROM forward_routes").Scan(&routes); err != nil {
		dbError(w)
		return
	}
	metrics, err := a.queueMetrics(ctx)
	if err != nil {
		dbError(w)
		return
	}
	if err = a.DB.QueryRow(ctx, seriesSQL, now).Scan(&series, &totals); err != nil {
		dbError(w)
		return
	}
	metrics["series"], metrics["last_24h"] = series, totals
	f, err := a.recent(ctx, s.Role, 15)
	if err != nil {
		dbError(w)
		return
	}
	write(w, 200, map[string]any{"workers": workers, "resources": resources, "accounts": accounts, "routes": routes, "jobs": metrics, "recent_events": f.Events, "server_time": now})
}
