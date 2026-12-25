"""Controlled experiments: one request, run as it is and with changes."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from searchtrace_diagnosis import compare, relevance
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from searchtrace_api import orm, store
from searchtrace_api.deps import AppSettings, Db, Page, Paging, paginate
from searchtrace_api.errors import ApiError, not_found
from searchtrace_api.schemas import ExperimentDetail, ExperimentIn, ExperimentOut, VariantOut
from searchtrace_api.search import SearchRequest, check_parameters, run_searches

router = APIRouter(tags=["experiments"])
NOTES = [
    "Different results are not better results. Judge quality with labelled sources over many "
    "queries, not one.",
    "Each request ran once. Add a variant with no changes to see how much results vary anyway.",
]


@router.post("/experiments", status_code=201)
def create_experiment(
    body: ExperimentIn, request: Request, settings: AppSettings
) -> ExperimentDetail:
    """Run the control and every variant once. Live experiments use Exa credits."""
    sessions = request.app.state.sessions
    with sessions.read.begin() as db:
        source = store.load_execution(db, body.execution_id)
        project_id, project = source.session.project_id, source.session.project.name
        question, data_source = source.session.original_question, source.data_source
        query = source.query
        parameters = check_parameters(_refuse_cutoff(source.parameters))
    requests = [SearchRequest(name="Control", query=query, parameters=parameters)]
    for variant in body.variants:
        changed_query, changed = variant.overrides.apply(query, parameters)
        requests.append(SearchRequest(name=variant.name, query=changed_query, parameters=changed))
    session, records = run_searches(
        request.app.state.make_exa(data_source),
        settings,
        project=project,
        task_name=f"Experiment: {body.name}",
        question=question,
        metadata={"experiment": body.name},
        requests=requests,
    )
    with sessions.write.begin() as db:
        store.save_session(db, session)
        executions = [store.save_execution(db, record)[0] for record in records]
        overrides = [{}, *(v.overrides.model_dump(exclude_defaults=True) for v in body.variants)]
        experiment = orm.Experiment(
            project=db.get_one(orm.Project, project_id),
            name=body.name,
            query=query,
            data_source=data_source,
            search_parameters=parameters,
            relevant_urls=body.relevant_urls,
            variants=[
                orm.ExperimentVariant(
                    position=position, name=item.name, overrides=change, execution=execution
                )
                for position, (item, change, execution) in enumerate(
                    zip(requests, overrides, executions, strict=True)
                )
            ],
        )
        db.add(experiment)
        db.flush()
        return _detail(experiment)


def _refuse_cutoff(parameters: dict[str, Any]) -> dict[str, Any]:
    contents = parameters.get("contents")
    if isinstance(contents, dict) and "snapshot_as_of" in contents:
        raise ApiError(
            422,
            "snapshot_request",
            "This execution used a content cutoff. Start from one that searched current content.",
        )
    return parameters


def _detail(experiment: orm.Experiment) -> ExperimentDetail:
    records = [store.execution_record(item.execution) for item in experiment.variants]
    control = records[0]
    variants = []
    for row, record in zip(experiment.variants, records, strict=True):
        comparison = None if record is control else compare(control, record)
        changed = [item.path for item in comparison.parameters] if comparison else []
        if comparison and comparison.baseline_query != comparison.candidate_query:
            changed.insert(0, "query")
        variants.append(
            VariantOut(
                id=row.id,
                name=row.name,
                overrides=row.overrides,
                execution_id=row.execution_id,
                status=record.status,
                duration_ms=record.duration_ms,
                changed_settings=changed,
                comparison=comparison,
                relevance=relevance(experiment.relevant_urls, record),
            )
        )
    notes = list(NOTES)
    if experiment.relevant_urls:
        notes.append(
            "Precision counts unlabelled results as not relevant, so the real value may be higher."
        )
    if any(len(item.changed_settings) > 1 for item in variants):
        notes.insert(
            0,
            "Some variants change more than one setting, so the effect of each setting cannot be "
            "told apart. Change one at a time.",
        )
    return ExperimentDetail(
        **ExperimentOut.of(experiment).model_dump(),
        search_parameters=experiment.search_parameters,
        relevant_urls=experiment.relevant_urls,
        variants=variants,
        notes=notes,
    )


@router.get("/experiments")
def list_experiments(
    db: Db, paging: Annotated[Paging, Depends()], project_id: UUID | None = None
) -> Page[ExperimentOut]:
    query = (
        select(orm.Experiment)
        .options(joinedload(orm.Experiment.project), selectinload(orm.Experiment.variants))
        .order_by(orm.Experiment.created_at.desc(), orm.Experiment.id)
    )
    if project_id:
        query = query.where(orm.Experiment.project_id == project_id)
    rows, total = paginate(db, query, paging)
    items = [ExperimentOut.of(row) for row in rows]
    return Page(items=items, total=total, limit=paging.limit, offset=paging.offset)


@router.get("/experiments/{experiment_id}")
def get_experiment(experiment_id: UUID, db: Db) -> ExperimentDetail:
    return _detail(_load(db, experiment_id))


def _load(db: Session, experiment_id: UUID) -> orm.Experiment:
    row = db.get(orm.Experiment, experiment_id)
    if row is None:
        raise not_found("experiment", experiment_id)
    return row
