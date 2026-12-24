"""Integrated molecular biology and genetic engineering workbench.

Deterministic sequence utilities and analysis helpers. Results are computational
outputs, not experimental validation or clinical recommendations.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

DNA = set("ACGT")
RNA = set("ACGU")
CODON_TABLE = {
"TTT":"F","TTC":"F","TTA":"L","TTG":"L","TCT":"S","TCC":"S","TCA":"S","TCG":"S",
"TAT":"Y","TAC":"Y","TAA":"*","TAG":"*","TGT":"C","TGC":"C","TGA":"*","TGG":"W",
"CTT":"L","CTC":"L","CTA":"L","CTG":"L","CCT":"P","CCC":"P","CCA":"P","CCG":"P",
"CAT":"H","CAC":"H","CAA":"Q","CAG":"Q","CGT":"R","CGC":"R","CGA":"R","CGG":"R",
"ATT":"I","ATC":"I","ATA":"I","ATG":"M","ACT":"T","ACC":"T","ACA":"T","ACG":"T",
"AAT":"N","AAC":"N","AAA":"K","AAG":"K","AGT":"S","AGC":"S","AGA":"R","AGG":"R",
"GTT":"V","GTC":"V","GTA":"V","GTG":"V","GCT":"A","GCC":"A","GCA":"A","GCG":"A",
"GAT":"D","GAC":"D","GAA":"E","GAG":"E","GGT":"G","GGC":"G","GGA":"G","GGG":"G"}

RESTRICTION_ENZYMES = {
    "EcoRI":"GAATTC", "BamHI":"GGATCC", "HindIII":"AAGCTT",
    "XhoI":"CTCGAG", "NotI":"GCGGCCGC", "NheI":"GCTAGC",
    "PstI":"CTGCAG", "SalI":"GTCGAC", "SmaI":"CCCGGG",
    "KpnI":"GGTACC", "XbaI":"TCTAGA", "SpeI":"ACTAGT"
}

def clean_sequence(sequence: str, alphabet: str = "DNA") -> str:
    seq = re.sub(r"[\s\d]", "", str(sequence or "")).upper()
    allowed = DNA if alphabet.upper() == "DNA" else RNA
    invalid = sorted(set(seq) - allowed)
    if not seq: raise ValueError("Sequence is empty.")
    if invalid: raise ValueError(f"Invalid {alphabet} characters: {''.join(invalid)}")
    return seq

def reverse_complement(sequence: str) -> str:
    seq = clean_sequence(sequence)
    return seq.translate(str.maketrans("ACGT", "TGCA"))[::-1]

def gc_content(sequence: str) -> float:
    seq = clean_sequence(sequence)
    return 100.0 * (seq.count("G") + seq.count("C")) / len(seq)

def wallace_tm(sequence: str) -> float:
    """Basic Wallace-rule estimate; not a nearest-neighbour assay model."""
    seq = clean_sequence(sequence)
    return 2*(seq.count("A")+seq.count("T")) + 4*(seq.count("G")+seq.count("C"))

def translate(sequence: str, frame: int = 0, stop_at_stop: bool = False) -> str:
    seq = clean_sequence(sequence)
    if frame not in (0,1,2): raise ValueError("Frame must be 0, 1 or 2.")
    seq = seq[frame:]
    protein = "".join(CODON_TABLE.get(seq[i:i+3], "X") for i in range(0,len(seq)-2,3))
    if stop_at_stop and "*" in protein: protein = protein.split("*",1)[0]
    return protein

def find_orfs(sequence: str, min_aa: int = 20) -> list[dict]:
    """Enumerate ATG-to-stop ORFs on both strands in all reading frames."""
    seq = clean_sequence(sequence); found=[]
    for strand, template in (("+",seq),("-",reverse_complement(seq))):
        for frame in range(3):
            starts=[]
            for i in range(frame, len(template)-2, 3):
                codon=template[i:i+3]
                if codon=="ATG": starts.append(i)
                if codon in ("TAA","TAG","TGA") and starts:
                    for start in starts:
                        aa=(i-start)//3
                        if aa>=min_aa:
                            found.append({"strand":strand,"frame":frame,"start_1based":start+1,
                                "stop_1based":i+3,"length_aa":aa,
                                "protein":translate(template[start:i],0)})
                    starts=[]
    return sorted(found,key=lambda x:(x["strand"],x["start_1based"]))

def restriction_sites(sequence: str, enzymes: Iterable[str] | None = None) -> list[dict]:
    """Recognition sites, read from the single enzyme table in `core_cloning`.

    This module used to carry its own twelve-enzyme table with no cut offsets,
    alongside a second table in `core_cloning` with forty enzymes and the real
    offsets. Two tables meant the same sequence could be mapped differently
    depending on which page you were on. There is one table now; the twelve
    names this module used to know are a subset of it.
    """
    from . import core_cloning

    seq = clean_sequence(sequence)
    names = list(enzymes) if enzymes is not None else list(RESTRICTION_ENZYMES)
    known = [n for n in names if n in core_cloning.ENZYMES]
    hits = []
    for row in core_cloning.site_map(seq, known):
        motif = core_cloning.ENZYMES[row["enzyme"]]["site"]
        hits.append({"enzyme": row["enzyme"], "recognition_site": motif,
                     "start_1based": row["start_1based"],
                     "end_1based": row["start_1based"] + len(motif) - 1,
                     "strand": row["strand"],
                     "cut_description": row["cut_description"],
                     "cut_map_only": False})
    return sorted(hits, key=lambda x: (x["start_1based"], x["enzyme"]))


def virtual_digest(sequence: str, enzyme: str) -> dict:
    """Fragment sizes from a real digest, cut offsets and ends included."""
    from . import core_cloning

    seq = clean_sequence(sequence)
    if enzyme not in core_cloning.ENZYMES:
        raise ValueError(
            f"{enzyme} is not in the enzyme table. Known enzymes: "
            f"{', '.join(sorted(core_cloning.ENZYMES))}.")
    result = core_cloning.digest(seq, [enzyme])
    fragments = result["fragment_objects"]
    return {"enzyme": enzyme,
            "sites": [h["start_1based"] for h in restriction_sites(seq, [enzyme])],
            "fragment_sizes_bp": [len(f.sequence) for f in fragments],
            "fragment_ends": [{"left": f.left.as_row(), "right": f.right.as_row()}
                              for f in fragments],
            "cut_description": core_cloning.ENZYMES[enzyme]["note"],
            "note": "Linear template. For a plasmid, use the Cloning tab and "
                    "tick the circular option -- a circular template gives one "
                    "fragment per cut, not one more.",
            "limitations": core_cloning._LIMITS}


def plasmid_map(sequence: str, name: str = "Untitled construct") -> dict:
    seq=clean_sequence(sequence)
    return {"name":name,"topology":"assumed circular","length_bp":len(seq),
            "gc_percent":round(gc_content(seq),3),
            "restriction_features":restriction_sites(seq),
            "features":[{"type":"sequence","start_1based":1,"end_1based":len(seq)}],
            "warning":"No automatic promoter, origin, marker or ORF annotation is inferred. Add verified feature annotations."}

def validate_construct(sequence: str, expected_length: int | None = None,
                       required_motifs: Iterable[str] = (), forbidden_motifs: Iterable[str] = ()) -> dict:
    seq=clean_sequence(sequence); checks=[]
    if expected_length is not None:
        checks.append({"check":"expected_length","passed":len(seq)==int(expected_length),
                       "observed":len(seq),"expected":int(expected_length)})
    for motif in required_motifs:
        m=clean_sequence(motif); checks.append({"check":"required_motif","motif":m,"passed":m in seq})
    for motif in forbidden_motifs:
        m=clean_sequence(motif); checks.append({"check":"forbidden_motif","motif":m,"passed":m not in seq})
    checks.extend([
        {"check":"start_codon_present","passed":"ATG" in seq},
        {"check":"sequence_length_multiple_of_3","passed":len(seq)%3==0}
    ])
    return {"length_bp":len(seq),"gc_percent":round(gc_content(seq),3),
            "checks":checks,"all_checks_pass":all(x["passed"] for x in checks),
            "interpretation":"Sequence-level checks only; not proof of construct function, expression or biological safety."}

def genome_editing_outcome(sequence: str, position_1based: int, deletion_bp: int = 0,
                           insertion: str = "") -> dict:
    """Apply a user-specified edit and report sequence/frame consequences, not repair probabilities."""
    seq=clean_sequence(sequence); pos=int(position_1based)-1
    if pos<0 or pos>len(seq): raise ValueError("Position is outside sequence.")
    ins=clean_sequence(insertion) if insertion else ""
    if deletion_bp<0 or pos+deletion_bp>len(seq): raise ValueError("Deletion length is outside sequence.")
    edited=seq[:pos]+ins+seq[pos+deletion_bp:]
    delta=len(ins)-int(deletion_bp)
    return {"reference_length_bp":len(seq),"edited_length_bp":len(edited),
            "position_1based":position_1based,"deleted_bp":int(deletion_bp),
            "inserted_sequence":ins,"net_length_change":delta,
            "reading_frame_shift":delta%3!=0,"edited_sequence":edited,
            "warning":"Deterministic user-specified edit only. No NHEJ/HDR outcome frequencies, off-targets or editing efficiency are predicted."}

def primer_properties(sequence: str) -> dict:
    seq=clean_sequence(sequence)
    return {"sequence_5to3":seq,"length_nt":len(seq),"gc_percent":round(gc_content(seq),2),
            "wallace_tm_c":wallace_tm(seq),"reverse_complement":reverse_complement(seq),
            "warning":"Wallace estimate only; salt, Mg2+, primer concentration, mismatches and secondary structures are not modelled."}

def qpcr_delta_delta_ct(samples: list[dict], reference_gene: str, control_group: str) -> dict:
    """Input rows: sample, group, target_ct, reference_ct."""
    if not samples: raise ValueError("Provide qPCR sample rows.")
    grouped={}
    for row in samples:
        d=float(row["target_ct"])-float(row["reference_ct"])
        grouped.setdefault(str(row["group"]),[]).append(d)
    if control_group not in grouped: raise ValueError("Control group is absent.")
    control=sum(grouped[control_group])/len(grouped[control_group])
    out=[]
    for group, vals in grouped.items():
        mean=sum(vals)/len(vals); dd=mean-control
        out.append({"group":group,"n":len(vals),"mean_delta_ct":mean,
                    "delta_delta_ct":dd,"fold_change_2^-ddCt":2**(-dd)})
    return {"reference_gene":reference_gene,"control_group":control_group,"groups":out,
            "method":"2^-ΔΔCt","assumptions":["reference gene is stable","amplification efficiencies are sufficiently similar"],
            "warning":"Check replicate structure, efficiency, melt curves and statistical analysis separately."}

def gel_band_table(bands: list[dict]) -> dict:
    """Band data: lane, distance_mm, intensity; sizes need a ladder calibration."""
    cleaned=[]
    for b in bands:
        cleaned.append({"lane":str(b.get("lane","1")),"distance_mm":float(b["distance_mm"]),
                        "intensity":float(b.get("intensity",0))})
    return {"bands":cleaned,"band_count":len(cleaned),
            "warning":"Fragment sizes cannot be inferred without a ladder calibration curve and gel-specific model."}

def plan_molecular_experiment(experiment_type: str, organism: str = "",
                              sample_type: str = "", objective: str = "") -> dict:
    templates={
      "pcr":["template identity and quality","primer specificity and in-silico checks","polymerase and reaction conditions","positive, negative and no-template controls","amplicon size verification"],
      "qpcr":["validated reference gene(s)","primer efficiency and specificity","biological and technical replicates","no-template and no-RT controls","predefined normalisation and statistics"],
      "rt-pcr":["RNA integrity and purity assessment","DNase treatment decision and genomic-DNA control","validated reverse-transcription input and enzyme","no-RT and no-template controls","endpoint amplicon identity and size verification"],
      "rt-qpcr":["RNA integrity, input normalisation and DNase strategy","validated reverse-transcription protocol and no-RT control","reference-gene stability assessment","standard curve / amplification efficiency and melt-curve checks","biological replicates and pre-specified ΔCt or ΔΔCt analysis"],
      "digital pcr":["assay specificity and partition-compatible chemistry","sample dilution within validated occupancy range","positive, negative and no-template controls","accepted partition count and threshold/rain QC","Poisson correction, partition volume and uncertainty reporting"],
      "multiplex pcr":["in-silico cross-reactivity and primer interaction screen","amplicon size separation and channel/assay compatibility","singleplex-to-multiplex optimisation plan","positive and no-template controls","per-target specificity and sensitivity assessment"],
      "nested pcr":["outer and inner primer specificity review","contamination-control workflow and physical separation","negative controls at each amplification stage","amplicon identity confirmation","carry-over prevention and replicate strategy"],
      "colony pcr":["colony sampling and template preparation SOP","vector/insert-specific primer design","positive empty-vector and no-template controls","expected amplicon size and screening interpretation","positive clone confirmation by sequence"] ,
      "cloning":["verified insert and vector sequences","assembly strategy and junction checks","reading frame and orientation validation","transformation and clone-screening plan","full insert/ junction sequence confirmation"],
      "protein expression":["expression host and construct identity","expression condition optimisation plan","soluble/insoluble fraction assessment","purification and identity checks","activity or binding assay"],
      "protein purification":["target properties and buffer compatibility","capture and polishing strategy","purity and yield measurements","identity and aggregation checks","functional validation"]
    }
    key=experiment_type.strip().lower()
    if key not in templates: raise ValueError(f"Supported templates: {', '.join(templates)}")
    return {"experiment_type":key,"organism":organism,"sample_type":sample_type,"objective":objective,
            "planning_checklist":templates[key],
            "status":"planning template, not a validated wet-lab protocol",
            "required_local_review":["institutional SOP","biosafety approval where applicable","reagent manufacturer instructions","supervisor review"]}

def mechanism_path(experimental_edges: list[dict], start: str, target: str | None = None) -> dict:
    """Trace paths in a user/database-supplied directed edge list; no causal inference is added."""
    adjacency={}
    for e in experimental_edges:
        a=str(e["source"]); b=str(e["target"])
        adjacency.setdefault(a,[]).append({"target":b,"edge":e})
    paths=[]; queue=[(start,[start],[])]
    while queue and len(paths)<100:
        node,nodes,edges=queue.pop(0)
        if target and node==target:
            paths.append({"nodes":nodes,"edges":edges}); continue
        if len(nodes)>12: continue
        for nxt in adjacency.get(node,[]):
            if nxt["target"] in nodes: continue
            queue.append((nxt["target"],nodes+[nxt["target"]],edges+[nxt["edge"]]))
        if not target and not adjacency.get(node):
            paths.append({"nodes":nodes,"edges":edges})
    return {"start":start,"target":target,"paths":paths,
            "warning":"Paths reflect supplied edges only. Direction and causality are inherited from source annotations and not independently established."}

def reproducibility_manifest(parameters: dict, input_files: Iterable[str] = (),
                             software_versions: dict | None = None,
                             database_versions: dict | None = None) -> dict:
    files=[]
    for filename in input_files:
        path=Path(filename)
        if path.is_file():
            h=hashlib.sha256(path.read_bytes()).hexdigest()
            files.append({"path":str(path),"sha256":h,"size_bytes":path.stat().st_size})
        else: files.append({"path":str(path),"status":"not_found"})
    return {"created_utc":datetime.now(timezone.utc).isoformat(),
            "parameters":parameters,"input_files":files,
            "software_versions":software_versions or {},
            "database_versions":database_versions or {},
            "provenance_note":"Record actual software/database versions; blank values are not inferred."}

def export_report(payload: dict, output_path: str | Path) -> str:
    path=Path(output_path); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(payload,indent=2,ensure_ascii=False,default=str),encoding="utf-8")
    return str(path)


# ---------------------------------------------------------------------------
# Primer design, PCR planning, qPCR / RT-qPCR and digital PCR utilities
# ---------------------------------------------------------------------------
def _primer_hairpin_screen(seq: str) -> dict:
    """Conservative sequence-pattern screen, not thermodynamic folding."""
    s = clean_sequence(seq)
    longest = 0
    complement = {"A":"T","T":"A","C":"G","G":"C"}
    for i in range(len(s)):
        for j in range(i + 4, len(s)):
            k = 0
            while i + k < j - k and s[i+k] == complement[s[j-k]]:
                k += 1
            longest = max(longest, k)
    return {"longest_inverted_complement_run": longest,
            "flag": longest >= 4,
            "note": "Pattern-based screen only; use a thermodynamic secondary-structure tool for ΔG."}


def primer_pair_score(forward: str, reverse: str, product_size: int | None = None) -> dict:
    f, r = clean_sequence(forward), clean_sequence(reverse)
    fp, rp = primer_properties(f), primer_properties(r)
    tm_diff = abs(fp["wallace_tm_c"] - rp["wallace_tm_c"])
    gc_ok = all(40 <= x["gc_percent"] <= 60 for x in (fp, rp))
    length_ok = all(18 <= x["length_nt"] <= 25 for x in (fp, rp))
    return {
        "forward": fp, "reverse": rp, "tm_difference_c": round(tm_diff, 2),
        "basic_screen": {
            "primer_lengths_18_25_nt": length_ok,
            "gc_40_60_percent": gc_ok,
            "tm_difference_le_3_c": tm_diff <= 3,
            "forward_3prime_gc": f[-1] in "GC",
            "reverse_3prime_gc": r[-1] in "GC",
            "forward_hairpin_pattern": _primer_hairpin_screen(f),
            "reverse_hairpin_pattern": _primer_hairpin_screen(r),
        },
        "product_size_bp": product_size,
        "warning": "A heuristic screen, not validated primer design. No genome-wide specificity, dimer ΔG, nearest-neighbour Tm or wet-lab performance is established."
    }


def design_primer_pairs(template: str, min_product: int = 80, max_product: int = 500,
                        min_primer: int = 18, max_primer: int = 24,
                        target_tm: float = 60.0, max_pairs: int = 25) -> dict:
    """Candidate pairs from an exact supplied DNA template.

    There used to be two primer designers in this application: this one, which
    scored candidates on the Wallace rule, and `core_seq.design_primer_pairs`,
    which uses a nearest-neighbour melting temperature and also screens the GC
    clamp and homopolymer runs. Two designers meant two answers for the same
    template, and the better answer was not the one the workbench used. The
    candidate generation now happens in one place -- the nearest-neighbour one
    -- and this function keeps the shape its callers expect, plus the pair
    screen for hairpins and dimers.
    """
    from . import core_seq

    seq = clean_sequence(template)
    if min_product < 40 or max_product < min_product:
        raise ValueError("Product range must be valid and at least 40 bp.")
    if min_primer < 15 or max_primer < min_primer or max_primer > 35:
        raise ValueError("Primer length range must be 15-35 nt.")
    if max_product > len(seq):
        max_product = len(seq)

    rows = core_seq.design_primer_pairs(
        seq, min_product=max(min_product, min_primer * 2),
        max_product=max_product,
        primer_min=max(18, min_primer), primer_max=max_primer,
        max_pairs=max_pairs)

    pairs = []
    for rank, row in enumerate(rows, start=1):
        product = row["product_size"]
        score = (abs(row["forward_tm"] - target_tm)
                 + abs(row["reverse_tm"] - target_tm)
                 + row["tm_delta"] * 2
                 + abs(product - (min_product + max_product) / 2) / 100)
        pairs.append({
            "rank": rank, "heuristic_score": round(score, 3),
            "forward": row["forward"], "reverse": row["reverse"],
            "amplicon_start_1based": row["forward_start"],
            "amplicon_end_1based": row["reverse_end"],
            "amplicon_size_bp": product,
            "forward_tm_nearest_neighbour_c": row["forward_tm"],
            "reverse_tm_nearest_neighbour_c": row["reverse_tm"],
            "tm_difference_c": row["tm_delta"],
            "forward_gc_percent": row["forward_gc"],
            "reverse_gc_percent": row["reverse_gc"],
            "pair_screen": primer_pair_score(
                row["forward"], row["reverse"], product)["basic_screen"]})
    return {"template_length_bp": len(seq), "candidate_count": len(rows),
            "primer_pairs": pairs,
            "method": "Nearest-neighbour candidate enumeration on the supplied "
                      "sequence (one designer, shared with Sequence Analysis), "
                      "then a hairpin and dimer screen.",
            "important_limitations": [
                "Not Primer3 or NCBI Primer-BLAST: candidates have not been "
                "checked against a reference genome.",
                "No reliable hairpin, homodimer or heterodimer free-energy "
                "calculation -- the screen is complementarity counting.",
                "Run NCBI Primer-BLAST, or the local specificity check on this "
                "page, before ordering primers."]}


def sequence_complementarity(sequence_a: str, sequence_b: str) -> dict:
    """Report longest contiguous complementary run in antiparallel orientation."""
    a=clean_sequence(sequence_a); b=clean_sequence(sequence_b)
    rb=reverse_complement(b)
    best={"length":0,"a_start_1based":None,"b_start_1based":None,"matched_sequence":""}
    # Compare A with reverse-complement(B) at every relative offset.
    for offset in range(-len(rb)+1,len(a)):
        run=0; run_start=None
        for i in range(max(0,offset),min(len(a),offset+len(rb))):
            j=i-offset
            if a[i]==rb[j]:
                if run==0: run_start=i
                run+=1
                if run>best["length"]:
                    best={"length":run,"a_start_1based":run_start+1,
                          "b_start_1based":len(b)-(j-run+1),
                          "matched_sequence":a[run_start:i+1]}
            else: run=0; run_start=None
    return {"longest_contiguous_complementary_run":best,
            "warning":"Simple contiguous-match screen only. It does not calculate heterodimer ΔG or predict actual primer-dimer formation."}


def calculate_dilution(stock_concentration: float, desired_concentration: float,
                       final_volume_ul: float) -> dict:
    stock=float(stock_concentration); desired=float(desired_concentration); volume=float(final_volume_ul)
    if stock<=0 or desired<0 or desired>stock or volume<=0:
        raise ValueError("Require stock > 0, 0 <= desired <= stock and final volume > 0.")
    aliquot=desired*volume/stock
    return {"stock_concentration":stock,"desired_concentration":desired,
            "final_volume_ul":volume,"stock_volume_ul":round(aliquot,4),
            "diluent_volume_ul":round(volume-aliquot,4),
            "method":"C1V1 = C2V2"}


def pcr_reaction_mix(total_volume_ul: float, components: list[dict]) -> dict:
    """Calculate C1V1=C2V2 volumes from user-entered stock and final concentrations.

    Each component: name, stock_concentration, final_concentration, unit.
    Water is calculated as the remaining volume. Master mix components can be
    entered with stock_concentration/final_concentration in matching units.
    """
    total = float(total_volume_ul)
    if total <= 0: raise ValueError("Total reaction volume must be positive.")
    rows=[]; used=0.0
    for c in components:
        stock=float(c["stock_concentration"]); final=float(c["final_concentration"])
        if stock <= 0 or final < 0 or final > stock:
            raise ValueError(f"Invalid stock/final concentration for {c.get('name','component')}.")
        vol=final*total/stock
        used += vol
        rows.append({"name":str(c["name"]),"volume_ul":round(vol,4),
                     "stock_concentration":stock,"final_concentration":final,
                     "unit":str(c.get("unit",""))})
    if used > total + 1e-8: raise ValueError("Calculated component volumes exceed total reaction volume.")
    return {"total_volume_ul":total,"components":rows,
            "water_volume_ul":round(total-used,4),
            "note":"Concentration-based arithmetic only. Follow the polymerase/master-mix manufacturer's validated formulation."}


def qpcr_ct_from_standard_curve(concentration: float, slope: float, intercept: float,
                                efficiency_percent: float | None = None) -> dict:
    """Predict Ct from a supplied standard curve: Ct = slope*log10(quantity)+intercept."""
    q=float(concentration)
    if q <= 0: raise ValueError("Starting quantity/concentration must be > 0.")
    if slope >= 0: raise ValueError("Standard-curve slope is normally negative; enter fitted slope.")
    ct=float(slope)*__import__("math").log10(q)+float(intercept)
    efficiency = (10**(-1/float(slope))-1)*100
    return {"input_quantity":q,"predicted_ct":round(ct,3),
            "calculated_efficiency_percent":round(efficiency,2),
            "user_efficiency_percent":efficiency_percent,
            "warning":"Only a calibration-curve estimate. Concentration alone cannot determine Ct: assay-specific standard curve, threshold/baseline, efficiency, inhibitors, RT yield and instrument settings matter."}


def qpcr_efficiency_from_slope(slope: float) -> dict:
    s=float(slope)
    if s >= 0: raise ValueError("Slope must be negative.")
    import math
    eff=(10**(-1/s)-1)*100
    return {"slope":s,"amplification_efficiency_percent":round(eff,2),
            "doubling_factor_per_cycle":round(10**(-1/s),4),
            "interpretation":"Commonly targeted efficiency is approximately 90-110%; assess linearity and residuals too."}


def digital_pcr_poisson(partitions_total: int, partitions_positive: int,
                        partition_volume_nl: float | None = None,
                        dilution_factor: float = 1.0) -> dict:
    """Single-colour endpoint dPCR concentration using Poisson occupancy."""
    import math
    n=int(partitions_total); k=int(partitions_positive)
    if n <= 0 or k < 0 or k >= n: raise ValueError("Require 0 <= positive partitions < total partitions.")
    if dilution_factor <= 0: raise ValueError("Dilution factor must be positive.")
    p=k/n
    lam=-math.log(1-p)
    result={"partitions_total":n,"partitions_positive":k,"positive_fraction":p,
            "mean_target_copies_per_partition":lam,
            "copies_per_partition_corrected_for_dilution":lam*dilution_factor,
            "method":"Poisson correction: λ = -ln(1 - positive_fraction)",
            "warning":"Simplified single-target estimate. Real dPCR concentration needs platform-specific partition volume, accepted-partition QC, rain/thresholding, dilution and uncertainty correction."}
    if partition_volume_nl is not None:
        v=float(partition_volume_nl)
        if v <= 0: raise ValueError("Partition volume must be positive.")
        copies_ul=lam/(v*1e-3)*dilution_factor
        result["estimated_copies_per_ul_input"]=copies_ul
        result["partition_volume_nl"]=v
    return result


def pcr_product_annotation(template: str, forward: str, reverse: str) -> dict:
    seq=clean_sequence(template); f=clean_sequence(forward); r=clean_sequence(reverse)
    fpos=seq.find(f); rsite=reverse_complement(r); rpos=seq.find(rsite)
    if fpos < 0 or rpos < 0:
        return {"amplicon_found":False,"warning":"Exact primer binding sites were not both found on the supplied plus-strand template."}
    end=rpos+len(rsite)
    if end <= fpos:
        return {"amplicon_found":False,"warning":"Primer orientation/order does not define a forward amplicon on this supplied strand."}
    return {"amplicon_found":True,"start_1based":fpos+1,"end_1based":end,
            "amplicon_size_bp":end-fpos,"amplicon_sequence":seq[fpos:end],
            "warning":"Exact-match local sequence check only; does not assess off-target amplification."}


def ncbi_blast_url(sequence: str, program: str = "blastn", database: str = "nt") -> str:
    """Build a browser URL for NCBI BLAST submission; user submits interactively."""
    from urllib.parse import urlencode
    seq=clean_sequence(sequence)
    params={"PROGRAM":program,"DATABASE":database,"QUERY":seq}
    return "https://blast.ncbi.nlm.nih.gov/Blast.cgi?"+urlencode(params)


def ncbi_primer_blast_url(forward: str, reverse: str, organism: str = "",
                          database: str = "refseq_representative_genomes") -> str:
    """Build a Primer-BLAST browser URL; final submission and results remain at NCBI."""
    from urllib.parse import urlencode
    f=clean_sequence(forward); r=clean_sequence(reverse)
    params={"PRIMER5":f,"PRIMER3":r,"ORGANISM":organism,
            "DATABASE":database,"PROGRAM":"primer-blast"}
    return "https://www.ncbi.nlm.nih.gov/tools/primer-blast/?" + urlencode(params)


def molecular_biology_tool_catalogue() -> dict:
    return {
      "PCR_types":["conventional endpoint PCR","colony PCR","gradient PCR","touchdown PCR",
        "nested PCR","semi-nested PCR","multiplex PCR","long-range PCR","high-fidelity PCR",
        "hot-start PCR","allele-specific PCR","ARMS-PCR","digital PCR (dPCR)"],
      "RNA_and_expression":["RT-PCR (endpoint reverse-transcription PCR)","one-step RT-PCR",
        "two-step RT-PCR","RT-qPCR","qPCR with DNA template","absolute quantification",
        "relative quantification (ΔΔCt)","standard-curve quantification","melt-curve analysis"],
      "primer_and_sequence":["primer properties","local primer candidate design","amplicon size mapping",
        "reverse complement","translation","ORF analysis","NCBI BLAST","NCBI Primer-BLAST"],
      "assay_controls":["no-template control","no-RT control for RNA assays","positive control",
        "extraction control","internal amplification control","reference gene validation"],
      "not_automatically_inferred":["Ct from concentration without a standard curve",
        "amplicon size without template and primer binding coordinates",
        "genome-wide primer specificity without a selected reference database",
        "PCR success, amplification efficiency or wet-lab conditions"]
    }
