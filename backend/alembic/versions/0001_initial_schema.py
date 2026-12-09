"""Initial canonical schema for all 19 War Room tables and 24 enums.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-09 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DDL_STATEMENTS = [
    "CREATE EXTENSION IF NOT EXISTS pgcrypto;",
    # Enums
    "CREATE TYPE user_role AS ENUM ('viewer', 'responder', 'approver', 'admin');",
    "CREATE TYPE service_tier AS ENUM ('tier0', 'tier1', 'tier2', 'tier3');",
    "CREATE TYPE dependency_type AS ENUM ('sync_http', 'async_queue', 'database', 'cache', 'auth', 'external');",
    "CREATE TYPE severity_level AS ENUM ('sev1', 'sev2', 'sev3', 'sev4');",
    """CREATE TYPE incident_status AS ENUM (
        'detected', 'correlating', 'investigating', 'rca_ready',
        'remediation_proposed', 'pending_approval', 'approved',
        'executing', 'verifying_recovery', 'resolved', 'closed'
    );""",
    "CREATE TYPE event_source_type AS ENUM ('alert', 'metric', 'log', 'deployment', 'security', 'trace');",
    "CREATE TYPE artifact_type AS ENUM ('raw_log', 'metric_snapshot', 'alert_payload', 'execution_output', 'postmortem_md', 'security_trace');",
    "CREATE TYPE investigation_status AS ENUM ('queued', 'running', 'completed', 'failed', 'cancelled');",
    "CREATE TYPE investigation_trigger AS ENUM ('initial', 'rejection_feedback', 'failed_recovery', 'manual');",
    """CREATE TYPE agent_name_type AS ENUM (
        'monitoring_agent', 'log_analysis_agent', 'security_agent',
        'knowledge_retrieval_agent', 'root_cause_agent',
        'remediation_agent', 'communication_agent'
    );""",
    "CREATE TYPE agent_run_status AS ENUM ('pending', 'running', 'completed', 'failed', 'skipped');",
    "CREATE TYPE evidence_source_type AS ENUM ('metric', 'log', 'alert', 'deployment', 'security', 'knowledge_article', 'topology');",
    "CREATE TYPE hypothesis_status AS ENUM ('proposed', 'accepted', 'rejected', 'superseded');",
    """CREATE TYPE remediation_action_type AS ENUM (
        'rollback_deployment', 'restart_service', 'scale_replicas',
        'adjust_db_pool', 'flush_cache', 'enable_rate_limit',
        'block_ip_range', 'toggle_feature_flag'
    );""",
    "CREATE TYPE risk_level AS ENUM ('low', 'medium', 'high', 'critical');",
    "CREATE TYPE policy_status AS ENUM ('pending', 'passed', 'failed');",
    """CREATE TYPE remediation_status AS ENUM (
        'proposed', 'pending_approval', 'approved', 'rejected',
        'expired', 'executing', 'executed', 'failed', 'rolled_back'
    );""",
    "CREATE TYPE approval_decision AS ENUM ('approved', 'rejected');",
    "CREATE TYPE execution_status AS ENUM ('queued', 'running', 'succeeded', 'failed', 'rolled_back');",
    "CREATE TYPE verification_status AS ENUM ('pending', 'passed', 'failed', 'inconclusive');",
    "CREATE TYPE comm_audience AS ENUM ('executive', 'engineering', 'customer_status');",
    "CREATE TYPE comm_channel AS ENUM ('war_room', 'status_page', 'slack_sim', 'email_sim');",
    "CREATE TYPE audit_actor_type AS ENUM ('user', 'agent', 'system');",
    "CREATE TYPE evaluation_mode AS ENUM ('agent_assisted', 'manual_baseline');",
    # 1. users
    """CREATE TABLE users (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        email VARCHAR(255) NOT NULL UNIQUE,
        full_name VARCHAR(255) NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        role user_role NOT NULL DEFAULT 'viewer',
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    # 2. services
    """CREATE TABLE services (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        name VARCHAR(120) NOT NULL UNIQUE,
        display_name VARCHAR(200) NOT NULL,
        tier service_tier NOT NULL DEFAULT 'tier1',
        owner_team VARCHAR(120) NOT NULL,
        repository_url VARCHAR(500),
        current_version VARCHAR(64) NOT NULL DEFAULT '1.0.0',
        replicas INTEGER NOT NULL DEFAULT 2 CHECK (replicas >= 0),
        metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    # 3. service_dependencies
    """CREATE TABLE service_dependencies (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        source_service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
        target_service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
        dependency_type dependency_type NOT NULL DEFAULT 'sync_http',
        is_critical BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_service_dep UNIQUE (source_service_id, target_service_id, dependency_type),
        CONSTRAINT ck_no_self_dep CHECK (source_service_id <> target_service_id)
    );""",
    "CREATE INDEX idx_service_deps_source ON service_dependencies(source_service_id);",
    "CREATE INDEX idx_service_deps_target ON service_dependencies(target_service_id);",
    # 4. raw_artifacts
    """CREATE TABLE raw_artifacts (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        artifact_type artifact_type NOT NULL,
        content_type VARCHAR(120) NOT NULL DEFAULT 'application/json',
        storage_path VARCHAR(500) NOT NULL UNIQUE,
        sha256_checksum CHAR(64) NOT NULL,
        byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
        metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_raw_artifacts_sha256 ON raw_artifacts(sha256_checksum);",
    # 5. incidents
    """CREATE TABLE incidents (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_key VARCHAR(32) NOT NULL UNIQUE,
        title VARCHAR(300) NOT NULL,
        summary TEXT NOT NULL DEFAULT '',
        status incident_status NOT NULL DEFAULT 'detected',
        severity severity_level NOT NULL DEFAULT 'sev2',
        primary_service_id UUID REFERENCES services(id) ON DELETE SET NULL,
        correlation_key VARCHAR(255) NOT NULL,
        scenario_id VARCHAR(64),
        version INTEGER NOT NULL DEFAULT 1,
        detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        resolved_at TIMESTAMPTZ,
        mttr_seconds INTEGER CHECK (mttr_seconds IS NULL OR mttr_seconds >= 0),
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_incidents_status ON incidents(status);",
    "CREATE INDEX idx_incidents_severity ON incidents(severity);",
    "CREATE INDEX idx_incidents_correlation_key ON incidents(correlation_key);",
    "CREATE INDEX idx_incidents_detected_at ON incidents(detected_at DESC);",
    # 6. normalized_events
    """CREATE TABLE normalized_events (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        source_type event_source_type NOT NULL,
        source_system VARCHAR(100) NOT NULL,
        event_type VARCHAR(120) NOT NULL,
        service_id UUID REFERENCES services(id) ON DELETE SET NULL,
        service_name VARCHAR(120) NOT NULL,
        severity severity_level NOT NULL DEFAULT 'sev3',
        occurred_at TIMESTAMPTZ NOT NULL,
        trace_id VARCHAR(128),
        deployment_id VARCHAR(128),
        error_signature VARCHAR(255),
        message TEXT NOT NULL,
        dedup_hash CHAR(64) NOT NULL UNIQUE,
        payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        raw_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_norm_events_service_time ON normalized_events(service_id, occurred_at DESC);",
    "CREATE INDEX idx_norm_events_trace ON normalized_events(trace_id) WHERE trace_id IS NOT NULL;",
    "CREATE INDEX idx_norm_events_deploy ON normalized_events(deployment_id) WHERE deployment_id IS NOT NULL;",
    "CREATE INDEX idx_norm_events_err_sig ON normalized_events(error_signature) WHERE error_signature IS NOT NULL;",
    # 7. incident_events
    """CREATE TABLE incident_events (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        event_id UUID NOT NULL REFERENCES normalized_events(id) ON DELETE CASCADE,
        correlation_reason VARCHAR(120) NOT NULL,
        correlation_score NUMERIC(4,3) NOT NULL CHECK (correlation_score >= 0 AND correlation_score <= 1),
        linked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_incident_event UNIQUE (incident_id, event_id)
    );""",
    "CREATE INDEX idx_incident_events_incident ON incident_events(incident_id);",
    # 8. investigation_runs
    """CREATE TABLE investigation_runs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        run_number INTEGER NOT NULL CHECK (run_number >= 1),
        status investigation_status NOT NULL DEFAULT 'queued',
        trigger_reason investigation_trigger NOT NULL DEFAULT 'initial',
        feedback_text TEXT,
        target_agents_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        langgraph_thread_id VARCHAR(128) NOT NULL,
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        error_message TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_investigation_run_num UNIQUE (incident_id, run_number)
    );""",
    "CREATE INDEX idx_inv_runs_incident ON investigation_runs(incident_id);",
    # 9. agent_findings
    """CREATE TABLE agent_findings (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
        agent_name agent_name_type NOT NULL,
        status agent_run_status NOT NULL DEFAULT 'pending',
        summary TEXT NOT NULL DEFAULT '',
        confidence NUMERIC(4,3) NOT NULL DEFAULT 0.000 CHECK (confidence >= 0 AND confidence <= 1),
        findings_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        relevant_services_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        limitations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        follow_up_checks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        latency_ms INTEGER CHECK (latency_ms IS NULL OR latency_ms >= 0),
        token_usage_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_run_agent UNIQUE (investigation_run_id, agent_name)
    );""",
    # 10. evidence
    """CREATE TABLE evidence (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
        discovered_by_agent agent_name_type NOT NULL,
        source_type evidence_source_type NOT NULL,
        source_ref_id VARCHAR(255) NOT NULL,
        raw_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
        title VARCHAR(300) NOT NULL,
        excerpt TEXT NOT NULL,
        metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        relevance_score NUMERIC(4,3) NOT NULL DEFAULT 0.500 CHECK (relevance_score >= 0 AND relevance_score <= 1),
        is_contradictory BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_evidence_incident ON evidence(incident_id);",
    "CREATE INDEX idx_evidence_run ON evidence(investigation_run_id);",
    # 11. root_cause_hypotheses
    """CREATE TABLE root_cause_hypotheses (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
        rank INTEGER NOT NULL CHECK (rank >= 1),
        title VARCHAR(300) NOT NULL,
        description TEXT NOT NULL,
        confidence NUMERIC(4,3) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
        confidence_basis TEXT NOT NULL,
        supporting_evidence_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        contradicting_evidence_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        affected_service_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        status hypothesis_status NOT NULL DEFAULT 'proposed',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_run_hypothesis_rank UNIQUE (investigation_run_id, rank)
    );""",
    "CREATE INDEX idx_hypotheses_incident ON root_cause_hypotheses(incident_id);",
    # 12. remediation_actions
    """CREATE TABLE remediation_actions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        investigation_run_id UUID NOT NULL REFERENCES investigation_runs(id) ON DELETE CASCADE,
        hypothesis_id UUID NOT NULL REFERENCES root_cause_hypotheses(id) ON DELETE RESTRICT,
        action_type remediation_action_type NOT NULL,
        target_service_id UUID NOT NULL REFERENCES services(id) ON DELETE RESTRICT,
        title VARCHAR(300) NOT NULL,
        description TEXT NOT NULL,
        parameters_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        parameters_sha256 CHAR(64) NOT NULL,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
        risk_level risk_level NOT NULL DEFAULT 'medium',
        rollback_plan_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        expected_impact TEXT NOT NULL,
        policy_validation_status policy_status NOT NULL DEFAULT 'pending',
        policy_violations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        status remediation_status NOT NULL DEFAULT 'proposed',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_remediations_incident ON remediation_actions(incident_id);",
    "CREATE INDEX idx_remediations_status ON remediation_actions(status);",
    # 13. human_approvals
    """CREATE TABLE human_approvals (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        remediation_action_id UUID NOT NULL REFERENCES remediation_actions(id) ON DELETE CASCADE,
        action_version INTEGER NOT NULL,
        action_parameters_sha256 CHAR(64) NOT NULL,
        decision approval_decision NOT NULL,
        decided_by_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
        rationale TEXT NOT NULL,
        expires_at TIMESTAMPTZ NOT NULL,
        decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_approvals_remediation ON human_approvals(remediation_action_id);",
    # 14. execution_runs
    """CREATE TABLE execution_runs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        remediation_action_id UUID NOT NULL REFERENCES remediation_actions(id) ON DELETE RESTRICT,
        approval_id UUID NOT NULL REFERENCES human_approvals(id) ON DELETE RESTRICT,
        idempotency_key VARCHAR(128) NOT NULL UNIQUE,
        status execution_status NOT NULL DEFAULT 'queued',
        sandbox_target VARCHAR(200) NOT NULL,
        command_summary TEXT NOT NULL,
        stdout_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
        result_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        error_message TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_executions_incident ON execution_runs(incident_id);",
    # 15. recovery_verifications
    """CREATE TABLE recovery_verifications (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        execution_run_id UUID NOT NULL REFERENCES execution_runs(id) ON DELETE CASCADE,
        status verification_status NOT NULL DEFAULT 'pending',
        checks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        metrics_snapshot_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        summary TEXT NOT NULL DEFAULT '',
        verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_verifications_incident ON recovery_verifications(incident_id);",
    # 16. stakeholder_updates
    """CREATE TABLE stakeholder_updates (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
        audience comm_audience NOT NULL,
        channel comm_channel NOT NULL DEFAULT 'war_room',
        title VARCHAR(300) NOT NULL,
        body_markdown TEXT NOT NULL,
        incident_status_at_time incident_status NOT NULL,
        generated_by VARCHAR(100) NOT NULL DEFAULT 'communication_agent',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_comms_incident ON stakeholder_updates(incident_id, created_at DESC);",
    # 17. knowledge_articles
    """CREATE TABLE knowledge_articles (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID REFERENCES incidents(id) ON DELETE SET NULL,
        title VARCHAR(300) NOT NULL,
        summary TEXT NOT NULL,
        root_cause_summary TEXT NOT NULL,
        resolution_summary TEXT NOT NULL,
        prevention_actions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        affected_services_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        tags_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        chroma_doc_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
        raw_artifact_id UUID REFERENCES raw_artifacts(id) ON DELETE SET NULL,
        is_indexed BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_knowledge_incident ON knowledge_articles(incident_id);",
    # 18. audit_logs
    """CREATE TABLE audit_logs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        incident_id UUID REFERENCES incidents(id) ON DELETE SET NULL,
        actor_type audit_actor_type NOT NULL,
        actor_id VARCHAR(128) NOT NULL,
        action VARCHAR(120) NOT NULL,
        resource_type VARCHAR(80) NOT NULL,
        resource_id VARCHAR(128) NOT NULL,
        details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        ip_address VARCHAR(64),
        prev_hash CHAR(64) NOT NULL,
        entry_hash CHAR(64) NOT NULL UNIQUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_audit_incident_time ON audit_logs(incident_id, created_at DESC);",
    "CREATE INDEX idx_audit_created_at ON audit_logs(created_at DESC);",
    # 19. evaluation_runs
    """CREATE TABLE evaluation_runs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        scenario_id VARCHAR(64) NOT NULL,
        mode evaluation_mode NOT NULL,
        incident_id UUID REFERENCES incidents(id) ON DELETE SET NULL,
        ground_truth_rca TEXT NOT NULL,
        predicted_rca TEXT NOT NULL,
        rca_match_score NUMERIC(4,3) NOT NULL CHECK (rca_match_score >= 0 AND rca_match_score <= 1),
        precision_at_1 BOOLEAN NOT NULL DEFAULT FALSE,
        detection_to_rca_seconds INTEGER NOT NULL CHECK (detection_to_rca_seconds >= 0),
        total_mttr_seconds INTEGER NOT NULL CHECK (total_mttr_seconds >= 0),
        approval_wait_seconds INTEGER NOT NULL DEFAULT 0 CHECK (approval_wait_seconds >= 0),
        recovery_success BOOLEAN NOT NULL DEFAULT FALSE,
        details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );""",
    "CREATE INDEX idx_eval_scenario ON evaluation_runs(scenario_id, mode);",
]


DROP_TABLES = [
    "evaluation_runs",
    "audit_logs",
    "knowledge_articles",
    "stakeholder_updates",
    "recovery_verifications",
    "execution_runs",
    "human_approvals",
    "remediation_actions",
    "root_cause_hypotheses",
    "evidence",
    "agent_findings",
    "investigation_runs",
    "incident_events",
    "normalized_events",
    "incidents",
    "raw_artifacts",
    "service_dependencies",
    "services",
    "users",
]

DROP_TYPES = [
    "evaluation_mode",
    "audit_actor_type",
    "comm_channel",
    "comm_audience",
    "verification_status",
    "execution_status",
    "approval_decision",
    "remediation_status",
    "policy_status",
    "risk_level",
    "remediation_action_type",
    "hypothesis_status",
    "evidence_source_type",
    "agent_run_status",
    "agent_name_type",
    "investigation_trigger",
    "investigation_status",
    "artifact_type",
    "event_source_type",
    "incident_status",
    "severity_level",
    "dependency_type",
    "service_tier",
    "user_role",
]


def upgrade() -> None:
    for stmt in DDL_STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    for table in DROP_TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
    for enum_name in DROP_TYPES:
        op.execute(f"DROP TYPE IF EXISTS {enum_name} CASCADE;")
