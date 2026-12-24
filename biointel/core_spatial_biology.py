"""Spatial neighbourhood analysis for cell-centroid tables."""
from __future__ import annotations
import math

def spatial_neighborhoods(cells: list[dict], radius: float, x_key: str="x", y_key: str="y") -> dict:
    if radius <= 0 or not math.isfinite(float(radius)): raise ValueError("Radius must be positive and finite.")
    parsed=[]
    for i,c in enumerate(cells):
        if not c.get("cell_id"): raise ValueError(f"Cell row {i+1} lacks cell_id.")
        x,y=float(c[x_key]),float(c[y_key])
        if not math.isfinite(x) or not math.isfinite(y): raise ValueError("Coordinates must be finite.")
        parsed.append({**c,"_x":x,"_y":y})
    out=[]
    for a in parsed:
        neighbours=[]
        for b in parsed:
            if a["cell_id"]==b["cell_id"]: continue
            d=math.hypot(a["_x"]-b["_x"],a["_y"]-b["_y"])
            if d<=radius: neighbours.append({"cell_id":b["cell_id"],"cell_type":b.get("cell_type","unknown"),"distance":d})
        out.append({"cell_id":a["cell_id"],"cell_type":a.get("cell_type","unknown"),"neighbor_count":len(neighbours),"neighbors":sorted(neighbours,key=lambda z:z["distance"])})
    return {"radius":radius,"coordinate_units":"input_coordinate_units","cells":out,"status":"descriptive_spatial_analysis","warning":"Centroid proximity does not establish physical contact or signalling."}
