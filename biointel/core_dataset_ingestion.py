"""Format-aware validation and module routing for imported research datasets.

Validation is deliberately conservative: a recognised extension is not proof
that a file is valid. Parsers are used where available and limitations are
reported instead of silently treating arbitrary files as analysis-ready.
"""
from __future__ import annotations
import csv, gzip, json, os, struct, xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

TABLE_EXT={'.csv','.tsv','.txt','.xlsx','.xls'}
IMAGE_EXT={'.tif','.tiff','.ome.tif','.ome.tiff','.png','.jpg','.jpeg','.bmp'}
FASTQ_EXT={'.fastq','.fq','.gz'}
PROTEOMICS_EXT={'.mzml','.mzxml','.mgf','.ms2','.pep.xml','.pepxml','.tsv','.csv','.txt'}

def detect_format(path: str | Path) -> str:
    p=Path(path); n=p.name.lower(); s=p.suffix.lower()
    if n.endswith(('.fastq.gz','.fq.gz')): return 'fastq'
    if s in {'.fastq','.fq'}: return 'fastq'
    if s=='.h5ad': return 'h5ad'
    if n.endswith(('.ome.tif','.ome.tiff')) or s in {'.tif','.tiff','.png','.jpg','.jpeg','.bmp'}: return 'microscopy_image'
    if s=='.mzml': return 'mzml'
    if s=='.mzxml': return 'mzxml'
    if s in {'.mgf','.ms2'}: return 'mass_spectrometry_spectra'
    if n.endswith(('.pep.xml','.pepxml')): return 'pepxml'
    if s in TABLE_EXT: return 'tabular'
    if s in {'.h5','.hdf5'}: return 'hdf5_unknown'
    return 'unknown'

def _fastq_check(path: Path):
    opener=gzip.open if path.name.lower().endswith('.gz') else open
    with opener(path,'rt',encoding='utf-8',errors='replace') as f:
        lines=[f.readline().rstrip('\r\n') for _ in range(4)]
    if len(lines)!=4 or not lines[0].startswith('@') or not lines[2].startswith('+') or not lines[1]:
        raise ValueError('FASTQ structure check failed: expected @header, sequence, +, quality lines.')
    if len(lines[1])!=len(lines[3]): raise ValueError('FASTQ sequence and quality lengths differ in the first record.')
    return {'first_record_checked':True,'sequence_length':len(lines[1]),'note':'Only the first record was inspected; this is not a complete FASTQ integrity scan.'}

def validate_import(path: str | Path) -> dict[str,Any]:
    p=Path(path).expanduser().resolve()
    if not p.is_file(): raise FileNotFoundError(f'Imported dataset file not found: {p}')
    fmt=detect_format(p); size=p.stat().st_size
    if size<=0: raise ValueError('Imported dataset file is empty.')
    details={}; status='validated'; warnings=[]
    if fmt=='fastq': details=_fastq_check(p); route='Transcriptomics'; target='RNA-seq raw reads'
    elif fmt=='h5ad':
        try:
            import anndata as ad
            adata=ad.read_h5ad(p,backed='r')
            details={'n_obs':int(adata.n_obs),'n_vars':int(adata.n_vars),'obs_columns':list(adata.obs.columns),'var_columns':list(adata.var.columns),'backed_read':True}
            adata.file.close()
        except ImportError:
            try:
                import h5py
                with h5py.File(p,'r') as h:
                    if 'X' not in h or 'obs' not in h or 'var' not in h: raise ValueError('H5AD structure missing one or more of X, obs, var groups.')
                    details={'top_level_groups':list(h.keys()),'structural_check':'passed','note':'Install anndata to inspect matrix dimensions and load into the single-cell workflow.'}
            except ImportError as exc: raise ValueError('H5AD validation requires anndata or h5py. Install one of these optional packages.') from exc
        route='Transcriptomics'; target='Single-cell / spatial data'
        warnings.append('H5AD is routed to single-cell ingestion; no cell annotation or biological interpretation is performed during import.')
    elif fmt=='microscopy_image':
        try:
            import tifffile
            with tifffile.TiffFile(p) as tf:
                if not tf.pages: raise ValueError('TIFF contains no image pages.')
                details={'pages':len(tf.pages),'series':len(tf.series),'shape':list(tf.series[0].shape),'axes':str(tf.series[0].axes),'ome':bool(tf.ome_metadata)}
        except ImportError:
            try:
                from PIL import Image
                with Image.open(p) as im: details={'size':list(im.size),'mode':im.mode,'frames':getattr(im,'n_frames',1)}
            except Exception as exc: raise ValueError('Image validation requires tifffile or Pillow for this file.') from exc
        route='Imaging'; target='Microscopy image analysis'
    elif fmt=='mzml':
        for _,el in ET.iterparse(p,events=('start',)):
            details={'root_element':el.tag.split('}')[-1]}; break
        if details.get('root_element')!='mzML': raise ValueError('XML root element is not mzML.')
        route='Proteomics'; target='mzML acquisition QC'
    elif fmt=='mzxml':
        for _,el in ET.iterparse(p,events=('start',)):
            details={'root_element':el.tag.split('}')[-1]}; break
        if details.get('root_element','').lower()!='mzxml': raise ValueError('XML root element is not mzXML.')
        route='Proteomics'; target='Mass spectrometry spectra'
    elif fmt in {'mass_spectrometry_spectra','pepxml'}:
        if fmt=='pepxml':
            for _,el in ET.iterparse(p,events=('start',)):
                details={'root_element':el.tag.split('}')[-1]}; break
            if 'msms_pipeline_analysis' not in details.get('root_element',''): warnings.append('pepXML root tag did not match the common msms_pipeline_analysis name; review the file before analysis.')
        else:
            with open(p,'rt',encoding='utf-8',errors='replace') as f: details={'first_line':f.readline().strip()[:200]}
        route='Proteomics'; target='Peptide identification / spectra'
    elif fmt=='tabular':
        if p.suffix.lower() in {'.xlsx','.xls'}:
            import pandas as pd
            df=pd.read_excel(p,nrows=20)
        else:
            import pandas as pd
            sep='\t' if p.suffix.lower() in {'.tsv','.txt'} else ','
            df=pd.read_csv(p,sep=sep,nrows=20,comment='#')
        if df.empty or len(df.columns)<2: raise ValueError('Tabular file must contain at least two columns and one data row.')
        details={'columns':list(map(str,df.columns)),'preview_rows':len(df),'numeric_columns':list(map(str,df.select_dtypes(include='number').columns))}
        cols=' '.join(map(str,df.columns)).lower()
        if any(x in cols for x in ('lfq intensity','protein ids','protein_id','peptide','precursor')):
            route='Proteomics'; target='Protein / PTM quantification'; warnings.append('Column-name heuristic selected Proteomics. Confirm feature and sample columns before analysis.')
        else:
            route='Transcriptomics'; target='RNA-seq count table'; warnings.append('Column-name heuristic selected Transcriptomics. Confirm this is an unnormalised gene-by-sample count matrix before differential expression.')
    else:
        status='unrecognised'; route='Research Hub'; target='Manual inspection'; warnings.append('File extension is not mapped to a supported analysis workflow.')
    return {'path':str(p),'filename':p.name,'size_bytes':size,'format':fmt,'status':status,'module_route':route,'workflow_target':target,'details':details,'warnings':warnings}

def ingest_file(shell, path: str | Path, metadata: dict | None=None) -> dict[str,Any]:
    """Validate and pass a file into an existing module's supported loader."""
    result=validate_import(path); result['metadata']=metadata or {}
    route=result['module_route']; panel=None; handoff='not_loaded'
    if route=='Transcriptomics':
        panel=getattr(shell,'trans_panel',None)
        if panel and result['format']=='h5ad':
            try:
                import anndata as ad
                import numpy as np, pandas as pd
                adata=ad.read_h5ad(path)
                if int(adata.n_vars) * int(adata.n_obs) > 5_000_000:
                    raise ValueError('H5AD is larger than the in-memory exploratory loader limit (5 million matrix entries). Keep the file imported and use a backed/chunked single-cell workflow for this dataset.')
                panel._sc_load_anndata(adata, path)
                result['handoff']='loaded'; result['loaded_shape']=[int(adata.n_vars),int(adata.n_obs)]
                return result
            except ImportError: result['warnings'].append('Install anndata to load H5AD into the single-cell panel; structural validation completed only.')
        elif panel and result['format']=='tabular': panel.load_counts(str(path)); handoff='loaded'
        elif panel and result['format']=='fastq':
            panel.tabs.setCurrentIndex(4)
            result['warnings'].append('FASTQ is ready for the RNA-seq pipeline, but execution requires a reference genome, sample sheet and configured pipeline environment.')
            handoff='routed_for_pipeline'
    elif route=='Imaging':
        panel=getattr(shell,'imaging_panel',None)
        if panel: panel.open_image(str(path)); handoff='loaded'
    elif route=='Proteomics':
        panel=getattr(shell,'proteomics_panel',None)
        if panel and result['format']=='tabular': panel.load_table_path(str(path),'protein'); handoff='loaded'
        elif panel and result['format']=='mzml':
            panel.run_mzml_qc(str(path)); handoff='loaded_for_qc'
        elif panel:
            panel.tabs.setCurrentIndex(3 if result['format']=='pepxml' else 2)
            handoff='routed_for_review'
    shell._page_selected('page:'+route)
    result['handoff']=handoff
    return result
