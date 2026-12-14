import sqlite3
from typing import Any

from app.analytics.dashboard import get_performance_dashboard


def build_ai_coaching_context(
    conn: sqlite3.Connection,
    player_name: str | None = None,
    map_slug: str | None = None,
) -> dict[str, Any]:
    """Builds a compact structured context packet for AI coaching prompts."""
    dash = get_performance_dashboard(conn, player_name=player_name, map_slug=map_slug)
    return {
        "player_name": dash["player_name"],
        "map_slug": dash["map_slug"],
        "summary": {
            "matches": dash["history"]["matches_count"],
            "win_rate_pct": dash["history"]["win_rate_pct"],
            "avg_kd": dash["history"]["avg_kd"],
            "avg_adr": dash["history"]["avg_adr"],
        },
        "maps_count": len(dash["maps"].get("maps", [])),
        "weapons_tracked": len(dash["weapons"].get("weapons", [])),
    }


def tactical_coach_advice(map_slug: str, side: str, ct_wr: float = 50.0, tr_wr: float = 50.0) -> dict[str, Any]:
    weak_side = "TR" if tr_wr < ct_wr else "CT"
    tips = [
        f"Prioritize mid-control defaults on {map_slug} ({side.upper()}).",
        f"Your weaker side is {weak_side} — focus on synchronized utility and trade spacing.",
    ]
    return {"coach": "tactical", "map_slug": map_slug.lower(), "weak_side": weak_side, "tips": tips}


def aim_coach_advice(hs_pct: float, adr: float, kd: float) -> dict[str, Any]:
    focus = "Crosshair placement & burst discipline" if hs_pct < 45.0 else "First-bullet speed & spray transfer"
    drills = ["15m Aim Botz (1000 taps)", "15m FFA DM (AK/M4)", "10m Recoil Master"]
    return {"coach": "aim", "metrics": {"hs_pct": hs_pct, "adr": adr, "kd": kd}, "primary_focus": focus, "drills": drills}


def economy_coach_advice(avg_money: int, loss_streak: int, side: str = "TR") -> dict[str, Any]:
    action = "FULL_BUY" if avg_money >= 4200 else ("ECO_TO_SYNC" if loss_streak <= 1 else "FORCE_WITH_UTILITY")
    return {
        "coach": "economy",
        "side": side.upper(),
        "avg_money": avg_money,
        "loss_streak": loss_streak,
        "advice": f"Recommended team call: {action}. Avoid solo hero buys.",
    }


def team_coach_advice(trade_pct: float, utility_per_round: float) -> dict[str, Any]:
    notes = []
    if trade_pct < 20.0:
        notes.append("Tighten entry-support spacing to improve trade kill conversion.")
    if utility_per_round < 1.5:
        notes.append("Increase early-round smoke/flash usage before taking map control.")
    if not notes:
        notes.append("Team spacing and utility cadence look solid; refine late-round protocols.")
    return {"coach": "team", "notes": notes}


def compare_demos_metrics(demo_a: dict[str, Any], demo_b: dict[str, Any]) -> dict[str, Any]:
    """Compares two match/demo metric dictionaries and computes deltas (B - A)."""
    keys = ["kd", "adr", "hs_pct", "utility_per_round"]
    deltas = {
        k: round(float(demo_b.get(k, 0.0)) - float(demo_a.get(k, 0.0)), 2)
        for k in keys
    }
    return {"demo_a": demo_a, "demo_b": demo_b, "deltas": deltas}


def generate_training_plan(kd: float, adr: float, hs_pct: float, days: int = 7) -> dict[str, Any]:
    """Generates a structured multi-day CS2 improvement plan."""
    plan = []
    for d in range(1, min(max(days, 1), 14) + 1):
        plan.append(
            {
                "day": d,
                "warmup": "10m Aim Botz + 10m Prefire",
                "main_focus": "Headshot placement" if hs_pct < 45 else "Mid-round utility & trading",
                "demo_review": "Review 3 deaths from last match" if d % 2 == 0 else "Practice 5 map lineups",
            }
        )
    return {"days": len(plan), "baseline": {"kd": kd, "adr": adr, "hs_pct": hs_pct}, "schedule": plan}


def answer_demo_chat_question(conn: sqlite3.Connection, question: str, player_name: str | None = None) -> dict[str, Any]:
    """Answers natural-language questions against persisted historical match stats."""
    ctx = build_ai_coaching_context(conn, player_name=player_name)
    s = ctx["summary"]
    q_low = question.lower()
    if "adr" in q_low or "damage" in q_low:
        answer = f"Average ADR across {s['matches']} matches is {s['avg_adr']}."
    elif "win" in q_low or "wr" in q_low:
        answer = f"Win rate across {s['matches']} matches is {s['win_rate_pct']}%."
    else:
        answer = (
            f"Summary for {ctx['player_name']}: {s['matches']} matches, "
            f"{s['win_rate_pct']}% WR, {s['avg_kd']} K/D, {s['avg_adr']} ADR."
        )
    return {"question": question, "player_name": ctx["player_name"], "answer": answer, "context": s}
