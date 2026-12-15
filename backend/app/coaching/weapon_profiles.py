"""Weapon ballistic profiles and budget tier defaults for tactical duel simulation."""

from typing import Any

WEAPON_PROFILES: dict[str, dict[str, Any]] = {
    "AWP": {
        "ideal_range": "LONG",
        "win_bonus_pct": 8.0,
        "route_hint_pt": "Ângulos longos com cover imediato para recuar após o tiro.",
    },
    "AK-47": {
        "ideal_range": "MEDIUM_LONG",
        "win_bonus_pct": 5.0,
        "route_hint_pt": "Controlo de distância média/longa aproveitando 1-tap headshot.",
    },
    "M4A1-S": {
        "ideal_range": "MEDIUM_LONG",
        "win_bonus_pct": 4.5,
        "route_hint_pt": "Spray silencioso através de smokes e posições de crossfire.",
    },
    "M4A4": {
        "ideal_range": "MEDIUM",
        "win_bonus_pct": 4.0,
        "route_hint_pt": "Segurar ângulos médios com burst rápido e reposicionamento.",
    },
    "Galil AR": {
        "ideal_range": "MEDIUM",
        "win_bonus_pct": 1.5,
        "route_hint_pt": "Trocas coordenadas a média distância com apoio de flash.",
    },
    "FAMAS": {
        "ideal_range": "MEDIUM",
        "win_bonus_pct": 1.0,
        "route_hint_pt": "Evitar duelos longos contra AK-47; jogar em crossfire curto/médio.",
    },
    "MP9": {
        "ideal_range": "CLOSE",
        "win_bonus_pct": 0.5,
        "route_hint_pt": "Encurtar distância para ângulos fechados e mobilidade em salto/peek.",
    },
    "MAC-10": {
        "ideal_range": "CLOSE",
        "win_bonus_pct": 0.5,
        "route_hint_pt": "Entrada rápida em ângulos curtos com flash de suporte.",
    },
    "Desert Eagle": {
        "ideal_range": "MEDIUM",
        "win_bonus_pct": -2.0,
        "route_hint_pt": "Jiggle peek disciplinado para procurar headshot único e recuar.",
    },
    "Pistol": {
        "ideal_range": "CLOSE",
        "win_bonus_pct": -6.0,
        "route_hint_pt": "Evitar duelos abertos; jogar em stack ou ângulo muito próximo.",
    },
}

TIER_DEFAULT_WEAPON: dict[str, dict[str, str]] = {
    "ECO": {"CT": "Pistol", "TR": "Pistol"},
    "FORCE_BUY": {"CT": "MP9", "TR": "Desert Eagle"},
    "HALF_BUY": {"CT": "FAMAS", "TR": "Galil AR"},
    "FULL_BUY": {"CT": "M4A1-S", "TR": "AK-47"},
}


def resolve_simulation_weapon_and_budget(
    real_weapon: str | None,
    real_budget: str | None,
    side: str = "TR",
    budget_override: str | None = None,
    weapon_override: str | None = None,
) -> dict[str, Any]:
    """Resolves the effective weapon, budget tier, and ballistic win bonus for simulation."""
    clean_side = "CT" if str(side).upper() == "CT" else "TR"
    budget_tier = (budget_override or real_budget or "FULL_BUY").strip().upper()
    if budget_tier not in TIER_DEFAULT_WEAPON:
        budget_tier = "FULL_BUY"

    if weapon_override and weapon_override.strip():
        weapon = weapon_override.strip()
    elif budget_override and budget_override.strip():
        weapon = TIER_DEFAULT_WEAPON[budget_tier][clean_side]
    elif real_weapon and real_weapon.strip():
        weapon = real_weapon.strip()
    else:
        weapon = TIER_DEFAULT_WEAPON[budget_tier][clean_side]

    profile = WEAPON_PROFILES.get(weapon)
    if profile is None:
        # Match case-insensitive or fallback to Pistol/AK-47
        lower_w = weapon.lower()
        for k, v in WEAPON_PROFILES.items():
            if k.lower() in lower_w or lower_w in k.lower():
                weapon = k
                profile = v
                break
        if profile is None:
            profile = WEAPON_PROFILES["AK-47"] if budget_tier == "FULL_BUY" else WEAPON_PROFILES["Pistol"]

    return {
        "budget_tier": budget_tier,
        "weapon_used": weapon,
        "weapon_bonus_pct": float(profile["win_bonus_pct"]),
        "ideal_range": str(profile["ideal_range"]),
        "route_hint_pt": str(profile["route_hint_pt"]),
    }
