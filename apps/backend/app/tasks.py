from uuid import UUID

from .celery_app import celery
from .db.session import SessionLocal
from .etl.service import mark_import_failed, process_import
from .services.production_optimization import execute_optimization_run, mark_optimization_failed


@celery.task(name="optifactory.health_check")
def health_check_task() -> dict[str, str]:
    """Small smoke-test task used to verify the API/worker/Redis wiring."""
    return {"status": "ok", "service": "celery-worker"}


@celery.task(name="optifactory.process_dataset_import")
def process_dataset_import_task(import_id: str) -> dict[str, str]:
    """Process an XLSX import using only a durable import identifier."""
    session = SessionLocal()
    try:
        dataset_import = process_import(session, UUID(import_id))
        return {"import_id": str(dataset_import.id), "status": dataset_import.status}
    except Exception as error:
        session.rollback()
        mark_import_failed(session, UUID(import_id), error)
        raise
    finally:
        session.close()


@celery.task(name="optifactory.run_production_optimization")
def run_production_optimization_task(run_id: str) -> dict[str, str]:
    """Solve and persist one optimization using only its durable run identifier."""
    session = SessionLocal()
    parsed_run_id = UUID(run_id)
    try:
        run = execute_optimization_run(session, parsed_run_id)
        return {"run_id": str(run.id), "status": run.status}
    except Exception as error:
        session.rollback()
        mark_optimization_failed(session, parsed_run_id, error)
        raise
    finally:
        session.close()
