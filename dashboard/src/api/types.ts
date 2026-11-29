export type Role = "admin" | "operator";
export interface User { id: string; username: string; role: Role; is_active: boolean; locked_until: string | null; last_login_at: string | null; created_at: string }
export interface SessionInfo { user: User; csrf_token: string }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export type WorkerStatus = "online" | "offline" | "degraded" | "revoked";
export interface Worker {
  id: string; name: string; platform: "linux" | "windows"; version: string | null; hostname: string | null; status: WorkerStatus;
  health: string; degraded_reason: string | null; running_jobs: number; cpu_percent: number | null; memory_percent: number | null;
  resource_reporting_enabled: boolean; last_heartbeat_at: string | null; last_registered_at: string | null; last_ip: string | null;
  credential_issued_at: string; revoked_at: string | null; created_at: string;
}
export interface WorkerCreated extends Worker { credential: string }

export type AuthState = "importing" | "import_failed" | "unauthenticated" | "awaiting_code" | "awaiting_password" | "authorized" | "invalid";
export interface RowOperation { id: string; kind: "bulk" | "command"; action: string; status: string; job_status: string | null; error_code: string | null; updated_at: string }
export interface Account {
  group_id?: string|null; group_name?: string|null;
  restriction_term?: 'none'|'unknown'|'permanent'|'temporary'; restriction_until?: string|null;
  proxy_label?: string | null; proxy_status?: string; proxy_error?: string | null; proxy_checked_at?: string | null; proxy_latency_ms?: number | null;
  id: string; name: string; phone_masked: string | null; telegram_user_id: number | null; telegram_username: string | null;
  auth_state: AuthState; desired_state: "running" | "stopped"; connection_state: string; connection_error: string | null;
  last_active_at: string | null; assigned_worker_id: string | null; assigned_worker_name: string | null; owner_worker_id: string | null;
  row_operations?: RowOperation[]; spam_response?: string | null;
  spam_status: string; spam_checked_at: string | null; spam_error: string | null; spam_action_status: string;
  health_status: string; health_source: string; health_checked_at: string | null; health_error: string | null; flood_wait_until: string | null;
  telegram_api_configured: boolean; session_imported: boolean; has_session: boolean; pending_deletion: boolean; created_at: string;
}
export interface CommandAccepted { command_id: string; status: string }
export interface Command { id: string; type: string; status: "pending" | "delivered" | "done" | "failed" | "expired"; error_code: string | null; retry_after: number | null; result: Record<string, unknown> | null; created_at: string; completed_at: string | null }
export interface DeleteResult { status: "deleted" | "logout_requested"; telegram_session_revoked: boolean | null; command_id: string | null }

export type ContentType = "text" | "photo" | "video" | "voice" | "audio" | "sticker" | "document" | "other";
export interface RouteFilters { keywords_include: string[]; keywords_exclude: string[]; content_types: ContentType[]; include_outgoing: boolean }
export interface PostRouteConfig {delay_max_seconds?:number;managed_targets_only?:boolean;work_cluster_id?:string;work_cluster_name?:string;work_cluster_revision?:number;duplicate_count?:number;duplicate_targets?:number[];queued_count?:number;pause_reason?:string|null;batch_id?:string;batch_size?:number;unused_senders?:number;post_link:string;targets:string[];delay_seconds:number;scheduled_at:string|null;message_id?:number;queued_at?:string;checks?:{index:number;id:number|null;title:string;ok:boolean;can_send:boolean;error_code:string|null}[];verification_error?:string|null}
export interface Route {
  account_issue?:string|null;account_restriction?:string|null;account_wait_until?:string|null;
  link_config?:PostRouteConfig|null;verification_pending?:boolean;verification_error?:string|null;
  id: string; name: string; account_id: string; account_name: string | null; source_chat_ids: number[]; destination_chat_ids: number[];
  mode: "forward" | "copy"; filters: RouteFilters; priority: number; rate_per_minute: number; max_attempts: number;
  status: "stopped" | "active" | "paused"; verified: boolean; verified_at: string | null;
  verification: Record<string, { ok: boolean; can_send: boolean | null; title: string | null }> | null;
  stats: Record<string, number>; checkpoints: Record<string, number>; created_at: string; updated_at: string;
}
export interface RouteInput { name: string; account_id?: string; source_chat_ids: number[]; destination_chat_ids: number[]; mode: "forward" | "copy"; filters: RouteFilters; priority: number; rate_per_minute: number; max_attempts: number }

export type JobStatus = "pending" | "claimed" | "running" | "succeeded" | "retry_wait" | "failed" | "cancelled" | "dead_letter";
export interface Job { id: string; route_id: string; account_id: string; source_chat_id: number; message_id: number; dest_chat_id: number; status: JobStatus; priority: number; attempts: number; max_attempts: number; available_at: string; last_error_code: string | null; result: Record<string, unknown> | null; created_at: string; finished_at: string | null }
export interface QueueMetrics { by_status: Record<string, number>; oldest_pending_age_seconds: number | null; succeeded_last_5m: number; needs_attention: number }

export interface AuditEntry { id: number; occurred_at: string; actor_user_id: string | null; actor_username: string | null; action: string; target_type: string | null; target_id: string | null; ip: string | null; request_id: string | null; details: Record<string, unknown> | null }

export type Level = "info" | "warning" | "error";
export interface EventItem { key: string; ts: string; kind: "audit" | "job"; action: string; level: Level; actor: string | null; target_type: string | null; target_id: string | null; details: Record<string, unknown> | null }
export interface Cursor { audit: number; job: string; job_id?: string | null }

export interface Summary {
  workers: Record<WorkerStatus, number>;
  accounts: { total: number; authorized: number; invalid: number; connected: number; running: number };
  routes: Record<string, number>;
  jobs: QueueMetrics & { last_24h: { succeeded: number; failed: number }; series: { hour: string; succeeded: number; failed: number }[] };
  resources: { id: string; name: string; platform: string; status: WorkerStatus; cpu_percent: number | null; memory_percent: number | null; running_jobs: number; last_heartbeat_at: string | null }[];
  recent_events: EventItem[]; server_time: string;
}
export interface SystemInfo { version: string; environment: string; database_ok: boolean; encryption: { configured: boolean; keys: number }; settings: Record<string, number | boolean> }
export interface TelegramApiSettingsStatus { configured: boolean; api_id: number | null; updated_at: string | null }

export interface ClusterOutcome {account_id?:string;account_name?:string|null;ref:string;title?:string|null;status:string;error_code?:string|null;error_message?:string|null;message_id?:number|null}
/** Live run state painted on the cluster card: Run/Stop button plus per-group results. */
export interface ClusterLive {
  failed_count?:number;blocked_count?:number;uncertain_count?:number;
  run_status:string|null;running:boolean;run_id:string|null;batch_id?:string|null;
  progress_unit?:'groups'|'deliveries';completed_count:number;total_count:number;done_count:number;error_count:number;
  loop_pass?:number|null;loop_block_reason?:string|null;loop_wait_until?:string|null;
  run_started_at?:string|null;last_run_at?:string|null;outcomes:ClusterOutcome[];
}
export interface WorkClusterSummary extends Partial<ClusterLive> {cluster_type?:'forward'|'message';message_text?:string|null;message_media_id?:string|null;message_media_type?:'photo'|'video'|null;message_schedule_times?:string[];message_schedule_timezone?:string;message_schedule_enabled?:boolean;message_loop_enabled?:boolean;loop_active?:boolean;post_link?:string|null;delay_max_seconds?:number;id:string;name:string;account_count:number;target_count:number;mode:'forward'|'copy';delay_seconds:number;revision:number;created_at:string;updated_at:string}
export interface WorkCluster extends WorkClusterSummary {account_ids:string[];targets:string[];senders:{id:string;name:string}[];missing_account_ids:string[]}
export interface WorkClusterSeed {seed_key:string;name:string;senders:{id:string;name:string}[];targets:string[];mode:'copy'|'forward';delay_seconds:number;mixed_settings:boolean}
export interface WorkClusterRun {batch_id:string;created_at:string;post_link:string;account_count:number;target_count:number;active_count:number;paused_count:number;started_count:number}

export interface ClusterMessageRun {id:string;cluster_id:string;scheduled_for:string;status:string;total_commands:number;completed_commands:number;current_cycle?:number;current_pass?:number;loop_pass?:number;loop_session_id?:string|null;outcomes:{ref:string;status:string;error_code?:string|null;message_id?:number|null}[];created_at:string}
