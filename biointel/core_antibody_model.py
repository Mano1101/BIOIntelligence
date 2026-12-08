"""Evidence-aware antibody/antigen modelling workflow foundation.
Sequence checks and structure hand-off are not proof of specificity or binding.
"""
from __future__ import annotations
import re, json, hashlib
from pathlib import Path

AA=set('ACDEFGHIKLMNPQRSTVWY')

def validate_protein_sequence(sequence: str, label='sequence') -> dict:
    seq=re.sub(r'\s|[0-9]', '', (sequence or '').upper()).replace('*','')
    invalid=sorted(set(seq)-AA)
    if not seq: raise ValueError(f'{label} is empty')
    if invalid: raise ValueError(f'{label} contains unsupported residues: {", ".join(invalid)}')
    counts={a:seq.count(a) for a in sorted(AA) if a in seq}
    return {'label':label,'sequence':seq,'length':len(seq),'sha256':hashlib.sha256(seq.encode()).hexdigest(),'composition':counts,'status':'sequence_validated','limitations':['This validator does not establish antibody identity, folding, antigen specificity, affinity or biological activity.']}

def analyse_antibody(heavy: str, light: str|None=None, antigen: str|None=None) -> dict:
    h=validate_protein_sequence(heavy,'heavy_chain')
    l=validate_protein_sequence(light,'light_chain') if light else None
    ag=validate_protein_sequence(antigen,'antigen') if antigen else None
    # Approximate sequence windows are explicitly not IMGT/Kabat numbering.
    def window(seq, start, end): return {'start_1based':start+1,'end_1based':min(end,len(seq)),'sequence':seq[start:min(end,len(seq))]}
    out={'workflow':'antibody_antigen_model','heavy_chain':h,'light_chain':l,'antigen':ag,
         'approximate_variable_region_windows':{'heavy':window(h['sequence'],0,min(125,h['length'])),'light':window(l['sequence'],0,min(115,l['length'])) if l else None},
         'structure_workflow':{'status':'ready_for_structure_prediction_or_upload','accepted_structure_formats':['PDB','mmCIF'],'docking_engines':['HADDOCK (if installed/configured)','other compatible antibody-antigen docking tools'],'next_inputs':['validated antibody structure or prediction','antigen structure','chain mapping','docking restraints or epitope evidence']},
         'evidence_status':'sequence_only' if not ag else 'sequences_provided_no_binding_evidence',
         'limitations':['CDR boundaries require a dedicated antibody numbering method such as IMGT; the displayed windows are not CDR calls.','Sequence input alone cannot establish antigen binding.','Docking requires prepared structures and validated chain/epitope context.','Docking scores are predictions, not measured affinity.']}
    return out

def inspect_structure(path: str) -> dict:
    p=Path(path)
    if not p.is_file(): raise FileNotFoundError(path)
    ext=p.suffix.lower()
    if ext not in {'.pdb','.ent','.cif','.mmcif'}: raise ValueError('Structure must be PDB or mmCIF.')
    text=p.read_text(errors='replace')
    atoms=sum(1 for line in text.splitlines() if line.startswith(('ATOM  ','HETATM')))
    chains=sorted({line[21].strip() or '_' for line in text.splitlines() if line.startswith(('ATOM  ','HETATM')) and len(line)>21}) if ext in {'.pdb','.ent'} else []
    return {'path':str(p.resolve()),'format':ext[1:],'atom_records':atoms,'chains_detected':chains,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'status':'structure_inspected','limitations':['Basic file inspection only; no structure validation, relaxation or docking was performed.']}
