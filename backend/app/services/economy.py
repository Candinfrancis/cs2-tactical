import sqlite3

from app.models import BuyTierType, EconomyRecommendationOut, EconomyRequest, SideType


# Approximate CS2 weapon prices
WEAPON_PRICES: dict[str, int] = {
    "AK-47": 2700,
    "M4A1-S": 2900,
    "M4A4": 3000,
    "AWP": 4750,
    "Galil AR": 1800,
    "FAMAS": 2050,
    "MP9": 1250,
    "MAC-10": 1050,
    "MP7": 1500,
    "UMP-45": 1200,
    "Desert Eagle": 700,
    "P250": 300,
    "Five-SeveN": 500,
    "Tec-9": 500,
    "USP-S": 0,
    "Glock-18": 0,
}

DEFAULT_POSITIONS: dict[str, dict[SideType, dict[BuyTierType, tuple[str, str]]]] = {
    "mirage": {
        "CT": {
            "ECO": ("Van / B Apartments (close angle)", "Flashbang para pop-flash em B Apps"),
            "FORCE_BUY": ("Connector / Underpass close", "Smoke A Ramp + Flash de suporte"),
            "HALF_BUY": ("Short / Window (info play)", "Smoke Mid / A Ramp + HE para abrir smoke"),
            "FULL_BUY": ("Window / Jungle / Anchor B", "Smoke A Ramp + Molotov B Apps + HE Mid"),
        },
        "TR": {
            "ECO": ("Rush B Apartments ou Stack Mid", "Flashbang pela janela dos Apartamentos"),
            "FORCE_BUY": ("Mid / Underpass split com MAC-10/Tec-9", "Smoke Window + Flash Top Mid"),
            "HALF_BUY": ("Default Mid / Palace lurk", "Smoke Window + Smoke Connector"),
            "FULL_BUY": ("Controlo de Meio ou Execute A", "Smoke Window (T Spawn) + Smoke Stairs/Jungle"),
        },
    },
    "inferno": {
        "CT": {
            "ECO": ("Sandbags / Boiler (close angle)", "Flashbang para counter-flash Banana"),
            "FORCE_BUY": ("Car / Boiler com MP9 ou Five-SeveN", "Molotov Banana + Flash"),
            "HALF_BUY": ("Pit / Arch (crossfire)", "Smoke Top Mid / Banana + Molotov"),
            "FULL_BUY": ("Banana Duo (Car) ou Anchor Pit", "Molotov Banana fundo + HE Banana + Smoke"),
        },
        "TR": {
            "ECO": ("Rush Banana ou Second Mid", "Flashbang por cima da Banana"),
            "FORCE_BUY": ("Controlo rápido Banana (Tec-9/MAC-10)", "Molotov Car/Sandbags + Flash"),
            "HALF_BUY": ("Default Second Mid + Apartments", "Smoke Coffins ou Smoke Moto"),
            "FULL_BUY": ("Execute B ou Split A (Short + Apps)", "Smoke Coffins + Smoke CT + Molotov Newbox"),
        },
    },
}


def _determine_buy_tier(
    money: int,
    side: SideType,
    override: BuyTierType | None,
    round_number: int,
    score_them: int,
    loss_bonus_level: int,
) -> tuple[BuyTierType, str | None]:
    if override is not None:
        return override, None

    # Pistol rounds (MR12: Round 1 and Round 13)
    if round_number in (1, 13):
        return "FORCE_BUY", "Ronda Pistol (gasta os $800 iniciais em colete ou kit/utilitário)"

    # Last round of half (Round 12 / 24) or Enemy Match Point (12+) -> NEVER save!
    if round_number in (12, 24) or score_them >= 12:
        full_threshold = 4300 if side == "CT" else 3900
        if money >= full_threshold:
            return "FULL_BUY", "Última ronda da parte / Match Point — gasta tudo!"
        return "FORCE_BUY", "Última ronda da parte / Match Point — não poupes, gasta tudo!"

    full_threshold = 4300 if side == "CT" else 3900
    half_threshold = 2800 if side == "CT" else 2500
    force_threshold = 1900

    if money >= full_threshold:
        return "FULL_BUY", None
    if money >= half_threshold:
        # With high loss bonus (level >= 2 -> $2400+), half-buy still guarantees next-round full buy
        if loss_bonus_level >= 2:
            return "HALF_BUY", f"Loss Bonus alto (${1400 + loss_bonus_level * 500}) permite Half Buy sem comprometer a próxima ronda"
        return "HALF_BUY", None
    if money >= force_threshold:
        # If loss bonus is low and money is tight, recommend Eco to guarantee Full Buy next round
        if loss_bonus_level <= 1 and money < 2400:
            return "ECO", "Loss Bonus baixo — poupar agora garante Full Buy na próxima ronda"
        return "FORCE_BUY", None
    return "ECO", None


def _pick_best_weapon_from_stats(
    conn: sqlite3.Connection, candidates: list[str]
) -> tuple[str, str | None]:
    """Returns the best weapon among candidates based on player's historical stats, if present."""
    placeholders = ",".join("?" for _ in candidates)
    rows = conn.execute(
        f"""
        SELECT weapon_name, kills, deaths, adr, hs_pct, buys_count
        FROM player_weapon_stats
        WHERE weapon_name IN ({placeholders}) AND buys_count >= 3
        """,
        candidates,
    ).fetchall()

    if not rows:
        return candidates[0], None

    def score(row: sqlite3.Row) -> float:
        kd = row["kills"] / max(row["deaths"], 1)
        return (kd * 45.0) + (row["adr"] * 0.5) + (row["hs_pct"] * 0.15)

    best = max(rows, key=score)
    kd = best["kills"] / max(best["deaths"], 1)
    note = f"{best['weapon_name']} escolhida pelo teu perfil ({kd:.2f} K/D, {best['adr']:.0f} ADR)"
    return best["weapon_name"], note


def _pick_best_zone_from_stats(
    conn: sqlite3.Connection, map_slug: str, side: SideType
) -> tuple[str | None, str | None]:
    rows = conn.execute(
        """
        SELECT callout_name, engagements, kills, deaths
        FROM player_zone_stats
        WHERE map_slug = ? AND side = ? AND engagements >= 5
        """,
        (map_slug, side),
    ).fetchall()

    if not rows:
        return None, None

    best = max(rows, key=lambda r: r["kills"] / max(r["engagements"], 1))
    rate = (best["kills"] / max(best["engagements"], 1)) * 100.0
    return best["callout_name"], f"melhor taxa de sucesso em {best['callout_name']} ({rate:.0f}%)"


def build_economy_recommendation(
    conn: sqlite3.Connection, req: EconomyRequest
) -> EconomyRecommendationOut:
    buy_tier, context_note = _determine_buy_tier(
        req.money,
        req.side,
        req.buy_tier_override,
        req.round_number,
        req.score_them,
        req.loss_bonus_level,
    )
    side = req.side
    map_slug = req.map_slug.lower()
    loss_bonus_amount = 1400 + (req.loss_bonus_level * 500)

    cost = 0
    armor = "Sem Colete"
    utility: list[str] = []
    secondary = "USP-S" if side == "CT" else "Glock-18"
    primary = "Nenhuma (Pistola)"
    stats_notes: list[str] = []

    is_pistol = req.round_number in (1, 13) and req.buy_tier_override is None

    if is_pistol:
        if req.money >= 650:
            armor = "Kevlar"
            cost += 650
        elif req.money >= 500:
            utility = ["Smoke", "Flashbang"]
            cost += 500
    elif buy_tier == "ECO":
        # Keep >= 2000 for next round when possible
        if req.money >= 2300:
            secondary = "P250"
            cost += 300
            utility = ["Flashbang"]
            cost += 200
        elif req.money >= 1800:
            secondary = "P250"
            cost += 300
        else:
            utility = ["Flashbang"] if req.money >= 1600 else []
            cost += 200 if utility else 0

    elif buy_tier == "FORCE_BUY":
        if not req.has_armor and req.money >= 1000:
            armor = "Kevlar + Capacete" if (side == "TR" or req.money >= 2400) else "Kevlar"
            cost += 1000 if "Capacete" in armor else 650

        remaining = req.money - cost
        candidates = ["MP9", "Five-SeveN", "Desert Eagle"] if side == "CT" else ["MAC-10", "Tec-9", "Desert Eagle"]
        affordable = [w for w in candidates if WEAPON_PRICES[w] <= remaining]
        if affordable:
            picked, note = _pick_best_weapon_from_stats(conn, affordable)
            if note:
                stats_notes.append(note)
            if picked in ("Five-SeveN", "Tec-9", "Desert Eagle"):
                secondary = picked
            else:
                primary = picked
            cost += WEAPON_PRICES[picked]

        remaining = req.money - cost
        if remaining >= 500:
            utility.extend(["Smoke", "Flashbang"])
            cost += 500
        elif remaining >= 300:
            utility.append("Smoke")
            cost += 300
        elif remaining >= 200:
            utility.append("Flashbang")
            cost += 200

    elif buy_tier == "HALF_BUY":
        if not req.has_armor:
            armor = "Kevlar + Capacete" if side == "TR" else "Kevlar"
            cost += 1000 if "Capacete" in armor else 650

        remaining = req.money - cost
        candidates = ["FAMAS", "MP9"] if side == "CT" else ["Galil AR", "MAC-10"]
        affordable = [w for w in candidates if WEAPON_PRICES[w] <= remaining]
        if affordable:
            picked, note = _pick_best_weapon_from_stats(conn, affordable)
            if note:
                stats_notes.append(note)
            primary = picked
            cost += WEAPON_PRICES[picked]

        remaining = req.money - cost
        for name, price in [("Smoke", 300), ("Flashbang", 200), ("HE", 300)]:
            if remaining >= price:
                utility.append(name)
                cost += price
                remaining -= price

    else:  # FULL_BUY
        if not req.has_armor:
            # Against AK-47, CTs can save $350 on helmet if tight, otherwise full kevlar
            if side == "CT" and req.money < 4600:
                armor = "Kevlar"
                cost += 650
            else:
                armor = "Kevlar + Capacete"
                cost += 1000
        elif not req.has_helmet and side == "TR" and req.money >= 350:
            armor = "Upgrade Capacete"
            cost += 350
        else:
            armor = "Já equipado"

        remaining = req.money - cost
        candidates = ["M4A1-S", "M4A4", "FAMAS"] if side == "CT" else ["AK-47", "Galil AR"]
        if remaining >= 5500:
            candidates = ["AWP"] + candidates
        affordable = [w for w in candidates if WEAPON_PRICES[w] <= remaining]
        if affordable:
            picked, note = _pick_best_weapon_from_stats(conn, affordable)
            if note:
                stats_notes.append(note)
            primary = picked
            cost += WEAPON_PRICES[picked]

        remaining = req.money - cost
        if side == "CT" and not req.has_defuse_kit and remaining >= 400:
            utility.append("Defuse Kit")
            cost += 400
            remaining -= 400

        grenade_order = (
            [("Smoke", 300), ("Incendiary", 500), ("Flashbang", 200), ("HE", 300)]
            if side == "CT"
            else [("Smoke", 300), ("Molotov", 400), ("Flashbang", 200), ("Flashbang", 200)]
        )
        for name, price in grenade_order:
            if remaining >= price:
                utility.append(name)
                cost += price
                remaining -= price

    map_defaults = DEFAULT_POSITIONS.get(map_slug, DEFAULT_POSITIONS["mirage"])
    rec_pos, priority_util = map_defaults[side][buy_tier]

    best_zone, zone_note = _pick_best_zone_from_stats(conn, map_slug, side)
    if best_zone and zone_note and buy_tier in ("HALF_BUY", "FULL_BUY"):
        rec_pos = f"{best_zone} (zona forte no teu histórico)"
        stats_notes.append(zone_note)

    remaining_money = max(req.money - cost, 0)
    next_loss_level = min(req.loss_bonus_level + 1, 4)
    next_round_min_money = remaining_money + (1400 + next_loss_level * 500)
    tier_label = {
        "ECO": "Eco (poupar para próximo Full Buy)",
        "FORCE_BUY": "Force Buy (ângulos curtos e trades)",
        "HALF_BUY": "Half Buy (controlo económico equilibrado)",
        "FULL_BUY": "Full Buy (equipamento completo + utilitário)",
    }[buy_tier]

    reasoning_parts = [
        f"Ronda {req.round_number} ({req.score_us}-{req.score_them}) · Plano {tier_label} com ${req.money} de {side}."
    ]
    if context_note:
        reasoning_parts.append(context_note + ".")
    if stats_notes:
        reasoning_parts.append("Personalizado: " + "; ".join(stats_notes) + ".")
    else:
        reasoning_parts.append(
            f"Se perderes esta ronda, começas a próxima com pelo menos ${next_round_min_money} (Loss Bonus ${1400 + next_loss_level * 500})."
        )

    return EconomyRecommendationOut(
        map_slug=map_slug,
        side=side,
        money=req.money,
        round_number=req.round_number,
        score_us=req.score_us,
        score_them=req.score_them,
        loss_bonus_amount=loss_bonus_amount,
        next_round_min_money=next_round_min_money,
        buy_tier=buy_tier,
        primary_weapon=primary,
        secondary_weapon=secondary,
        armor=armor,
        utility_loadout=utility,
        estimated_cost=cost,
        remaining_money=remaining_money,
        recommended_position=rec_pos,
        priority_utility=priority_util,
        reasoning_pt=" ".join(reasoning_parts),
        source="rules+stats",
    )
