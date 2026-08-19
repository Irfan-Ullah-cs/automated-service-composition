from dataclasses import dataclass, field
from typing import List, Dict, Optional


@dataclass
class Trigger:
    thing: str
    event: str
    outputs: Dict
    for_label: Optional[str] = None


@dataclass
class Action:
    thing: str
    action: str
    params: Dict
    for_trigger: Optional[str] = None


@dataclass
class PropertyRead:
    thing: str
    property_name: str
    guard_action: str
    check_operator: str
    check_value: str


@dataclass
class Condition:
    source: str
    operator: str
    value: str
    then_action: str


@dataclass
class DataFlow:
    for_trigger: str
    source_field: str
    target_thing: str
    target_action: str
    target_param: str


@dataclass
class ComputedField:
    name: str
    expression: str


@dataclass
class ExclusiveBranchAction:
    thing: str
    action: str
    params: Dict


@dataclass
class ExclusiveBranch:
    source: str
    operator: str
    value: str
    actions: List[ExclusiveBranchAction]


@dataclass
class Composition:
    triggers: List[Trigger] = field(default_factory=list)
    actions: List[Action] = field(default_factory=list)
    property_reads: List[PropertyRead] = field(default_factory=list)
    conditions: List[Condition] = field(default_factory=list)
    data_flows: List[DataFlow] = field(default_factory=list)
    trigger_relation: str = "OR"
    computed_fields: List[ComputedField] = field(default_factory=list)
    exclusive_branches: List[ExclusiveBranch] = field(default_factory=list)
    raw_text: str = ""