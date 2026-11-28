-- Apply explicitly to a disposable staging copy after Alembic 0022.
BEGIN;
CREATE TABLE IF NOT EXISTS devyn_go_identity (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    installation_id uuid NOT NULL DEFAULT gen_random_uuid()
);
INSERT INTO devyn_go_identity(singleton) VALUES(true) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS devyn_go_target_reviews (
    cluster_id uuid PRIMARY KEY REFERENCES work_clusters(id) ON DELETE CASCADE,
    revision integer NOT NULL,
    targets jsonb NOT NULL,
    reviewed_by uuid NOT NULL,
    reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE OR REPLACE VIEW devyn_go_approved_clusters AS
SELECT r.* FROM devyn_go_target_reviews r JOIN work_clusters c ON c.id=r.cluster_id
WHERE c.revision=r.revision AND c.targets::jsonb=r.targets;
COMMIT;
