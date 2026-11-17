import json
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1 import production_optimization as api
from app.models.etl import Dataset, DatasetImport
from app.services.assistant_evidence import canonical_queries, collect_evidence, EvidenceQueryError
from app.services.production_optimization import create_optimization_run, execute_optimization_run
from test_production_optimization import make_session, seed_optimization_dataset


def test_assistant_sends_active_dataset_plan_and_history(monkeypatch):
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        execute_optimization_run(db, run.id)
        sent = {}

        def fake_open(request, timeout):
            sent.update(json.loads(request.data))
            return BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps({"queries": [{"table": "optimization_machine_plans", "columns": ["machine_code", "utilization_pct"], "order_by": "utilization_pct", "direction": "desc"}]})}}], "model": "test"}).encode())

        monkeypatch.setattr(api, "urlopen", fake_open)
        monkeypatch.setattr(api, "get_settings", lambda: SimpleNamespace(openrouter_api_key="test", openrouter_model="test"))
        response = api.ask_assistant(api.ScenarioQuestion(dataset_id=dataset.id, run_id=run.id, question="¿Y la máquina?", history=[api.ConversationMessage(role="user", content="Pregunta anterior")]), db)
        assert "tablas_normalizadas" not in json.dumps(sent)
        assert "input_snapshot" not in json.dumps(sent)
        assert "tablas_normalizadas" not in json.dumps(sent)
        assert sent["messages"][-2]["content"] == "Pregunta anterior: Pregunta anterior"
        assert response["evidence"][0]["source"] == "optimization_machine_plans"
        assert response["evidence"][0]["rows"][0]["machine_code"] == "MX"
        assert response["evidence"][0]["rows"][0]["utilization_pct"] == run.machine_plans[0].utilization_pct



def test_assistant_rejects_stale_dataset_and_run_before_provider_call(monkeypatch):
    with make_session() as db:
        old = seed_optimization_dataset(db)
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        old.is_active = False
        new_import = DatasetImport(id=uuid4(), original_filename="new.xlsx", stored_path="/tmp/new", sha256="e" * 64, file_size_bytes=1, status="succeeded", phase="completed", progress_rows=0, source_metadata={})
        new = Dataset(id=uuid4(), source_import=new_import, version="v2", is_active=True)
        db.add(new)
        db.commit()
        monkeypatch.setattr(api, "urlopen", lambda *args, **kwargs: pytest.fail("provider called"))
        with pytest.raises(HTTPException) as stale:
            api.ask_assistant(api.ScenarioQuestion(dataset_id=old.id, question="Hola"), db)
        assert stale.value.status_code == 409
        with pytest.raises(HTTPException) as mismatch:
            api.ask_assistant(api.ScenarioQuestion(dataset_id=new.id, run_id=run.id, question="Hola"), db)
        assert mismatch.value.status_code == 409


def test_aggregation_is_computed_from_selected_run_and_source_is_scoped():
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        execute_optimization_run(db, run.id)
        query = {"table": "optimization_product_plans", "columns": [], "aggregate": {"operation": "sum", "column": "production"}}
        evidence = collect_evidence(db, dataset.id, run, [query])
        assert evidence[0]["rows"][0]["valor"] == Decimal("240")
        assert evidence[0]["aggregation"]["operation"] == "sum"
        assert collect_evidence(db, uuid4(), None, [{"table": "products"}])[0]["rows"] == []
        assert collect_evidence(db, dataset.id, None, [query])[0]["note"]


def test_forbidden_query_and_columns_are_rejected():
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        for query in [{"table": "users"}, {"table": "products", "columns": ["dataset_id"]}, {"table": "products", "filters": {"dataset_id": str(dataset.id)}}]:
            with pytest.raises(EvidenceQueryError):
                collect_evidence(db, dataset.id, None, [query])


def test_machine_utilization_question_is_consistent_and_does_not_use_model(monkeypatch):
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        execute_optimization_run(db, run.id)
        monkeypatch.setattr(api, "urlopen", lambda *args, **kwargs: pytest.fail("provider called"))
        question = "¿Qué máquinas tienen mayor utilización en el plan?"
        request = api.ScenarioQuestion(dataset_id=dataset.id, run_id=run.id, question=question)
        first = api.ask_assistant(request, db)
        second = api.ask_assistant(request, db)
        assert first == second
        assert first["evidence"][0]["aggregation"] == {"operation": "avg", "column": "utilization_pct"}
        assert first["evidence"][0]["rows"][0]["valor"] == sum(row.utilization_pct for row in run.machine_plans) / len(run.machine_plans)
        assert "promedio aritmético" in first["answer"]
        no_run = api.ask_assistant(api.ScenarioQuestion(dataset_id=dataset.id, question=question), db)
        assert "Selecciona un plan" in no_run["answer"]
        assert no_run["evidence"][0]["rows"] == []


def test_specific_period_or_peak_is_not_replaced_by_general_rule():
    assert canonical_queries("¿Qué máquinas tienen mayor utilización en el plan?") is not None
    assert canonical_queries("¿Qué máquinas tienen mayor utilización en el período 1?") is None
    assert canonical_queries("¿Cuál fue la utilización máxima de las máquinas?") is None


@pytest.mark.parametrize("question", ["Que maquina tiene mas cola para poder comprar una más", "¿Dónde hay más tiempo de espera?", "¿Qué máquina conviene comprar?"])
def test_missing_queue_and_investment_data_do_not_return_utilization(question, monkeypatch):
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        monkeypatch.setattr(api, "urlopen", lambda *args, **kwargs: pytest.fail("provider called"))
        response = api.ask_assistant(api.ScenarioQuestion(dataset_id=dataset.id, question=question), db)
        assert response["evidence"] == []
        assert "No puedo" in response["answer"] or "No hay" in response["answer"]


def test_persisted_interpretation_reuses_query_but_reads_current_database(monkeypatch):
    from app.models import domain
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        calls = []
        def fake_open(request, timeout):
            calls.append(1)
            return BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps({"status": "data", "queries": [{"table": "products"}]})}}]}).encode())
        monkeypatch.setattr(api, "urlopen", fake_open)
        monkeypatch.setattr(api, "get_settings", lambda: SimpleNamespace(openrouter_api_key="test", openrouter_model="test"))
        question = "¿Cuáles son todos los productos del dataset activo?"
        request = api.ScenarioQuestion(dataset_id=dataset.id, question=question)
        first = api.ask_assistant(request, db)
        db.commit()
        # Persist the interpretation across sessions, not the answer data.
        db.expire_all()
        second = api.ask_assistant(request, db)
        assert len(calls) == 1
        assert first["evidence"] == second["evidence"]
        assert second["evidence"][0]["dataset_id"] == str(dataset.id)
        assert second["evidence"][0]["dataset_filename"] == "Data_Short.xlsx"
        assert second["evidence"][0]["rows"] == [{"product_code": "A"}]
        db.execute(domain.products.insert().values(dataset_id=dataset.id, product_code="B"))
        db.commit()
        third = api.ask_assistant(request, db)
        assert len(third["evidence"][0]["rows"]) == 2
        assert len(calls) == 1


def test_raw_plan_queries_always_include_period_and_identity():
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        execute_optimization_run(db, run.id)
        result = collect_evidence(db, dataset.id, run, [{"table": "optimization_machine_plans", "columns": ["utilization_pct"]}])
        assert set(result[0]["rows"][0]) == {"machine_code", "period", "utilization_pct"}


def test_cache_scope_isolated_and_followups_keep_user_context():
    from app.services.assistant_context import plan_key
    a, b = uuid4(), uuid4()
    question = "¿Cuáles son todos los productos del dataset activo?"
    assert plan_key(a, b, question, []) != plan_key(b, a, question, [])
    assert plan_key(a, b, "¿Y el período siguiente?", []) != plan_key(a, b, "¿Y el período siguiente?", [api.ConversationMessage(role="user", content=question)])
    assert plan_key(a, b, question, []) == plan_key(a, b, question, [api.ConversationMessage(role="user", content=question)])


def test_assistant_plan_migration_creates_and_removes_table():
    import importlib.util
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine, inspect
    migration_path = Path(__file__).parents[1] / "alembic/versions/0006_assistant_query_plans.py"
    spec = importlib.util.spec_from_file_location("assistant_migration", migration_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        module.op = Operations(MigrationContext.configure(connection))
        module.upgrade()
        assert "assistant_query_plans" in inspect(connection).get_table_names()
        assert {c["name"] for c in inspect(connection).get_columns("assistant_query_plans")} == {"context_key", "dataset_id", "run_id", "selection", "created_at"}
        module.downgrade()
        assert "assistant_query_plans" not in inspect(connection).get_table_names()


def test_model_reports_missing_data_without_substituting_other_queries(monkeypatch):
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        selection = {"status": "missing_data", "queries": [{"table": "users"}]}
        monkeypatch.setattr(api, "urlopen", lambda *args, **kwargs: BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(selection)}}]}).encode()))
        monkeypatch.setattr(api, "get_settings", lambda: SimpleNamespace(openrouter_api_key="test", openrouter_model="test"))
        result = api.ask_assistant(api.ScenarioQuestion(dataset_id=dataset.id, question="¿Cuántas averías tuvo la fábrica?"), db)
        assert result["evidence"] == []
        assert "no contienen" in result["answer"]


def test_saved_plan_assumptions_are_retrieved_from_run_snapshot():
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        run = create_optimization_run(db, scenario=1, contract_code="QF", flexibility=Decimal("0.1"))
        result = collect_evidence(db, dataset.id, run, [{"table": "optimization_context"}])
        assert result[0]["rows"][0]["capacity_policy"] == run.input_snapshot["capacity_policy"]
        assert result[0]["rows"][0]["scenario"] == run.scenario


def test_dataset_change_during_provider_request_rejects_stale_response(monkeypatch):
    with make_session() as db:
        dataset = seed_optimization_dataset(db)
        def fake_open(*args, **kwargs):
            dataset.is_active = False
            seed_optimization_dataset(db)
            return BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps({"queries": [{"table": "products"}]})}}]}).encode())
        monkeypatch.setattr(api, "urlopen", fake_open)
        monkeypatch.setattr(api, "get_settings", lambda: SimpleNamespace(openrouter_api_key="test", openrouter_model="test"))
        with pytest.raises(HTTPException) as changed:
            api.ask_assistant(api.ScenarioQuestion(dataset_id=dataset.id, question="¿Cuáles son todos los productos del dataset activo?"), db)
        assert changed.value.status_code == 409
