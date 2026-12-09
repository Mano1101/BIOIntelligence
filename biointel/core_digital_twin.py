"""Evidence-aware digital-twin state container for cell-context research.

This module composes supplied observations and explicitly labelled scenarios. It
never infers unmeasured molecular concentrations or claims a validated twin.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any
import json, math

@dataclass
class MolecularObservation:
    entity_id: str
    entity_type: str
    value: float
    unit: str
    assay: str
    evidence_class: str = "measured"
    source: str = "user_supplied"
    replicate_id: str | None = None
    time: float | None = None

class DigitalTwin:
    def __init__(self, cell_model: str, organism: str = "unspecified", context: str = "unspecified"):
        if not cell_model.strip(): raise ValueError("Cell model is required.")
        self.cell_model, self.organism, self.context = cell_model.strip(), organism, context
        self.observations: list[dict[str, Any]] = []
        self.scenarios: list[dict[str, Any]] = []

    def add_observation(self, observation: MolecularObservation | dict) -> dict:
        row = asdict(observation) if isinstance(observation, MolecularObservation) else dict(observation)
        required = ("entity_id", "entity_type", "value", "unit", "assay")
        if any(not str(row.get(k, "")).strip() for k in required): raise ValueError("Observation requires entity_id, entity_type, value, unit and assay.")
        row["value"] = float(row["value"])
        if not math.isfinite(row["value"]): raise ValueError("Observation value must be finite.")
        if row.get("evidence_class", "measured") not in {"measured", "curated", "predicted", "inferred", "user_hypothesis"}: raise ValueError("Unsupported evidence class.")
        row.setdefault("evidence_class", "measured"); row.setdefault("source", "user_supplied")
        self.observations.append(row); return row

    def add_scenario(self, name: str, perturbation: str, target: str, direction: str, rationale: str = "") -> dict:
        if direction not in {"increase", "decrease", "knockout", "inhibit", "activate", "vehicle", "control"}: raise ValueError("Unsupported perturbation direction.")
        if not all(str(x).strip() for x in (name, perturbation, target)): raise ValueError("Scenario name, perturbation and target are required.")
        row = {"name": name, "perturbation": perturbation, "target": target, "direction": direction,
               "rationale": rationale, "evidence_class": "user_hypothesis", "status": "scenario_only_not_simulated"}
        self.scenarios.append(row); return row

    def snapshot(self) -> dict:
        return {"schema": "biointelligence.digital_twin.v1", "cell_model": self.cell_model,
                "organism": self.organism, "biological_context": self.context,
                "observations": self.observations, "scenarios": self.scenarios,
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "status": "data_composed_model_not_validated",
                "quality_summary": {"observation_count": len(self.observations),
                    "measured_count": sum(x.get("evidence_class") == "measured" for x in self.observations),
                    "scenario_count": len(self.scenarios),
                    "unique_assays": sorted({x["assay"] for x in self.observations})},
                "guardrails": ["A digital-twin workspace is not automatically a predictive cell model.",
                    "Only entered observations are reported as measured.",
                    "Scenarios are hypotheses until connected to a calibrated mechanistic model.",
                    "Record cell authentication, passage, batch, dose, time, units and biological replicate metadata."]}

    def export_json(self, path: str) -> str:
        from pathlib import Path
        p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.snapshot(), indent=2, ensure_ascii=False), encoding="utf-8")
        return str(p.resolve())
