"""Integrated advanced research services for BIOINTELLIGENCE v1.6.0.

This module provides reproducible orchestration and safe hand-offs to installed
scientific tools. It does not pretend that a workflow hand-off is a completed
molecular simulation or experimentally validated biological result.
"""
from __future__ import annotations
import importlib.util, json, os, platform, shutil, sqlite3, subprocess, time
from pathlib import Path
from typing import Any

ENGINE_CATALOG = {
    "molecular": {"label":"Molecular intelligence", "keywords":["gene","protein","dna","rna","sequence","variant","ptm"], "modules":["core_seq","core_protein","core_varcall","core_rnaseq"]},
    "cell": {"label":"Cell and virtual-cell intelligence", "keywords":["cell","stimulation","lps","tnf","il1","egf","microglia","macrophage"], "modules":["core_cell_intelligence","core_virtual_cell","core_virtual_cell_3d"]},
    "structure": {"label":"Structural biology and docking", "keywords":["docking","structure","binding pocket","protein complex","ligand","molecular dynamics"], "modules":["core_struct","core_structtools"]},
    "antibody": {"label":"Antibody and immunology", "keywords":["antibody","antigen","cdr","adc","nanobody","bispecific"], "modules":["core_antibody_model","core_bioconjugation"]},
    "pathway": {"label":"Pathway and mechanism intelligence", "keywords":["pathway","signalling","signaling","nfkb","mapk","mechanism"], "modules":["core_reactome","core_gene_impact","core_mechanism"]},
    "omics": {"label":"Multi-omics intelligence", "keywords":["omics","rnaseq","transcriptomics","proteomics","metabolomics","single cell","spatial"], "modules":["core_rnaseq","core_proteomics","core_singlecell"]},
    "imaging": {"label":"Microscopy and image analysis", "keywords":["microscopy","histology","staining","golgi","luxol","immunofluorescence","cellpose"], "modules":["core_staining","core_imaging"]},
    "chemistry": {"label":"Chemistry and drug discovery", "keywords":["chemical","reaction","smiles","drug","compound","chebi","rhea"], "modules":["core_chemistry","core_reaction_discovery"]},
    "neuroscience": {"label":"Neuroscience intelligence", "keywords":["neuron","brain","hippocampus","cortex","myelin","behaviour","behavior"], "modules":["core_neuro","core_neuro_report"]},
    "experiment": {"label":"Experimental design and assay intelligence", "keywords":["experiment","assay","elisa","western blot","qpcr","flow cytometry","replicate"], "modules":["core_experiment","core_assays","core_replicate_statistics"]},
    "cell_communication": {"label":"Cell-cell communication", "keywords":["ligand receptor","cell communication","cellchat","nichenet","cell-cell"], "modules":["core_cell_communication","core_singlecell"]},
    "spatial": {"label":"Spatial and tissue intelligence", "keywords":["spatial transcriptomics","spatial biology","tissue neighborhood","cell centroid"], "modules":["core_spatial_biology","core_microscopy_3d"]},
    "gene_editing": {"label":"Gene editing and synthetic biology", "keywords":["crispr","guide rna","base editing","prime editing","gene knockout"], "modules":["core_gene_editing","core_guides"]},
    "metabolism": {"label":"Metabolic modelling", "keywords":["metabolic flux","flux balance","fba","metabolic pathway","glycolysis"], "modules":["core_metabolic","core_multiomics"]},
    "digital_twin": {"label":"Digital twin cell", "keywords":["digital twin","virtual cell","cell state","cell model"], "modules":["core_digital_twin","core_virtual_cell","core_virtual_cell_3d"]},
    "literature": {"label":"Literature and discovery", "keywords":["paper","pubmed","literature","research gap","hypothesis","reference"], "modules":["core_literature","core_discovery"]},
}

class LocalKnowledgeGraph:
    """Small local SQLite graph with explicit provenance for every edge."""
    def __init__(self, path: str|Path="biointel_knowledge_graph.sqlite"):
        self.path=str(path); Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        with self._db() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS entities(id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL, organism TEXT, context TEXT, metadata TEXT NOT NULL DEFAULT '{}');
            CREATE TABLE IF NOT EXISTS edges(id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, target TEXT NOT NULL, relation TEXT NOT NULL, evidence_class TEXT NOT NULL, source_name TEXT, accession TEXT, reference TEXT, confidence REAL, context TEXT, metadata TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL, FOREIGN KEY(source) REFERENCES entities(id), FOREIGN KEY(target) REFERENCES entities(id));
            CREATE INDEX IF NOT EXISTS edge_source_idx ON edges(source); CREATE INDEX IF NOT EXISTS edge_target_idx ON edges(target);''')
    def _db(self):
        c=sqlite3.connect(self.path); c.row_factory=sqlite3.Row; return c
    def add_entity(self, entity_id:str, kind:str, label:str, organism:str|None=None, context:str|None=None, metadata:dict|None=None):
        if not entity_id.strip() or not kind.strip() or not label.strip(): raise ValueError('Entity id, kind and label are required.')
        with self._db() as c: c.execute('INSERT INTO entities VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET kind=excluded.kind,label=excluded.label,organism=excluded.organism,context=excluded.context,metadata=excluded.metadata',(entity_id,kind,label,organism,context,json.dumps(metadata or {},sort_keys=True)))
        return entity_id
    def add_edge(self, source:str,target:str,relation:str,evidence_class:str,source_name:str|None=None,accession:str|None=None,reference:str|None=None,confidence:float|None=None,context:str|None=None,metadata:dict|None=None):
        if evidence_class not in {'measured','curated','physical_interaction','functional_association','predicted','inferred','user_hypothesis'}: raise ValueError('Unsupported evidence class.')
        if confidence is not None and not 0<=float(confidence)<=1: raise ValueError('Confidence must be between 0 and 1.')
        with self._db() as c:
            for eid in (source,target):
                if not c.execute('SELECT 1 FROM entities WHERE id=?',(eid,)).fetchone(): raise ValueError(f'Unknown graph entity: {eid}')
            cur=c.execute('INSERT INTO edges(source,target,relation,evidence_class,source_name,accession,reference,confidence,context,metadata,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(source,target,relation,evidence_class,source_name,accession,reference,confidence,context,json.dumps(metadata or {},sort_keys=True),time.time()))
            return cur.lastrowid
    def neighborhood(self, entity_id:str, depth:int=1, evidence_classes:list[str]|None=None):
        if not 1<=depth<=4: raise ValueError('Depth must be between 1 and 4.')
        with self._db() as c:
            if not c.execute('SELECT 1 FROM entities WHERE id=?',(entity_id,)).fetchone(): return {'entities':[],'edges':[],'query':entity_id}
            seen={entity_id}; frontier={entity_id}; edges=[]
            for _ in range(depth):
                if not frontier: break
                marks=','.join('?' for _ in frontier); args=list(frontier)
                q=f'SELECT * FROM edges WHERE source IN ({marks}) OR target IN ({marks})'; args+=list(frontier)
                if evidence_classes:
                    q+=' AND evidence_class IN ('+','.join('?' for _ in evidence_classes)+')'; args+=evidence_classes
                batch=c.execute(q,args).fetchall(); nxt=set()
                for e in batch:
                    d=dict(e)
                    if d['id'] not in {x['id'] for x in edges}: edges.append(d)
                    other=d['target'] if d['source'] in frontier else d['source']
                    if other not in seen: nxt.add(other)
                seen|=nxt; frontier=nxt
            ids=','.join('?' for _ in seen); ents=[dict(x) for x in c.execute(f'SELECT * FROM entities WHERE id IN ({ids})',list(seen)).fetchall()]
        for e in ents: e['metadata']=json.loads(e['metadata'])
        for e in edges: e['metadata']=json.loads(e['metadata'])
        return {'query':entity_id,'depth':depth,'entities':ents,'edges':edges,'evidence_policy':'Every edge retains its evidence class and source metadata.'}


def orchestrate_query(query:str)->dict:
    q=(query or '').strip().lower()
    if not q: raise ValueError('Enter a biological keyword or research question.')
    matches=[]
    for key,engine in ENGINE_CATALOG.items():
        hits=[kw for kw in engine['keywords'] if kw in q]
        if hits: matches.append({'engine':key,'label':engine['label'],'matched_terms':hits,'modules':engine['modules']})
    # Rank multi-domain questions without forcing a single interpretation.
    return {'query':query,'intent':'multi_engine' if len(matches)>1 else ('single_engine' if matches else 'unresolved'),
            'recommended_engines':matches,'available_engines':list(ENGINE_CATALOG),
            'next_steps':['Confirm organism and biological context.','Retrieve source-backed entities and evidence.','Build a provenance-preserving knowledge graph.','Select compatible analysis or visualization engines.','Save parameters, versions and outputs locally.'],
            'scientific_guardrails':['Keyword matching is routing, not biological interpretation.','No causal mechanism is asserted without supporting evidence.','Predictions and user hypotheses must remain distinct from measured observations.']}


def build_experiment_blueprint(cell:str, stimulus:str, dose:str, duration:str, readouts:list[str], controls:list[str]|None=None, replicates:int=3, timepoints:list[str]|None=None)->dict:
    if not cell.strip() or not stimulus.strip(): raise ValueError('Cell model and stimulus are required.')
    if replicates<2: raise ValueError('Use at least two biological replicates for this planning template; justify final sample size separately.')
    if not readouts: raise ValueError('Provide at least one readout.')
    return {'experiment_type':'cell_stimulation_design_blueprint','cell_model':cell,'stimulus':stimulus,'dose_as_entered':dose,'duration_as_entered':duration,'timepoints':timepoints or [],'readouts':readouts,'controls':controls or ['Untreated/vehicle control'],'biological_replicates_planned':replicates,'recommended_metadata':['cell authentication','mycoplasma status','passage number','cell density/confluence','medium and serum lot','stimulus lot','treatment start/end time','biological replicate ID','technical replicate ID','batch/operator'],'analysis_plan':['Inspect raw distributions and missingness.','Plot individual biological replicates.','Use an analysis appropriate to the design and repeated measurements.','Report effect sizes and uncertainty, not only p-values.'],'status':'design_template_not_experimental_protocol','warnings':['This is a planning template, not a validated dose recommendation.','Determine dose, exposure duration and sample size from cell-specific literature and pilot experiments.','Technical replicates are not independent biological replicates.']}


def resource_report()->dict:
    try:
        import psutil
        vm=psutil.virtual_memory(); disk=psutil.disk_usage(str(Path.home()))
        mem={'total_gb':round(vm.total/1024**3,2),'available_gb':round(vm.available/1024**3,2),'percent_used':vm.percent}
        storage={'total_gb':round(disk.total/1024**3,2),'free_gb':round(disk.free/1024**3,2),'percent_used':disk.percent}
    except Exception: mem=storage={'status':'install psutil for RAM/disk telemetry'}
    commands={x:shutil.which(x) for x in ['python','gmx','vina','obabel','pymol','Rscript']}
    packages={x:bool(importlib.util.find_spec(x)) for x in ['numpy','scipy','Bio','rdkit','openmm','pandas','torch','cellpose','stardist','PySide6','pyqtgraph']}
    return {'platform':platform.platform(),'processor':platform.processor(),'cpu_count':os.cpu_count(),'memory':mem,'storage':storage,'executables':commands,'python_packages':packages,'notes':['GPU detection is not universal; inspect vendor tooling separately.','Installed executable does not imply configured force fields, data files or licences.']}


def check_md_readiness(engine:str='gromacs')->dict:
    e=engine.lower()
    if e=='gromacs':
        exe=shutil.which('gmx'); return {'engine':'GROMACS','available':bool(exe),'executable':exe,'required_input':'A validated topology and coordinate set; production dynamics normally requires a prepared TPR file.','next_step':'Use gmx check on an existing TPR/trajectory before running dynamics.','status':'ready_for_input_check' if exe else 'not_installed'}
    if e=='openmm':
        ok=bool(importlib.util.find_spec('openmm')); return {'engine':'OpenMM','available':ok,'required_input':'Prepared structure, validated force field, solvent/ions and simulation protocol.','status':'installed' if ok else 'not_installed'}
    raise ValueError('Supported MD readiness checks: gromacs, openmm.')


def run_gromacs_check(tpr:str, timeout:int=60)->dict:
    exe=shutil.which('gmx'); p=Path(tpr)
    if not exe: raise RuntimeError('GROMACS executable gmx was not found.')
    if not p.is_file(): raise FileNotFoundError(tpr)
    proc=subprocess.run([exe,'check','-s',str(p)],capture_output=True,text=True,timeout=timeout)
    return {'command':[exe,'check','-s',str(p)],'returncode':proc.returncode,'stdout':proc.stdout[-12000:],'stderr':proc.stderr[-4000:],'status':'checked' if proc.returncode==0 else 'check_failed','note':'This checks file consistency; it does not run or validate a molecular dynamics simulation.'}


def run_vina_docking(receptor:str, ligand:str, config:str, output:str='vina_out.pdbqt', timeout:int=3600)->dict:
    exe=shutil.which('vina')
    if not exe: raise RuntimeError('AutoDock Vina executable was not found. Install and configure Vina first.')
    for f in [receptor,ligand,config]:
        if not Path(f).is_file(): raise FileNotFoundError(f)
    cmd=[exe,'--receptor',receptor,'--ligand',ligand,'--config',config,'--out',output]
    proc=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout)
    return {'command':cmd,'returncode':proc.returncode,'stdout':proc.stdout[-16000:],'stderr':proc.stderr[-4000:],'output_exists':Path(output).is_file(),'status':'completed' if proc.returncode==0 and Path(output).is_file() else 'failed','interpretation':'Docking pose/score is a computational hypothesis, not measured binding affinity or proof of biological activity.'}


def export_json(data:dict,path:str|Path):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8'); return str(p.resolve())
