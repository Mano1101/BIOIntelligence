"""Keyword-first biological entity router and evidence-aware research workspace."""
from __future__ import annotations
import re
from .core_technique_intelligence import search_techniques
from . import core_cell_lines
from . import core_techniques

# The lists below began as a handful of hardcoded examples. Cell lines and
# techniques now come from their own catalogues, so adding an entry there
# makes it routable here with no change to this file. Genes are different:
# there is no sensible finite list, so a gene query is recognised by shape
# and confirmed against the NCBI gene table when the user has downloaded
# one (see core_gene_ids). The seed list below only covers the case where
# that table is absent.
_GENE_SEEDS = ['tp53','egfr','tlr4','rela','myd88','tnf','il6','il1b','akt1',
               'mapk1','brca1','brca2','kras','pten','myc','bcl2','casp3',
               'gapdh','actb','sod1','app','snca','mapt','htt','apoe','nfkb1',
               'stat3','jak2','vegfa','cdkn2a','rb1','erbb2','alk','pik3ca',
               'smad4','ctnnb1','notch1','sox2','pou5f1','nanog','gfap','iba1',
               'aif1','mbp','plp1','olig2','rbfox1','neun','syn1','dlg4']

ALIASES={
 'gene': _GENE_SEEDS,
 'cell_line': core_cell_lines.CELL_LINE_TERMS,
 'technique': sorted({t.name.lower() for t in core_techniques.TECHNIQUES.values()}
                     | {a.lower() for t in core_techniques.TECHNIQUES.values()
                        for a in t.aliases}),
 'structure':['pdb','mmcif','pdbqt','mol2','sdf','smiles','inchi'],
 'antibody':['antibody','nanobody','scfv','fab','igg','cdr'],
 'pathway':['signalling','signaling','pathway','nf-kb','nfκb','mapk','pi3k','jak-stat','wnt','notch','apoptosis'],
 'chemical':['chemical formula','smiles','inchi','chebi','pubchem','compound'],
 'question':['how does','what happens','mechanism of','effect of','compare','why does']}

_BOUNDARY_CACHE={}


def _mentions(haystack:str, term:str)->bool:
    """Whether `term` appears in `haystack` as a whole term.

    Plain substring matching was finding the alias 'ST' (spatial
    transcriptomics) inside 'luxol fast blue', and 'IF' inside 'different'.
    Short aliases are common and that failure is silent, so matching is on
    word boundaries, with the term's own punctuation treated loosely so
    'RAW 264.7' still matches 'RAW264.7'.
    """
    pattern=_BOUNDARY_CACHE.get(term)
    if pattern is None:
        body=r'[^a-z0-9]*'.join(re.escape(part) for part in re.findall(r'[a-z0-9]+', term))
        if not body:
            return False
        pattern=_BOUNDARY_CACHE[term]=re.compile(r'(?<![a-z0-9])'+body+r'(?![a-z0-9])')
    return bool(pattern.search(haystack))


def _gene_like(token:str)->bool:
    """Whether a token has the shape of a gene symbol.

    Two to nine characters, letters and digits, at least one letter, and not
    a word the catalogues already claim. Shape is weak evidence on its own,
    which is why a shape match is reported as a candidate and confirmed
    against the NCBI table when one is loaded.
    """
    if not 2 <= len(token) <= 9 or not re.fullmatch(r'[A-Za-z][A-Za-z0-9-]*', token):
        return False
    return any(c.isalpha() for c in token)


def _confirm_genes(tokens):
    """Check candidate symbols against the downloaded NCBI gene table.

    Returns the ones it confirms and a flag saying whether a table was
    available, so a caller can tell 'not a gene' from 'no table to ask'.
    """
    try:
        import os
        from . import core_gene_ids, core_pathway_db
        path = os.path.join(
            os.path.dirname(os.path.abspath(core_pathway_db.default_database_path())),
            'gene_identifiers.sqlite')
        if not os.path.exists(path):
            return [], False
        with core_gene_ids.IdentifierIndex(path) as index:
            return [t for t in tokens if index.resolve(t)['official']], True
    except Exception:
        return [], False


def classify_query(query:str)->dict:
    q=(query or '').strip(); low=q.lower(); hits=[]
    for kind,words in ALIASES.items():
        if kind=='gene': continue
        found=[w for w in words if _mentions(low, w)]
        if found:
            # Longest match first: 'HEK293T' should not be reported as 'HEK293'.
            found=sorted(set(found), key=lambda w:(-len(w), w))
            hits.append({'type':kind,'matches':found})
    claimed=' '.join(m for h in hits for m in h['matches'])
    tokens=[t for t in re.findall(r'[A-Za-z][A-Za-z0-9-]*', q)
            if t.lower() not in claimed and _gene_like(t)]
    seeds=[t for t in tokens if t.lower() in _GENE_SEEDS]
    confirmed, had_table = _confirm_genes(tokens)
    # Without a downloaded gene table there is nothing to confirm against,
    # so a token of the right shape is reported as a candidate rather than
    # dropped. The flags say which of the two happened.
    gene_matches=sorted({*seeds, *confirmed} or (set(tokens) if not had_table else set()),
                        key=str.lower)
    if gene_matches:
        hits.append({'type':'gene','matches':gene_matches,
                     'confirmed_against_ncbi':bool(confirmed),
                     'gene_table_available':had_table})
    if re.search(r'\b[A-Z0-9]{4}\b',q) and any(x in low for x in ['pdb','structure','protein']): hits.append({'type':'structure_id','matches':[]})
    # A pasted sequence is a sequence, whatever else its letters spell, so
    # these go to the front rather than behind an incidental alias hit.
    if re.search(r'^[ACGTUN]{20,}$',q.upper()): hits.insert(0,{'type':'nucleic_acid_sequence','matches':[]})
    elif re.search(r'^[ACDEFGHIKLMNPQRSTVWY]{15,}$',q.upper()): hits.insert(0,{'type':'protein_sequence','matches':[]})
    if not hits: hits=[{'type':'general_biology','matches':[]}]
    return {'query':q,'entities':hits,'suggested_workspaces':_workspaces(hits),'requires_disambiguation':len(hits)>1,'scientific_notice':'Entity classification is a routing suggestion, not biological validation.'}

def _workspaces(hits):
    types={h['type'] for h in hits}; out=[]
    mapping={'gene':['Gene and pathway impact','Protein and interaction network'],'cell_line':['Cell model explorer','Cell stimulation workspace'],'technique':['Technique intelligence','Protocol and image-analysis references'],'structure':['3D molecular structure viewer','Docking workspace'],'structure_id':['3D molecular structure viewer'],'antibody':['Antibody sequence and structure workspace'],'pathway':['Pathway and mechanism explorer'],'chemical':['Chemical identity and reaction explorer'],'protein_sequence':['Protein sequence analysis','Structure prediction options'],'nucleic_acid_sequence':['Sequence analysis and annotation'],'question':['Research question orchestrator']}
    for t in types: out.extend(mapping.get(t,[]))
    return list(dict.fromkeys(out)) or ['Biological knowledge search']

def search_workspace(query:str)->dict:
    routed=classify_query(query)
    routed['technique_matches']=search_techniques(query,20) if any(h['type']=='technique' for h in routed['entities']) else []
    routed['cell_line_matches']=[c.as_row() for c in core_cell_lines.find(query)] \
        if any(h['type']=='cell_line' for h in routed['entities']) else []
    routed['catalogue_sizes']={'techniques':len(core_techniques.TECHNIQUES),
                               'cell_lines':len(core_cell_lines.CELL_LINES)}
    return routed
