"""Transparent ligand-receptor expression matching from user-supplied matrices."""
from __future__ import annotations

def score_cell_communication(expression: dict, interactions: list[dict], source_cell: str, target_cell: str) -> dict:
    """Rank candidate pairs by min(source ligand, target receptor) expression.

    Expression values must be comparable normalized values. This is a screening
    score, not proof of secretion, binding, directionality or functional signalling.
    """
    if source_cell not in expression or target_cell not in expression: raise ValueError("Both source and target cell expression profiles are required.")
    src, dst = expression[source_cell], expression[target_cell]
    results=[]
    for pair in interactions:
        ligand, receptor = pair.get("ligand"), pair.get("receptor")
        if not ligand or not receptor: continue
        try: lv, rv = float(src.get(ligand, 0)), float(dst.get(receptor, 0))
        except (TypeError, ValueError): continue
        if lv < 0 or rv < 0: raise ValueError("Expression values must be non-negative.")
        results.append({"ligand":ligand,"receptor":receptor,"source_cell":source_cell,"target_cell":target_cell,
            "source_ligand_expression":lv,"target_receptor_expression":rv,"screening_score":min(lv,rv),
            "database":pair.get("database", "user_supplied"),"evidence_class":"expression_based_candidate"})
    results.sort(key=lambda x:x["screening_score"], reverse=True)
    return {"candidates":results,"method":"minimum of source ligand and target receptor expression",
        "status":"candidate_screen_not_functional_validation","limitations":["No evidence of ligand secretion or receptor occupancy is inferred.","Expression units and normalization must be comparable.","Co-expression alone does not establish cell-cell communication."]}
