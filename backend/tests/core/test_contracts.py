"""Contract tests verifying DB schema fidelity, OpenAPI routes, and ServiceRegistry."""

from uuid import UUID, uuid4

from fastapi import Depends
from httpx import AsyncClient
import pytest

from app.core.database import Base
from app.core.registry import ServiceRegistry, StubUser
from app.db import models as _models  # noqa: F401
from app.main import create_app


def test_canonical_19_tables_and_columns_present() -> None:
    expected_tables = {
        "users": {"id", "email", "full_name", "password_hash", "role", "is_active", "created_at", "updated_at"},
        "services": {"id", "name", "display_name", "tier", "owner_team", "repository_url", "current_version", "replicas", "metadata_json", "created_at", "updated_at"},
        "service_dependencies": {"id", "source_service_id", "target_service_id", "dependency_type", "is_critical", "created_at"},
        "raw_artifacts": {"id", "artifact_type", "content_type", "storage_path", "sha256_checksum", "byte_size", "metadata_json", "created_at"},
        "incidents": {"id", "incident_key", "title", "summary", "status", "severity", "primary_service_id", "correlation_key", "scenario_id", "version", "detected_at", "resolved_at", "mttr_seconds", "created_at", "updated_at"},
        "normalized_events": {"id", "source_type", "source_system", "event_type", "service_id", "service_name", "severity", "occurred_at", "trace_id", "deployment_id", "error_signature", "message", "dedup_hash", "payload_json", "raw_artifact_id", "created_at"},
        "incident_events": {"id", "incident_id", "event_id", "correlation_reason", "correlation_score", "linked_at"},
        "investigation_runs": {"id", "incident_id", "run_number", "status", "trigger_reason", "feedback_text", "target_agents_json", "langgraph_thread_id", "started_at", "completed_at", "error_message", "created_at"},
        "agent_findings": {"id", "investigation_run_id", "agent_name", "status", "summary", "confidence", "findings_json", "relevant_services_json", "limitations_json", "follow_up_checks_json", "latency_ms", "token_usage_json", "created_at"},
        "evidence": {"id", "incident_id", "investigation_run_id", "discovered_by_agent", "source_type", "source_ref_id", "raw_artifact_id", "title", "excerpt", "metadata_json", "relevance_score", "is_contradictory", "created_at"},
        "root_cause_hypotheses": {"id", "incident_id", "investigation_run_id", "rank", "title", "description", "confidence", "confidence_basis", "supporting_evidence_ids_json", "contradicting_evidence_ids_json", "affected_service_ids_json", "status", "created_at"},
        "remediation_actions": {"id", "incident_id", "investigation_run_id", "hypothesis_id", "action_type", "target_service_id", "title", "description", "parameters_json", "parameters_sha256", "version", "risk_level", "rollback_plan_json", "expected_impact", "policy_validation_status", "policy_violations_json", "status", "created_at", "updated_at"},
        "human_approvals": {"id", "incident_id", "remediation_action_id", "action_version", "action_parameters_sha256", "decision", "decided_by_user_id", "rationale", "expires_at", "decided_at"},
        "execution_runs": {"id", "incident_id", "remediation_action_id", "approval_id", "idempotency_key", "status", "sandbox_target", "command_summary", "stdout_artifact_id", "result_json", "started_at", "completed_at", "error_message", "created_at"},
        "recovery_verifications": {"id", "incident_id", "execution_run_id", "status", "checks_json", "metrics_snapshot_json", "summary", "verified_at"},
        "stakeholder_updates": {"id", "incident_id", "audience", "channel", "title", "body_markdown", "incident_status_at_time", "generated_by", "created_at"},
        "knowledge_articles": {"id", "incident_id", "title", "summary", "root_cause_summary", "resolution_summary", "prevention_actions_json", "affected_services_json", "tags_json", "chroma_doc_ids_json", "raw_artifact_id", "is_indexed", "created_at", "updated_at"},
        "audit_logs": {"id", "incident_id", "actor_type", "actor_id", "action", "resource_type", "resource_id", "details_json", "ip_address", "prev_hash", "entry_hash", "created_at"},
        "evaluation_runs": {"id", "scenario_id", "mode", "incident_id", "ground_truth_rca", "predicted_rca", "rca_match_score", "precision_at_1", "detection_to_rca_seconds", "total_mttr_seconds", "approval_wait_seconds", "recovery_success", "details_json", "created_at"},
    }

    assert set(Base.metadata.tables.keys()) == set(expected_tables.keys())
    for table_name, expected_cols in expected_tables.items():
        actual_cols = set(Base.metadata.tables[table_name].columns.keys())
        assert actual_cols == expected_cols, f"Column mismatch on {table_name}"


@pytest.mark.asyncio
async def test_openapi_contains_all_agent_1_routes(client: AsyncClient) -> None:
    resp = await client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]

    expected_routes = {
        "/health": {"get"},
        "/metrics": {"get"},
        "/api/v1/services": {"get", "post"},
        "/api/v1/services/graph": {"get"},
        "/api/v1/services/dependencies": {"post"},
        "/api/v1/events/ingest": {"post"},
        "/api/v1/events/ingest/batch": {"post"},
        "/api/v1/scenarios": {"get"},
        "/api/v1/scenarios/{scenario_id}/trigger": {"post"},
        "/api/v1/incidents": {"get"},
        "/api/v1/incidents/{incident_id}": {"get", "patch"},
        "/api/v1/incidents/{incident_id}/events": {"get"},
        "/api/v1/artifacts/{artifact_id}": {"get"},
        "/api/v1/stream/incidents": {"get"},
    }
    for path, methods in expected_routes.items():
        assert path in paths, f"Missing route {path} in OpenAPI"
        assert methods.issubset(set(paths[path].keys())), f"Missing methods on {path}"


@pytest.mark.asyncio
async def test_service_registry_accepts_agent2_and_agent3_registrations() -> None:
    reg = ServiceRegistry()

    class CustomTrigger:
        async def start_investigation(
            self, db, incident_id: UUID, trigger_reason: str = "initial", feedback_text=None, target_agents=None
        ) -> UUID:
            return uuid4()

    class CustomAudit:
        async def log(
            self, db, *, actor_type, actor_id, action, resource_type, resource_id, incident_id=None, details=None, ip_address=None
        ) -> UUID:
            return uuid4()

    class CustomAuth:
        async def get_current_user(self, token: str, db):
            return StubUser(id=uuid4(), email="x@y.com", full_name="X", role="admin")

        def require_roles(self, *allowed_roles: str):
            async def _dep():
                return StubUser(id=uuid4(), email="x@y.com", full_name="X", role="admin")
            return Depends(_dep)

    reg.register_investigation_trigger(CustomTrigger())
    reg.register_audit_logger(CustomAudit())
    reg.register_auth_provider(CustomAuth())

    assert reg.has_custom_auth is True
    assert isinstance(await reg.investigation_trigger.start_investigation(None, uuid4()), UUID)
    assert isinstance(
        await reg.audit_logger.log(
            None,
            actor_type="system",
            actor_id="test",
            action="test",
            resource_type="incident",
            resource_id="1",
        ),
        UUID,
    )
    app = create_app()
    assert app is not None
