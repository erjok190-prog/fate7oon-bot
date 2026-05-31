# -*- coding: utf-8 -*-

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List


@dataclass
class Account:
    id: int = 0
    name: str = ""
    server: str = ""
    level: int = 1
    power: int = 0
    credentials_encrypted: str = ""
    is_active: bool = True
    notes: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    last_login: Optional[datetime] = None


@dataclass
class Session:
    id: int = 0
    account_id: int = 0
    start_time: datetime = field(default_factory=datetime.now)
    end_time: Optional[datetime] = None
    status: str = "running"  # running, completed, error
    error_message: str = ""


@dataclass
class ResourceLog:
    id: int = 0
    account_id: int = 0
    session_id: int = 0
    resource_type: str = ""  # wood, gold, food, iron
    amount: int = 0
    collected_at: datetime = field(default_factory=datetime.now)


@dataclass
class BattleLog:
    id: int = 0
    account_id: int = 0
    session_id: int = 0
    boss_name: str = ""
    result: str = ""  # victory, defeat
    rewards: str = ""
    fought_at: datetime = field(default_factory=datetime.now)


@dataclass
class EventLog:
    id: int = 0
    account_id: int = 0
    session_id: int = 0
    event_name: str = ""
    completed: bool = False
    rewards: str = ""
    participated_at: datetime = field(default_factory=datetime.now)


@dataclass
class DetectedElement:
    name: str = ""
    type: str = ""  # button, icon, text, panel
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    confidence: float = 0.0


@dataclass
class ScreenAnalysis:
    state: str = "unknown"
    elements: List[DetectedElement] = field(default_factory=list)
    resources: dict = field(default_factory=dict)
    alerts: List[str] = field(default_factory=list)


@dataclass
class GameState:
    screen_name: str = ""
    description: str = ""
    can_proceed: bool = True
    recommended_action: str = ""


@dataclass
class Action:
    type: str = ""  # click, wait, swipe, type
    target: str = ""  # element name or coordinates
    params: dict = field(default_factory=dict)
