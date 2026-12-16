from typing import Any
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel

from app.coaching.dossier import build_match_ai_dossier
from app.coaching.feedback_tuning import (
    delete_coaching_feedback,
    export_feedback_jsonl,
    export_negative_golden_cases,
    list_coaching_feedback,
    save_coaching_feedback,
)
from app.coaching.engine import (
    aim_coach_advice,
    answer_demo_chat_question,
    build_ai_coaching_context,
    compare_demos_metrics,
    economy_coach_advice,
    generate_training_plan,
    tactical_coach_advice,
    team_coach_advice,
)
from app.coaching.match_coach import (
    analyze_match_with_ai,
    answer_match_chat_question,
    stream_match_chat_question,
)
from app.coaching.practice_cfg import generate_practice_cfg, generate_single_lineup_cfg
from app.coaching.simulation_schema import SimulateMatchRequest
from app.coaching.simulator import generate_match_simulation
from app.db import get_db


router = APIRouter(prefix="/api/coaching", tags=["AI Coaching"])


@router.get("/context")
def coaching_context(
    player_name: str | None = Query(default=None),
    map_slug: str | None = Query(default=None),
) -> dict[str, Any]:
    with get_db() as conn:
        return build_ai_coaching_context(conn, player_name=player_name, map_slug=map_slug)


@router.get("/tactical")
def coaching_tactical(
    map_slug: str = Query(default="mirage"),
    side: str = Query(default="TR"),
    ct_wr: float = Query(default=50.0),
    tr_wr: float = Query(default=45.0),
) -> dict[str, Any]:
    return tactical_coach_advice(map_slug, side, ct_wr, tr_wr)


@router.get("/aim")
def coaching_aim(
    hs_pct: float = Query(default=44.0),
    adr: float = Query(default=76.0),
    kd: float = Query(default=1.05),
) -> dict[str, Any]:
    return aim_coach_advice(hs_pct, adr, kd)


@router.get("/economy")
def coaching_economy(
    avg_money: int = Query(default=3200),
    loss_streak: int = Query(default=1),
    side: str = Query(default="TR"),
) -> dict[str, Any]:
    return economy_coach_advice(avg_money, loss_streak, side)


@router.get("/team")
def coaching_team(
    trade_pct: float = Query(default=18.0),
    utility_per_round: float = Query(default=1.4),
) -> dict[str, Any]:
    return team_coach_advice(trade_pct, utility_per_round)


@router.post("/compare")
def coaching_compare(payload: dict[str, Any]) -> dict[str, Any]:
    return compare_demos_metrics(payload.get("demo_a", {}), payload.get("demo_b", {}))


@router.get("/training-plan")
def coaching_training_plan(
    kd: float = Query(default=1.05),
    adr: float = Query(default=75.0),
    hs_pct: float = Query(default=44.0),
    days: int = Query(default=7, ge=1, le=14),
) -> dict[str, Any]:
    return generate_training_plan(kd, adr, hs_pct, days)


@router.post("/chat")
def coaching_chat(payload: dict[str, Any]) -> dict[str, Any]:
    with get_db() as conn:
        return answer_demo_chat_question(
            conn,
            question=str(payload.get("question", "How am I performing?")),
            player_name=payload.get("player_name"),
        )


@router.get("/matches/{match_id}/dossier")
def coaching_match_dossier(
    match_id: int,
    player_name: str | None = Query(default=None),
) -> dict[str, Any]:
    with get_db() as conn:
        dossier = build_match_ai_dossier(conn, match_id, player_name=player_name)
    if not dossier:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return dossier


@router.post("/matches/{match_id}/analyze")
async def coaching_match_analyze(
    match_id: int,
    player_name: str | None = Query(default=None),
    force_refresh: bool = Query(default=False),
) -> dict[str, Any]:
    with get_db() as conn:
        analysis = await analyze_match_with_ai(
            conn, match_id, player_name=player_name, force_refresh=force_refresh
        )
    if not analysis:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return analysis


@router.post("/matches/{match_id}/chat")
async def coaching_match_chat(
    match_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    question = str(payload.get("question") or "").strip() or "Onde posso melhorar nesta partida?"
    player_name = payload.get("player_name")
    with get_db() as conn:
        reply = await answer_match_chat_question(
            conn, match_id, question=question, player_name=player_name
        )
    if not reply:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return reply


@router.post("/matches/{match_id}/chat/stream")
async def coaching_match_chat_stream(
    match_id: int,
    payload: dict[str, Any],
) -> StreamingResponse:
    question = str(payload.get("question") or "").strip() or "Onde posso melhorar nesta partida?"
    player_name = payload.get("player_name")

    async def _gen():
        with get_db() as conn:
            async for chunk in stream_match_chat_question(
                conn, match_id, question=question, player_name=player_name
            ):
                yield chunk

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/matches/{match_id}/simulate")
async def coaching_match_simulate(
    match_id: int,
    payload: SimulateMatchRequest,
) -> dict[str, Any]:
    with get_db() as conn:
        scenario = await generate_match_simulation(conn, match_id, payload)
    if not scenario:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return scenario


@router.get("/matches/{match_id}/practice-cfg")
def get_match_practice_cfg(match_id: int) -> dict[str, Any]:
    with get_db() as conn:
        res = generate_practice_cfg(conn, match_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    return res


@router.get("/practice-lineup/{utility_id}")
def get_single_practice_lineup_cfg(utility_id: int) -> dict[str, Any]:
    with get_db() as conn:
        res = generate_single_lineup_cfg(conn, utility_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"Utility {utility_id} not found")
    return res


class CoachingFeedbackRequest(BaseModel):
    match_id: int | None = None
    player_name: str = ""
    map_slug: str = ""
    target_type: str = "match_review"
    target_ref: str = ""
    rating: int = 1
    comment_pt: str = ""
    context_snippet: str = ""


@router.post("/feedback")
def submit_coaching_feedback(payload: CoachingFeedbackRequest) -> dict[str, Any]:
    with get_db() as conn:
        return save_coaching_feedback(
            conn,
            match_id=payload.match_id,
            player_name=payload.player_name,
            map_slug=payload.map_slug,
            target_type=payload.target_type,
            target_ref=payload.target_ref,
            rating=payload.rating,
            comment_pt=payload.comment_pt,
            context_snippet=payload.context_snippet,
        )


@router.get("/feedback")
def get_coaching_feedback_list(
    player_name: str | None = Query(default=None),
    map_slug: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
) -> list[dict[str, Any]]:
    with get_db() as conn:
        return list_coaching_feedback(conn, player_name=player_name, map_slug=map_slug, limit=limit)


@router.delete("/feedback/{feedback_id}")
def remove_coaching_feedback(feedback_id: int) -> dict[str, Any]:
    with get_db() as conn:
        ok = delete_coaching_feedback(conn, feedback_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Feedback {feedback_id} not found")
    return {"deleted": True, "id": feedback_id}


@router.get("/feedback/export", response_class=PlainTextResponse)
def export_coaching_feedback_dataset(player_name: str | None = Query(default=None)) -> PlainTextResponse:
    with get_db() as conn:
        jsonl = export_feedback_jsonl(conn, player_name=player_name)
    return PlainTextResponse(
        content=jsonl,
        media_type="application/x-ndjson",
        headers={"Content-Disposition": 'attachment; filename="cs2_coach_feedback.jsonl"'},
    )


@router.get("/feedback/export-golden")
def export_coaching_golden_cases(player_name: str | None = Query(default=None)) -> list[dict[str, Any]]:
    with get_db() as conn:
        return export_negative_golden_cases(conn, player_name=player_name)
