from typing import Any


LOSS_BONUS_TABLE = [1400, 1900, 2400, 2900, 3400]


def simulate_team_economy(
    balances: list[int],
    side: str = "TR",
    loss_streak: int = 0,
) -> dict[str, Any]:
    """Simulates team buy power and recommends FULL_BUY / FORCE / HALF_BUY / ECO."""
    total_money = sum(balances)
    avg_money = round(total_money / max(len(balances), 1), 1)
    threshold_full = 4100 if side.upper() == "TR" else 4600

    if avg_money >= threshold_full:
        call = "FULL_BUY"
    elif avg_money >= 2800:
        call = "FORCE_OR_HALF"
    else:
        call = "ECO"

    next_loss_bonus = LOSS_BONUS_TABLE[min(max(loss_streak, 0), 4)]
    return {
        "side": side.upper(),
        "players_count": len(balances),
        "total_money": total_money,
        "avg_money": avg_money,
        "recommendation": call,
        "next_loss_bonus": next_loss_bonus,
    }


def simulate_future_economy(
    current_avg_money: int,
    loss_streak: int = 0,
    rounds_ahead: int = 3,
    side: str = "TR",
) -> dict[str, Any]:
    """Projects team average money across upcoming rounds under win/loss scenarios."""
    projections = []
    money_if_lose = current_avg_money
    streak = loss_streak
    for r in range(1, rounds_ahead + 1):
        bonus = LOSS_BONUS_TABLE[min(max(streak, 0), 4)]
        money_if_lose = min(16000, money_if_lose + bonus)
        projections.append(
            {
                "round_offset": r,
                "loss_bonus": bonus,
                "projected_avg_if_eco_and_lose": money_if_lose,
                "can_full_buy": money_if_lose >= (4100 if side.upper() == "TR" else 4600),
            }
        )
        streak = min(4, streak + 1)
    return {"side": side.upper(), "starting_avg": current_avg_money, "projections": projections}


def recommend_individual_buy(money: int, side: str = "TR", team_call: str = "FULL_BUY") -> dict[str, Any]:
    """Returns concrete weapon + armor + utility loadout for a single player."""
    side_u = side.upper()
    if team_call == "ECO" or money < 2000:
        items = ["P250"] if money >= 2300 else ["Default Pistol"]
        return {"money": money, "side": side_u, "call": "ECO", "items": items, "reserve": max(money - 300, 0)}

    if side_u == "TR":
        if money >= 4700:
            items = ["AK-47", "Kevlar+Helmet", "Smoke", "Flash x2", "Molotov"]
        elif money >= 3700:
            items = ["AK-47", "Kevlar", "Smoke", "Flash"]
        else:
            items = ["Galil AR", "Kevlar", "Flash"]
    else:
        if money >= 5200:
            items = ["M4A1-S", "Kevlar+Helmet", "Defuse Kit", "Smoke", "Flash x2", "HE"]
        elif money >= 4100:
            items = ["M4A1-S", "Kevlar", "Defuse Kit", "Smoke"]
        else:
            items = ["MP9", "Kevlar", "Flash"]
    return {"money": money, "side": side_u, "call": team_call, "items": items}
