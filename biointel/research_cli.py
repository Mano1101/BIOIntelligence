"""Command-line access to BIOINTELLIGENCE research-intelligence engines."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from .core_gene_impact import analyse_single_gene, export_analysis
from .core_reaction_discovery import (
    search_formula, search_rhea_by_chebi, check_reaction_balance, export_json
)
from .core_pathway_db import default_database_path
from .core_cell_intelligence import build_stimulation_graph, render_network_svg, CellKnowledgeStore, search_cell_lines
from .core_universal_intelligence import search_workspace
from .core_technique_intelligence import search_techniques
from .core_research_workspace import ResearchWorkspace, render_interactive_html, export_graphml
from .core_antibody_model import analyse_antibody, inspect_structure
from .core_virtual_cell import simulate_virtual_cell, import_timecourse_csv, export_simulation, calibrate_virtual_cell
from .core_virtual_cell_3d import render_virtual_cell_3d
from .core_advanced_suite import (orchestrate_query, LocalKnowledgeGraph, build_experiment_blueprint, resource_report, check_md_readiness, run_gromacs_check, run_vina_docking)


def main(argv=None):
    p = argparse.ArgumentParser(prog="biointel-research",
        description="Traceable gene/pathway and molecular reaction discovery.")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gene", help="Single-gene pathway and interaction exploration")
    g.add_argument("gene")
    g.add_argument("--taxon", type=int, default=9606)
    g.add_argument("--pathway-db", default=default_database_path())
    g.add_argument("--gene-id-db", default="")
    g.add_argument("--score", type=int, default=400)
    g.add_argument("--limit", type=int, default=10)
    g.add_argument("--out", default="gene_impact.json")
    f = sub.add_parser("formula", help="Resolve formula to PubChem identity candidates")
    f.add_argument("formula"); f.add_argument("--limit", type=int, default=25)
    f.add_argument("--out", default="formula_candidates.json")
    r = sub.add_parser("rhea", help="Search Rhea by ChEBI identifier")
    r.add_argument("chebi_id"); r.add_argument("--limit", type=int, default=100)
    r.add_argument("--out", default="rhea_reactions.json")
    c = sub.add_parser("cellnet", help="Build an evidence-labelled cell stimulation network")
    c.add_argument("--cell", required=True)
    c.add_argument("--stimulus", required=True)
    c.add_argument("--genes", required=True, help="Comma-separated seed genes, e.g. TLR4,MYD88,RELA")
    c.add_argument("--taxon", type=int, default=9606)
    c.add_argument("--offline", action="store_true")
    c.add_argument("--out", default="cell_stimulation_network.json")
    c.add_argument("--svg", default="cell_stimulation_network.svg")
    c.add_argument("--db", default="biointel_cell_knowledge.sqlite")
    cs = sub.add_parser("cellsearch", help="Search Cellosaurus cell-line records")
    cs.add_argument("query")
    cs.add_argument("--out", default="cell_line_search.json")
    b = sub.add_parser("balance", help="Check atom balance for a supplied equation")
    b.add_argument("--reactants", required=True, help="e.g. H2:2,O2:1")
    b.add_argument("--products", required=True, help="e.g. H2O:2")
    b.add_argument("--out", default="reaction_balance.json")
    u = sub.add_parser("search", help="Universal biological keyword router")
    u.add_argument("query"); u.add_argument("--out", default="biological_search.json")
    t = sub.add_parser("technique", help="Search experimental technique catalogue")
    t.add_argument("query"); t.add_argument("--out", default="technique_results.json")
    w = sub.add_parser("visualize", help="Create interactive HTML and GraphML from a saved network JSON")
    w.add_argument("network_json"); w.add_argument("--html", default="molecular_network.html"); w.add_argument("--graphml", default="molecular_network.graphml"); w.add_argument("--out", default="visualization_export.json")
    ab = sub.add_parser("antibody", help="Validate antibody/antigen sequences and create a modelling hand-off")
    ab.add_argument("--heavy", required=True, help="Heavy-chain amino-acid sequence")
    ab.add_argument("--light", default="", help="Optional light-chain sequence")
    ab.add_argument("--antigen", default="", help="Optional antigen amino-acid sequence")
    ab.add_argument("--out", default="antibody_model.json")
    st = sub.add_parser("structure-inspect", help="Inspect a PDB/mmCIF structure file")
    st.add_argument("structure")
    st.add_argument("--out", default="structure_inspection.json")
    vc = sub.add_parser("virtual-cell", help="Run an explicitly uncalibrated illustrative ODE scenario")
    vc.add_argument("--duration", type=float, default=240)
    vc.add_argument("--dt", type=float, default=1)
    vc.add_argument("--stimulus", type=float, default=1)
    vc.add_argument("--data", default="", help="Optional experimental time-course CSV to validate/import")
    vc.add_argument("--calibrate", action="store_true", help="Fit supported model readouts with biological-replicate holdout")
    vc.add_argument("--out", default="virtual_cell_simulation.json")
    v3 = sub.add_parser("virtual-cell-3d", help="Generate interactive illustrative 3D cell HTML")
    v3.add_argument("--cell", default="Generic mammalian cell")
    v3.add_argument("--out", default="biointel_virtual_cell_3d.html")
    orch = sub.add_parser("orchestrate", help="Route a biological question to relevant research engines")
    orch.add_argument("query"); orch.add_argument("--out", default="research_route.json")
    kg = sub.add_parser("kg-add-entity", help="Add an entity to the local evidence knowledge graph")
    kg.add_argument("--id", required=True); kg.add_argument("--kind", required=True); kg.add_argument("--label", required=True); kg.add_argument("--organism", default=""); kg.add_argument("--context", default=""); kg.add_argument("--db", default="biointel_knowledge_graph.sqlite"); kg.add_argument("--out", default="kg_entity.json")
    ke = sub.add_parser("kg-add-edge", help="Add a provenance-labelled edge to the local knowledge graph")
    ke.add_argument("--source", required=True); ke.add_argument("--target", required=True); ke.add_argument("--relation", required=True); ke.add_argument("--evidence", required=True, choices=["measured","curated","physical_interaction","functional_association","predicted","inferred","user_hypothesis"]); ke.add_argument("--source-name", default=""); ke.add_argument("--reference", default=""); ke.add_argument("--confidence", type=float, default=None); ke.add_argument("--db", default="biointel_knowledge_graph.sqlite"); ke.add_argument("--out", default="kg_edge.json")
    kq = sub.add_parser("kg-query", help="Explore a local knowledge graph neighborhood")
    kq.add_argument("entity_id"); kq.add_argument("--depth", type=int, default=1); kq.add_argument("--evidence", default=""); kq.add_argument("--db", default="biointel_knowledge_graph.sqlite"); kq.add_argument("--out", default="kg_neighborhood.json")
    ep = sub.add_parser("experiment-plan", help="Create a cell-stimulation experiment design blueprint")
    ep.add_argument("--cell", required=True); ep.add_argument("--stimulus", required=True); ep.add_argument("--dose", default="not specified"); ep.add_argument("--duration", default="not specified"); ep.add_argument("--readouts", required=True); ep.add_argument("--controls", default="untreated/vehicle"); ep.add_argument("--replicates", type=int, default=3); ep.add_argument("--timepoints", default=""); ep.add_argument("--out", default="experiment_blueprint.json")
    rc = sub.add_parser("resource-check", help="Report available local computational resources and tools")
    rc.add_argument("--out", default="resource_report.json")
    md = sub.add_parser("md-check", help="Check GROMACS/OpenMM availability or inspect a GROMACS TPR")
    md.add_argument("--engine", choices=["gromacs","openmm"], default="gromacs"); md.add_argument("--tpr", default=""); md.add_argument("--out", default="md_readiness.json")
    dock = sub.add_parser("vina-dock", help="Run AutoDock Vina when installed and inputs are prepared")
    dock.add_argument("--receptor", required=True); dock.add_argument("--ligand", required=True); dock.add_argument("--config", required=True); dock.add_argument("--output", default="vina_out.pdbqt"); dock.add_argument("--timeout", type=int, default=3600); dock.add_argument("--out", default="docking_run.json")
    a = p.parse_args(argv)
    try:
        if a.cmd == "orchestrate":
            result = orchestrate_query(a.query)
        elif a.cmd == "kg-add-entity":
            graph=LocalKnowledgeGraph(a.db); eid=graph.add_entity(a.id,a.kind,a.label,a.organism or None,a.context or None); result={"entity_id":eid,"database":a.db,"status":"saved"}
        elif a.cmd == "kg-add-edge":
            graph=LocalKnowledgeGraph(a.db); edge=graph.add_edge(a.source,a.target,a.relation,a.evidence,a.source_name or None,reference=a.reference or None,confidence=a.confidence); result={"edge_id":edge,"database":a.db,"status":"saved"}
        elif a.cmd == "kg-query":
            graph=LocalKnowledgeGraph(a.db); result=graph.neighborhood(a.entity_id,a.depth,[x for x in a.evidence.split(",") if x] or None)
        elif a.cmd == "experiment-plan":
            result=build_experiment_blueprint(a.cell,a.stimulus,a.dose,a.duration,[x.strip() for x in a.readouts.split(",") if x.strip()],[x.strip() for x in a.controls.split(",") if x.strip()],a.replicates,[x.strip() for x in a.timepoints.split(",") if x.strip()])
        elif a.cmd == "resource-check":
            result=resource_report()
        elif a.cmd == "md-check":
            result=run_gromacs_check(a.tpr) if a.tpr else check_md_readiness(a.engine)
        elif a.cmd == "vina-dock":
            result=run_vina_docking(a.receptor,a.ligand,a.config,a.output,a.timeout)
        elif a.cmd == "antibody":
            result = analyse_antibody(a.heavy, a.light or None, a.antigen or None)
        elif a.cmd == "structure-inspect":
            result = inspect_structure(a.structure)
        elif a.cmd == "virtual-cell":
            result = simulate_virtual_cell(a.duration, a.dt, a.stimulus)
            if a.data:
                imported = import_timecourse_csv(a.data)
                result["experimental_data_import"] = imported
                if a.calibrate: result["calibration"] = calibrate_virtual_cell(imported)
            elif a.calibrate:
                raise ValueError("--calibrate requires --data with time-course CSV observations.")
        elif a.cmd == "virtual-cell-3d":
            path = render_virtual_cell_3d(a.out, a.cell)
            result = {"html":path,"status":"scene_generated","rendering":"Three.js CDN required for 3D rendering; offline fallback message included","scientific_status":"illustrative_geometry_not_a_cell_reconstruction"}
        elif a.cmd == "search":
            result = search_workspace(a.query)
        elif a.cmd == "technique":
            result = {"query":a.query,"results":search_techniques(a.query)}
        elif a.cmd == "visualize":
            with open(a.network_json,encoding="utf-8") as fh: result=json.load(fh)
            render_interactive_html(result,a.html)
            export_graphml(result,a.graphml)
            result={"html":str(Path(a.html).resolve()),"graphml":str(Path(a.graphml).resolve()),"nodes":len(result.get("nodes",{})),"edges":len(result.get("edges",[]))}
        elif a.cmd == "gene":
            result = analyse_single_gene(a.gene, a.taxon, a.pathway_db,
                a.gene_id_db or None, a.score, a.limit)
        elif a.cmd == "cellnet":
            result = build_stimulation_graph(a.cell, a.stimulus,
                [x.strip() for x in a.genes.split(",") if x.strip()],
                a.taxon, not a.offline)
            export_json(result, a.out)
            render_network_svg(result, a.svg)
            store = CellKnowledgeStore(a.db)
            network_id = store.save_network(result)
            result["local_archive"] = {"database":a.db,"network_id":network_id}
        elif a.cmd == "cellsearch":
            result = search_cell_lines(a.query)
        elif a.cmd == "formula":
            result = search_formula(a.formula, a.limit)
        elif a.cmd == "rhea":
            result = {"query": a.chebi_id, "reactions": search_rhea_by_chebi(a.chebi_id, a.limit)}
        else:
            def parse(s):
                out=[]
                for item in s.split(","):
                    formula, coeff = item.strip().split(":")
                    out.append((formula.strip(), float(coeff)))
                return out
            result = check_reaction_balance(parse(a.reactants), parse(a.products))
        export_json(result, a.out)
        print(json.dumps({"output":str(Path(a.out).resolve()), "result":result},
                         indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
