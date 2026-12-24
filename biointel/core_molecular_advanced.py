"""Advanced molecular assay analysis: primer thermodynamics, reference specificity,
gel densitometry, Sanger ABI traces, qPCR fluorescence and digital PCR QC.

All results are computational analyses. They require assay-specific validation.
Optional dependencies (Biopython, OpenCV) are imported only by the functions that need them.
"""
from __future__ import annotations
import csv, math, re, shutil, subprocess
from pathlib import Path
from typing import Iterable


DNA=set("ACGT")
_COMP=str.maketrans("ACGT","TGCA")

def _dna(s: str) -> str:
    x=re.sub(r"[\s\d>]","",str(s or "")).upper()
    if not x or set(x)-DNA: raise ValueError("Sequence must contain only A/C/G/T.")
    return x

# SantaLucia unified nearest-neighbour ΔH (kcal/mol), ΔS (cal/mol/K).
_NN={
"AA":(-7.9,-22.2),"TT":(-7.9,-22.2),"AT":(-7.2,-20.4),"TA":(-7.2,-21.3),
"CA":(-8.5,-22.7),"TG":(-8.5,-22.7),"GT":(-8.4,-22.4),"AC":(-8.4,-22.4),
"CT":(-7.8,-21.0),"AG":(-7.8,-21.0),"GA":(-8.2,-22.2),"TC":(-8.2,-22.2),
"CG":(-10.6,-27.2),"GC":(-9.8,-24.4),"GG":(-8.0,-19.9),"CC":(-8.0,-19.9)}

def nearest_neighbor_tm(sequence: str, sodium_mM: float=50.0, primer_nM: float=250.0) -> dict:
    s=_dna(sequence)
    if sodium_mM<=0 or primer_nM<=0: raise ValueError("Salt and primer concentrations must be positive.")
    dh=0.2; ds=-5.7 # initiation terms
    for i in range(len(s)-1):
        h,e=_NN[s[i:i+2]]; dh+=h; ds+=e
    # terminal AT penalties
    if s[0] in "AT": dh+=2.2; ds+=6.9
    if s[-1] in "AT": dh+=2.2; ds+=6.9
    # Monovalent salt entropy correction; approximate formula.
    ds += 0.368*(len(s)-1)*math.log(sodium_mM/1000.0)
    r=1.987
    ct=primer_nM*1e-9
    tm=1000*dh/(ds+r*math.log(ct/4))-273.15
    return {"sequence_5to3":s,"length_nt":len(s),"tm_nearest_neighbor_c":round(tm,2),
            "delta_h_kcal_mol":round(dh,2),"delta_s_cal_mol_k":round(ds,2),
            "sodium_mM":sodium_mM,"primer_nM":primer_nM,
            "note":"SantaLucia nearest-neighbour estimate with monovalent salt correction. Mg2+, dNTP, additives and mismatch effects are not included."}

def _longest_complementary_alignment(a: str,b: str) -> dict:
    rb=b.translate(_COMP)[::-1]
    best=(0,None,None)
    for off in range(-len(rb)+1,len(a)):
        run=0; start=0
        for i in range(max(0,off),min(len(a),off+len(rb))):
            j=i-off
            if a[i]==rb[j]:
                if run==0: start=i
                run+=1
                if run>best[0]: best=(run,start,j-run+1)
            else: run=0
    return {"longest_contiguous_bp":best[0],
            "a_start_1based":best[1]+1 if best[1] is not None else None,
            "b_start_1based":len(b)-best[2]-best[0]+1 if best[2] is not None else None}

def primer_thermodynamic_interactions(forward: str, reverse: str) -> dict:
    f,r=_dna(forward),_dna(reverse)
    # Evaluate all end-anchored and internal complementarity; ΔG is a rough
    # stacking estimate over the paired segment, not a full partition function.
    def screen(a,b):
        m=_longest_complementary_alignment(a,b); n=m["longest_contiguous_bp"]
        return {**m,"approx_delta_g_kcal_mol":round(-0.8*n,2) if n else 0.0,
                "risk_flag":n>=4,
                "warning":"Approximate contiguous-run proxy, not a validated ΔG folding calculation."}
    return {"forward_self_dimer":screen(f,f),"reverse_self_dimer":screen(r,r),
            "forward_reverse_heterodimer":screen(f,r),
            "forward_tm":nearest_neighbor_tm(f),"reverse_tm":nearest_neighbor_tm(r),
            "tm_difference_c":round(abs(nearest_neighbor_tm(f)["tm_nearest_neighbor_c"]-
                                         nearest_neighbor_tm(r)["tm_nearest_neighbor_c"]),2)}

def read_fasta(path: str|Path) -> list[tuple[str,str]]:
    records=[]; name=None; chunks=[]
    for line in Path(path).read_text(encoding="utf-8",errors="replace").splitlines():
        line=line.strip()
        if not line: continue
        if line.startswith(">"):
            if name is not None: records.append((name,_dna("".join(chunks))))
            name=line[1:].strip() or f"record_{len(records)+1}"; chunks=[]
        else:
            if name is None: name="reference"; chunks=[]
            chunks.append(line)
    if name is not None: records.append((name,_dna("".join(chunks))))
    if not records: raise ValueError("No FASTA records found.")
    return records

def local_primer_specificity(forward: str, reverse: str, fasta_path: str|Path,
                             max_mismatches: int=0) -> dict:
    """Scan supplied local FASTA references for correctly oriented primer sites."""
    f,r=_dna(forward),_dna(reverse)
    if max_mismatches not in (0,1,2): raise ValueError("Mismatch allowance must be 0, 1 or 2.")
    rc=r.translate(_COMP)[::-1]
    refs=read_fasta(fasta_path); hits=[]
    def matches(seq,primer):
        for i in range(len(seq)-len(primer)+1):
            mm=sum(a!=b for a,b in zip(seq[i:i+len(primer)],primer))
            if mm<=max_mismatches: yield i,mm
    for name,seq in refs:
        fs=list(matches(seq,f)); rs=list(matches(seq,rc))
        for a,ma in fs:
            for b,mb in rs:
                if b>=a+len(f):
                    hits.append({"reference":name,"start_1based":a+1,
                        "end_1based":b+len(r),"amplicon_bp":b+len(r)-a,
                        "forward_mismatches":ma,"reverse_mismatches":mb})
    return {"reference_records":len(refs),"amplicon_hits":hits,"hit_count":len(hits),
            "specificity":"single_hit_in_supplied_reference" if len(hits)==1 else
                          "multiple_hits_in_supplied_reference" if hits else "no_exact_orientation_hits",
            "warning":"Only scans supplied FASTA files and allowed mismatches. This is not whole-genome NCBI BLAST/Primer-BLAST; repeat masking, bulges, thermodynamics and alternate isoforms are not modelled."}

def run_blastn_primer_check(forward: str, reverse: str, fasta_path: str|Path,
                            output_path: str|Path, word_size: int=7) -> dict:
    """Run local BLAST+ blastn-short if installed, against a user-provided database."""
    exe=shutil.which("blastn")
    if not exe: return {"available":False,"message":"NCBI BLAST+ blastn executable is not installed."}
    query=Path(output_path).with_suffix(".primers.fa")
    query.write_text(f">forward\n{_dna(forward)}\n>reverse\n{_dna(reverse)}\n",encoding="utf-8")
    cmd=[exe,"-task","blastn-short","-query",str(query),"-subject",str(fasta_path),
         "-word_size",str(word_size),"-dust","no","-outfmt","6 qseqid sseqid pident length mismatch gapopen sstart send evalue bitscore",
         "-out",str(output_path)]
    proc=subprocess.run(cmd,capture_output=True,text=True,timeout=180)
    return {"available":True,"returncode":proc.returncode,"command":cmd,
            "output_path":str(output_path),"stderr":proc.stderr,
            "note":"BLAST short-query alignments are candidate binding sites, not a complete in-silico PCR specificity simulation."}

def calibrate_gel_ladder(ladder_distance_mm: Iterable[float], ladder_size_bp: Iterable[float]) -> dict:
    x=list(map(float,ladder_distance_mm)); y=list(map(float,ladder_size_bp))
    if len(x)<3 or len(x)!=len(y) or any(v<=0 for v in x+y):
        raise ValueError("Provide at least three paired positive ladder distances and sizes.")
    lx=[math.log10(v) for v in y]; mx=sum(x)/len(x); my=sum(lx)/len(lx)
    slope=sum((a-mx)*(b-my) for a,b in zip(x,lx))/sum((a-mx)**2 for a in x)
    intercept=my-slope*mx
    pred=[intercept+slope*a for a in x]
    ssr=sum((a-b)**2 for a,b in zip(lx,pred)); sst=sum((a-my)**2 for a in lx)
    return {"slope":slope,"intercept":intercept,"r_squared":1-ssr/sst if sst else None,
            "model":"log10(bp) = intercept + slope * migration_distance_mm",
            "calibration_points":len(x),"warning":"Use ladder bands spanning the sample size range and same gel/run conditions."}

def estimate_gel_band_sizes(sample_distances_mm: Iterable[float], calibration: dict) -> list[dict]:
    out=[]
    for d in sample_distances_mm:
        bp=10**(calibration["intercept"]+calibration["slope"]*float(d))
        out.append({"distance_mm":float(d),"estimated_size_bp":round(bp,1)})
    return out

def gel_image_lane_profile(image_path: str|Path, lane_x_ranges: list[tuple[int,int]],
                           y_range: tuple[int,int]|None=None) -> dict:
    try: import cv2
    except ImportError as e: raise RuntimeError("Install opencv-python to analyse gel images.") from e
    import numpy as np
    img=cv2.imread(str(image_path),cv2.IMREAD_GRAYSCALE)
    if img is None: raise ValueError("Could not read gel image.")
    h,w=img.shape; y0,y1=y_range or (0,h); y0=max(0,y0); y1=min(h,y1)
    lanes=[]
    for idx,(x0,x1) in enumerate(lane_x_ranges,1):
        x0=max(0,int(x0)); x1=min(w,int(x1))
        if x1<=x0: raise ValueError("Invalid lane x-range.")
        roi=img[y0:y1,x0:x1]
        # Dark background/bright bands or bright background/dark bands: use deviation from median.
        prof=roi.astype(float).mean(axis=1); signal=abs(prof-float(np.median(prof)))
        threshold=float(signal.mean()+2*signal.std())
        peaks=np.where((signal[1:-1]>signal[:-2])&(signal[1:-1]>=signal[2:])&(signal[1:-1]>threshold))[0]+1
        lanes.append({"lane":idx,"x_range":[x0,x1],"band_centres_y_px":[int(y0+p) for p in peaks],
                      "band_signal":[round(float(signal[p]),3) for p in peaks]})
    return {"image_shape_px":[h,w],"lanes":lanes,
            "warning":"Semi-automated lane profiles only. Review ROI and peaks manually; convert to bp using same-gel ladder calibration."}

def analyse_sanger_ab1(path: str|Path, min_phred: int=20) -> dict:
    try:
        from Bio import SeqIO
    except ImportError as e: raise RuntimeError("Install biopython to read ABI chromatograms.") from e
    rec=SeqIO.read(str(path),"abi")
    seq=str(rec.seq).upper(); quals=list(rec.letter_annotations.get("phred_quality",[]))
    good=[q for q in quals if q>=min_phred]
    trim_start=next((i for i,q in enumerate(quals) if q>=min_phred),len(quals))
    trim_end=next((i for i in range(len(quals)-1,-1,-1) if quals[i]>=min_phred),-1)+1
    trimmed=seq[trim_start:trim_end] if trim_end>trim_start else ""
    return {"record_id":rec.id,"read_length":len(seq),"mean_phred":round(sum(quals)/len(quals),2) if quals else None,
            "bases_q20":len(good),"q20_fraction":len(good)/len(quals) if quals else None,
            "trim_start_0based":trim_start,"trim_end_exclusive":trim_end,
            "trimmed_sequence":trimmed,"trimmed_length":len(trimmed),
            "warning":"Basic quality trimming only. Inspect chromatogram peak shape, mixed peaks, primer sequence and alignment before variant calling."}

def qpcr_fluorescence_analysis(cycles: Iterable[float], fluorescence: Iterable[float],
                               baseline_cycles: int=10, threshold: float|None=None) -> dict:
    x=list(map(float,cycles)); y=list(map(float,fluorescence))
    if len(x)!=len(y) or len(x)<8: raise ValueError("Provide at least eight paired cycle/fluorescence values.")
    if baseline_cycles<3 or baseline_cycles>=len(y)-3: raise ValueError("Baseline cycles must leave at least four amplification cycles.")
    if any(not math.isfinite(v) for v in x+y): raise ValueError("Values must be finite.")
    baseline=sum(y[:baseline_cycles])/baseline_cycles
    corrected=[v-baseline for v in y]
    # If no threshold supplied, use baseline mean + 10 SD from baseline observations.
    if threshold is None:
        sd=(sum((v-baseline)**2 for v in y[:baseline_cycles])/(baseline_cycles-1))**0.5
        thr=10*sd
    else: thr=float(threshold)
    ct=None
    for i in range(1,len(x)):
        if corrected[i-1]<thr<=corrected[i]:
            frac=(thr-corrected[i-1])/(corrected[i]-corrected[i-1]) if corrected[i]!=corrected[i-1] else 0
            ct=x[i-1]+frac*(x[i]-x[i-1]); break
    return {"baseline_mean":baseline,"baseline_corrected_fluorescence":corrected,
            "threshold_above_baseline":thr,"estimated_ct":round(ct,3) if ct is not None else None,
            "method":"Initial-cycle mean subtraction; supplied threshold or 10× baseline SD; linear interpolation.",
            "warning":"Exploratory only. Clinical/validated qPCR requires instrument-compatible baseline correction, threshold review, amplification-curve shape QC and assay validation."}


def qpcr_fluorescence_from_csv(path: str|Path, cycle_column: str="cycle",
                              fluorescence_column: str="fluorescence",
                              baseline_cycles: int=10, threshold: float|None=None) -> dict:
    """Read a simple two-column qPCR fluorescence CSV and analyse its amplification curve."""
    with Path(path).open("r",encoding="utf-8-sig",newline="") as handle:
        reader=csv.DictReader(handle)
        if not reader.fieldnames or cycle_column not in reader.fieldnames or fluorescence_column not in reader.fieldnames:
            raise ValueError(f"CSV must contain columns '{cycle_column}' and '{fluorescence_column}'.")
        rows=list(reader)
    if not rows: raise ValueError("CSV contains no qPCR data rows.")
    cycles=[float(row[cycle_column]) for row in rows]
    fluorescence=[float(row[fluorescence_column]) for row in rows]
    result=qpcr_fluorescence_analysis(cycles,fluorescence,baseline_cycles,threshold)
    result["source_file"]=str(path)
    return result

def fit_qpcr_standard_curve(quantities: Iterable[float], cts: Iterable[float]) -> dict:
    q=list(map(float,quantities)); c=list(map(float,cts))
    if len(q)<3 or len(q)!=len(c) or any(v<=0 for v in q):
        raise ValueError("Provide at least three paired positive quantities and Ct values.")
    x=[math.log10(v) for v in q]; mx=sum(x)/len(x); my=sum(c)/len(c)
    slope=sum((a-mx)*(b-my) for a,b in zip(x,c))/sum((a-mx)**2 for a in x)
    intercept=my-slope*mx
    pred=[intercept+slope*a for a in x]
    ssr=sum((a-b)**2 for a,b in zip(c,pred)); sst=sum((a-my)**2 for a in c)
    efficiency=(10**(-1/slope)-1)*100 if slope<0 else None
    return {"slope":slope,"intercept":intercept,"r_squared":1-ssr/sst if sst else None,
            "efficiency_percent":efficiency,"points":len(q),
            "warning":"Review replicate dispersion, residuals, linear range and melt curves; R² alone does not validate an assay."}

def rtqpcr_analysis(rows: list[dict], reference_gene: str, control_group: str,
                    efficiency_corrected: bool=False) -> dict:
    """Rows contain sample_id, group, gene, ct, optional efficiency_percent."""
    from .core_molecular_assays import qpcr_delta_delta_ct
    base=qpcr_delta_delta_ct(rows,reference_gene,control_group)
    if not efficiency_corrected:
        return {"results":base,"method":"2^-ΔΔCt","warning":"Assumes stable reference gene and approximately equal target/reference efficiencies."}
    # Efficiency-corrected relative expression per sample against mean control ΔCt.
    by_gene={}
    for row in rows: by_gene.setdefault(row["gene"],[]).append(float(row.get("efficiency_percent",100)))
    if any(v<=0 for vals in by_gene.values() for v in vals): raise ValueError("Efficiencies must be positive.")
    efficiencies={g:sum(v)/len(v)/100+1 for g,v in by_gene.items()}
    means={}
    for row in rows:
        key=(str(row["sample_id"]),str(row["group"]),str(row["gene"]))
        means.setdefault(key,[]).append(float(row["ct"]))
    means={k:sum(v)/len(v) for k,v in means.items()}
    samples=sorted({(k[0],k[1]) for k in means})
    control_ct={}
    for gene in efficiencies:
        vals=[means[(sid,grp,gene)] for sid,grp in samples
              if grp==control_group and (sid,grp,gene) in means]
        if not vals: raise ValueError(f"No control Ct values for {gene}.")
        control_ct[gene]=sum(vals)/len(vals)
    corrected=[]
    for x in base:
        sid,grp,gene=x["sample_id"],x["group"],x["gene"]
        target_ct=means[(sid,grp,gene)]
        ref_ct=means[(sid,grp,reference_gene)]
        ef=efficiencies[gene]; er=efficiencies[reference_gene]
        fold=(ef**(control_ct[gene]-target_ct))/(er**(control_ct[reference_gene]-ref_ct))
        corrected.append({**x,"efficiency_corrected_fold_change":fold})
    return {"results":corrected,"efficiencies":efficiencies,"control_mean_ct":control_ct,
            "method":"Pfaffl-style efficiency-corrected relative expression.",
            "warning":"Validate assay efficiencies and reference-gene stability; use the same validated efficiency model across the comparison."}

def digital_pcr_partition_qc(amplitudes: Iterable[float], threshold: float,
                             partition_volume_nl: float, dilution_factor: float=1.0) -> dict:
    import statistics
    vals=list(map(float,amplitudes)); n=len(vals)
    if n<100: raise ValueError("At least 100 partition amplitudes are required for this QC helper.")
    if partition_volume_nl<=0 or dilution_factor<=0: raise ValueError("Partition volume and dilution must be positive.")
    pos=sum(v>=threshold for v in vals); neg=n-pos; frac=pos/n
    # Wilson 95% interval for positive fraction, then transform via Poisson occupancy.
    z=1.96; den=1+z*z/n
    centre=(frac+z*z/(2*n))/den
    half=z*math.sqrt(frac*(1-frac)/n+z*z/(4*n*n))/den
    lo=max(0,centre-half); hi=min(1,centre+half)
    lam=-math.log1p(-frac) if frac<1 else float("inf")
    lam_lo=-math.log1p(-lo) if lo<1 else float("inf")
    lam_hi=-math.log1p(-hi) if hi<1 else float("inf")
    factor=1000/partition_volume_nl*dilution_factor
    return {"accepted_partitions":n,"positive_partitions":pos,"negative_partitions":neg,
        "positive_fraction":frac,"threshold":threshold,
        "copies_per_ul":lam*factor,"copies_per_ul_95ci":[lam_lo*factor,lam_hi*factor],
        "amplitude_mean":statistics.mean(vals),"amplitude_sd":statistics.stdev(vals),
        "method":"Single-threshold partition classification with Poisson occupancy and Wilson interval.",
        "warning":"Threshold, rain exclusion, accepted-partition rules and confidence intervals must follow the specific dPCR platform and assay SOP."}
