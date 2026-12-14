from typing import Any, Literal
from pydantic import BaseModel, Field


SideType = Literal["CT", "TR"]
SideRelevanceType = Literal["CT", "TR", "BOTH"]
UtilityType = Literal["SMOKE", "MOLOTOV", "FLASH", "HE"]
ThrowType = Literal[
    "JUMPTHROW",
    "W_JUMPTHROW",
    "LEFT_CLICK",
    "RIGHT_CLICK",
    "LEFT_RIGHT_CLICK",
    "RUNNING",
    "WALK_JUMPTHROW",
]
DifficultyType = Literal["EASY", "MEDIUM", "HARD"]
BuyTierType = Literal["ECO", "FORCE_BUY", "HALF_BUY", "FULL_BUY"]
WeaponCategoryType = Literal["PISTOL", "SMG", "RIFLE", "SNIPER", "SHOTGUN", "LMG"]


# ---------- Maps ----------


class MapSummaryOut(BaseModel):
    id: int
    slug: str
    name: str
    active_duty: bool
    radar_image_url: str
    tactical_focus: str = ""
    meta_note: str = ""
    callouts_count: int = 0
    lineups_count: int = 0


# ---------- Callouts ----------


class CalloutBase(BaseModel):
    name_en: str = Field(..., min_length=1, max_length=80)
    aliases_en: list[str] = Field(default_factory=list)
    name_pt: str = Field(..., min_length=1, max_length=100)
    description_pt: str = ""
    radar_x: float = Field(..., ge=0.0, le=100.0, description="Normalized X coordinate (0-100) on radar")
    radar_y: float = Field(..., ge=0.0, le=100.0, description="Normalized Y coordinate (0-100) on radar")
    side_relevance: SideRelevanceType = "BOTH"
    tip_pt: str = ""


class CalloutCreate(CalloutBase):
    pass


class CalloutOut(CalloutBase):
    id: int
    map_id: int
    map_slug: str


# ---------- Lineups ----------


class LineupBase(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    side: SideType
    utility_type: UtilityType
    from_callout: str = Field(..., min_length=1, max_length=80)
    to_callout: str = Field(..., min_length=1, max_length=80)
    throw_type: ThrowType = "JUMPTHROW"
    difficulty: DifficultyType = "EASY"
    instructions_pt: str = Field(..., min_length=2)
    position_image_url: str = ""
    aim_image_url: str = ""
    result_image_url: str = ""
    video_url: str = ""
    tags: list[str] = Field(default_factory=list)


class LineupCreate(LineupBase):
    map_slug: str = Field(..., min_length=1, max_length=40)


class LineupUpdate(BaseModel):
    title: str | None = None
    side: SideType | None = None
    utility_type: UtilityType | None = None
    from_callout: str | None = None
    to_callout: str | None = None
    throw_type: ThrowType | None = None
    difficulty: DifficultyType | None = None
    instructions_pt: str | None = None
    position_image_url: str | None = None
    aim_image_url: str | None = None
    result_image_url: str | None = None
    video_url: str | None = None
    tags: list[str] | None = None


class LineupOut(LineupBase):
    id: int
    map_id: int
    map_slug: str
    created_at: str


# ---------- Player Stats ----------


class WeaponStatsIn(BaseModel):
    weapon_name: str
    category: WeaponCategoryType = "RIFLE"
    matches_played: int = Field(default=0, ge=0)
    buys_count: int = Field(default=0, ge=0)
    kills: int = Field(default=0, ge=0)
    deaths: int = Field(default=0, ge=0)
    adr: float = Field(default=0.0, ge=0.0)
    hs_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    win_rate_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class WeaponStatsOut(WeaponStatsIn):
    id: int
    kd_ratio: float
    updated_at: str


class ZoneStatsIn(BaseModel):
    map_slug: str
    callout_name: str
    side: SideType
    engagements: int = Field(default=0, ge=0)
    kills: int = Field(default=0, ge=0)
    deaths: int = Field(default=0, ge=0)
    opening_kills: int = Field(default=0, ge=0)
    opening_deaths: int = Field(default=0, ge=0)


class ZoneStatsOut(ZoneStatsIn):
    id: int
    success_rate_pct: float
    updated_at: str


class UtilityEfficiencyOut(BaseModel):
    id: int
    map_slug: str
    bought_count: int
    thrown_count: int
    wasted_on_death_count: int
    flash_assists: int
    usage_rate_pct: float
    updated_at: str


# ---------- Economy & Tactical Decision ----------


class EconomyRequest(BaseModel):
    map_slug: str = "mirage"
    side: SideType = "CT"
    money: int = Field(..., ge=0, le=16000)
    buy_tier_override: BuyTierType | None = None
    round_number: int = Field(default=4, ge=1, le=60)
    score_us: int = Field(default=0, ge=0, le=40)
    score_them: int = Field(default=0, ge=0, le=40)
    loss_bonus_level: int = Field(default=0, ge=0, le=4)
    has_armor: bool = False
    has_helmet: bool = False
    has_defuse_kit: bool = False
    team_avg_money: int | None = Field(default=None, ge=0, le=16000)


class EconomyRecommendationOut(BaseModel):
    map_slug: str
    side: SideType
    money: int
    round_number: int
    score_us: int
    score_them: int
    loss_bonus_amount: int
    next_round_min_money: int
    buy_tier: BuyTierType
    primary_weapon: str
    secondary_weapon: str
    armor: str
    utility_loadout: list[str]
    estimated_cost: int
    remaining_money: int
    recommended_position: str
    priority_utility: str
    reasoning_pt: str
    source: Literal["rules+stats", "llm"] = "rules+stats"


# ---------- Quick Command ----------


class CommandRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=300)
    current_map_slug: str | None = None
    current_side: SideType | None = None
    broadcast: bool = True


class CommandResponse(BaseModel):
    intent: Literal["SHOW_LINEUP", "HIGHLIGHT_CALLOUT", "SWITCH_MAP", "ECONOMY_ADVICE", "UNKNOWN"]
    resolved_map_slug: str | None = None
    callout: CalloutOut | None = None
    lineups: list[LineupOut] = Field(default_factory=list)
    message_pt: str
    broadcasted: bool = False


# ---------- CS2 Game State Integration (GSI) ----------


class GsiPayload(BaseModel):
    auth: dict[str, Any] | None = None
    map: dict[str, Any] | None = None
    round: dict[str, Any] | None = None
    player: dict[str, Any] | None = None
    previously: dict[str, Any] | None = None


class GsiStateOut(BaseModel):
    active: bool = False
    map_slug: str | None = None
    phase: str | None = None
    round_phase: str | None = None
    side: SideType | None = None
    money: int | None = None
    health: int | None = None
    armor: int | None = None
    helmet: bool = False
    defusekit: bool = False
    score_ct: int = 0
    score_t: int = 0
    recommendation: EconomyRecommendationOut | None = None


# ---------- WebSocket Events ----------


class WsEvent(BaseModel):
    type: Literal[
        "CONNECTED",
        "MAP_SWITCHED",
        "CALLOUT_HIGHLIGHTED",
        "LINEUP_FOCUSED",
        "GSI_UPDATE",
        "ECONOMY_UPDATED",
        "COMMAND_RESULT",
        "JOB_UPDATED",
    ]
    payload: dict[str, Any] = Field(default_factory=dict)
