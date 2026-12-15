from typing import Literal
from pydantic import BaseModel, Field


class SimKeyframe(BaseModel):
    t: float = Field(..., ge=0.0, le=60.0)
    x: float = Field(..., ge=0.0, le=100.0)
    y: float = Field(..., ge=0.0, le=100.0)
    yaw: float = 0.0
    z: float | None = None
    alive: bool = True


class SimPlayerActor(BaseModel):
    id: str
    label: str
    role: Literal["YOU", "TEAMMATE", "ENEMY"]
    keyframes: list[SimKeyframe] = Field(..., min_length=1)


class SimRoutePoint(BaseModel):
    x: float = Field(..., ge=0.0, le=100.0)
    y: float = Field(..., ge=0.0, le=100.0)


class SimRoute(BaseModel):
    label_pt: str
    role: Literal["ENTRY", "SUPPORT", "LURK", "RETAKE"] = "ENTRY"
    points: list[SimRoutePoint] = Field(..., min_length=2)


class SimTrajectoryPoint(BaseModel):
    t: float = Field(..., ge=0.0, le=1.0)
    x: float = Field(..., ge=0.0, le=100.0)
    y: float = Field(..., ge=0.0, le=100.0)
    z: float | None = None


class SimUtilityAction(BaseModel):
    type: Literal["SMOKE", "FLASH", "MOLOTOV", "HE"]
    utility_id: int | None = None
    thrower_label: str = "Suporte"
    from_x: float = Field(..., ge=0.0, le=100.0)
    from_y: float = Field(..., ge=0.0, le=100.0)
    to_x: float = Field(..., ge=0.0, le=100.0)
    to_y: float = Field(..., ge=0.0, le=100.0)
    throw_sec: float = Field(..., ge=0.0, le=60.0)
    detonate_sec: float = Field(..., ge=0.0, le=60.0)
    duration_sec: float = Field(default=15.0, ge=0.5, le=25.0)
    throw_type: str = ""
    callout_from: str = ""
    callout_to: str = ""
    note_pt: str = ""
    trajectory: list[SimTrajectoryPoint] = Field(default_factory=list)


class SimCaption(BaseModel):
    t: float = Field(..., ge=0.0, le=60.0)
    text_pt: str


class SimShotExchange(BaseModel):
    t: float = Field(..., ge=0.0, le=60.0)
    shooter_role: Literal["YOU", "TEAMMATE", "ENEMY"] = "YOU"
    from_x: float = Field(..., ge=0.0, le=100.0)
    from_y: float = Field(..., ge=0.0, le=100.0)
    to_x: float = Field(..., ge=0.0, le=100.0)
    to_y: float = Field(..., ge=0.0, le=100.0)
    hit: bool = True
    headshot: bool = False
    weapon: str = "AK-47"


class WinPrediction(BaseModel):
    real_win_pct: float = Field(..., ge=0.0, le=100.0)
    simulated_win_pct: float = Field(..., ge=0.0, le=100.0)
    delta_pct: float = 0.0
    weapon_used: str = "AK-47"
    budget_tier: str = "FULL_BUY"
    player_accuracy_pct: float = 0.0
    player_hs_pct: float = 0.0
    player_spray_pct: float = 0.0
    factors_pt: list[str] = Field(default_factory=list)


class SimulationScenario(BaseModel):
    match_id: int
    round_num: int = 1
    map_slug: str
    side: Literal["CT", "TR"] = "TR"
    title_pt: str
    summary_pt: str
    outcome_pt: str = ""
    utility_verdict_pt: str = ""
    target_zone: str
    duration_sec: float = Field(default=16.0, ge=4.0, le=45.0)
    smoke_radius_pct: float = Field(default=3.22, ge=1.0, le=8.0)
    molotov_radius_pct: float = Field(default=2.64, ge=1.0, le=8.0)
    source: str = "deterministic_engine"
    cached: bool = False
    players: list[SimPlayerActor] = Field(default_factory=list)
    routes: list[SimRoute] = Field(default_factory=list)
    utilities: list[SimUtilityAction] = Field(default_factory=list)
    captions: list[SimCaption] = Field(default_factory=list)
    shot_exchanges: list[SimShotExchange] = Field(default_factory=list)
    win_prediction: WinPrediction | None = None


class SimulateMatchRequest(BaseModel):
    round_num: int = 1
    callout: str = ""
    improvement_text: str
    improvement_key: str = ""
    player_name: str | None = None
    budget_override: str | None = None
    weapon_override: str | None = None
    force_refresh: bool = False
