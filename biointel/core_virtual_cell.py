"""Transparent, uncalibrated virtual-cell scenario simulator."""
from __future__ import annotations
import csv, json, math
from pathlib import Path

DEFAULT_MODEL={'name':'generic_NFkB_illustrative','variables':['stimulus','NFkB_cytoplasm','NFkB_nucleus','cytokine_mRNA'],
 'parameters':{'stimulus_input':1.0,'k_activate':0.8,'k_translocate':0.35,'k_export':0.12,'k_transcribe':0.45,'k_decay':0.18},
 'equations':{'NFkB_cytoplasm':'k_activate*stimulus - k_translocate*NFkB_cytoplasm + k_export*NFkB_nucleus','NFkB_nucleus':'k_translocate*NFkB_cytoplasm - k_export*NFkB_nucleus','cytokine_mRNA':'k_transcribe*NFkB_nucleus - k_decay*cytokine_mRNA'},
 'calibration_status':'uncalibrated_illustrative_model','biological_scope':'generic teaching scenario; not cell-line-specific'}

def simulate_virtual_cell(duration=240.0, dt=1.0, stimulus=1.0, parameters=None, initial=None):
    duration=float(duration); dt=float(dt); stimulus=float(stimulus)
    if not (0 < duration <= 100000 and 0 < dt <= duration and math.isfinite(stimulus) and stimulus>=0): raise ValueError('Use positive finite duration/dt and non-negative stimulus.')
    p={**DEFAULT_MODEL['parameters'],**(parameters or {})}
    if any(not math.isfinite(float(v)) or float(v)<0 for v in p.values()): raise ValueError('Model parameters must be finite and non-negative.')
    y={'NFkB_cytoplasm':0.0,'NFkB_nucleus':0.0,'cytokine_mRNA':0.0,**(initial or {})}
    rows=[]; steps=math.ceil(duration/dt); h=duration/steps
    for i in range(steps+1):
        t=i*h; rows.append({'time':round(t,6),'stimulus':stimulus,**{k:float(v) for k,v in y.items()}})
        if i==steps: break
        c,n,m=y['NFkB_cytoplasm'],y['NFkB_nucleus'],y['cytokine_mRNA']
        dc=p['k_activate']*stimulus-p['k_translocate']*c+p['k_export']*n
        dn=p['k_translocate']*c-p['k_export']*n
        dm=p['k_transcribe']*n-p['k_decay']*m
        y={'NFkB_cytoplasm':max(0,c+h*dc),'NFkB_nucleus':max(0,n+h*dn),'cytokine_mRNA':max(0,m+h*dm)}
    return {'model':DEFAULT_MODEL['name'],'model_definition':DEFAULT_MODEL,'parameters':p,'initial_conditions':initial or {},'duration':duration,'time_step':h,'stimulus_input':stimulus,'results':rows,'calibration_status':'uncalibrated_illustrative_model','validation_status':'not_validated','warnings':['This generic ODE is a software demonstration, not a validated LPS/cell-line model.','Values are arbitrary model units, not measured concentrations.','Do not interpret output as a biological prediction until fitted and tested against independent cell-specific experiments.']}

def import_timecourse_csv(path: str) -> dict:
    p=Path(path)
    if not p.is_file(): raise FileNotFoundError(path)
    with p.open(newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f); fields=reader.fieldnames or []; rows=list(reader)
    required={'time','readout','value','replicate'}
    missing=required-set(fields)
    if missing: raise ValueError('CSV missing required columns: '+', '.join(sorted(missing)))
    parsed=[]
    for i,row in enumerate(rows,2):
        try: parsed.append({'time':float(row['time']),'readout':row['readout'],'value':float(row['value']),'replicate':row['replicate'],'dose':row.get('dose',''),'unit':row.get('unit',''),'batch':row.get('batch','')})
        except Exception as e: raise ValueError(f'Invalid numeric value at CSV row {i}: {e}')
    return {'source_file':str(p.resolve()),'row_count':len(parsed),'columns':fields,'observations':parsed,'status':'data_imported_not_model_calibrated','required_metadata':['cell_line','stimulus','dose','unit','time','readout','replicate','batch'],'warnings':['Importing data does not automatically calibrate or validate the model. Split biological replicates into training and independent validation sets.']}

def export_simulation(result,path):
    Path(path).write_text(json.dumps(result,indent=2),encoding='utf-8'); return str(Path(path).resolve())

def calibrate_virtual_cell(observations: dict, min_replicates: int = 3) -> dict:
    """Fit the illustrative NF-kB ODE to compatible readouts, with replicate holdout.

    Requires scipy. This is a minimal calibration workflow, not a universal cell model.
    Expected readout names: NFkB_cytoplasm, NFkB_nucleus, cytokine_mRNA.
    """
    try:
        import numpy as np
        from scipy.optimize import least_squares
    except Exception as exc:
        raise RuntimeError('Calibration requires NumPy and SciPy. Install scipy to enable fitting.') from exc
    rows=observations.get('observations',[])
    supported=set(DEFAULT_MODEL['variables'][1:])
    rows=[r for r in rows if r.get('readout') in supported]
    reps=sorted({str(r.get('replicate','')) for r in rows if str(r.get('replicate',''))})
    if len(reps)<min_replicates: raise ValueError(f'At least {min_replicates} distinct biological replicate IDs are required; found {len(reps)}.')
    train_reps=set(reps[:-1]); holdout=reps[-1]
    train=[r for r in rows if str(r.get('replicate')) in train_reps]
    test=[r for r in rows if str(r.get('replicate'))==holdout]
    if not train or not test: raise ValueError('Training/holdout split is empty.')
    keys=['k_activate','k_translocate','k_export','k_transcribe','k_decay']
    x0=np.array([DEFAULT_MODEL['parameters'][k] for k in keys],dtype=float)
    def predict(t,stim,x):
        params=dict(zip(keys,x)); sim=simulate_virtual_cell(max(float(t),1e-9),max(float(t)/max(10,int(t)+1),1e-4),float(stim),params)
        return min(sim['results'],key=lambda z:abs(z['time']-float(t)))
    def residual(x, data):
        vals=[]
        for r in data:
            try: pred=predict(float(r['time']),float(r.get('dose') or 1.0),x)[r['readout']]
            except Exception: continue
            vals.append((pred-float(r['value']))/max(abs(float(r['value'])),0.1))
        return np.asarray(vals if vals else [1e6])
    fit=least_squares(lambda x:residual(x,train),x0,bounds=(np.full(5,1e-6),np.full(5,10.0)),max_nfev=250)
    train_rmse=float(np.sqrt(np.mean(residual(fit.x,train)**2))); test_rmse=float(np.sqrt(np.mean(residual(fit.x,test)**2)))
    return {'model':DEFAULT_MODEL['name'],'fitted_parameters':dict(zip(keys,[float(v) for v in fit.x])),
        'training_replicates':sorted(train_reps),'heldout_validation_replicate':holdout,
        'training_normalized_rmse':train_rmse,'heldout_normalized_rmse':test_rmse,
        'optimizer_success':bool(fit.success),'optimizer_message':str(fit.message),
        'calibration_status':'fitted_with_replicate_holdout' if fit.success else 'fit_not_converged',
        'validation_status':'heldout_replicate_evaluated_not_independent_study_validation',
        'limitations':['This calibrates only the generic illustrative NF-kB model to the supplied compatible readouts.','At least one independent external dataset is still needed for external validation.','Do not compare different cell lines without separate cell-context models and adequate replicates.']}
