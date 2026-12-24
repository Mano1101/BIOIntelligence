"""Batch microscopy image inventory with metadata and provenance preservation."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
import pandas as pd

IMAGE_SUFFIXES={'.tif','.tiff','.png','.jpg','.jpeg','.bmp'}

def _sha256(path: Path, block_size: int=1024*1024) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(block_size),b''): h.update(block)
    return h.hexdigest()

def build_image_manifest(directory: str, recursive: bool=True, metadata_csv: str|None=None,
                         output_csv: str|None=None, chunk_hash: bool=True) -> pd.DataFrame:
    """Inventory all supported images, preserving relative paths and supplied metadata.

    Optional metadata CSV is joined by relative_path or filename. Image dimensions,
    axes, OME metadata, file size, mtime and SHA256 are recorded when available.
    No pixel data are modified and no segmentation is run.
    """
    root=Path(directory).expanduser().resolve()
    if not root.is_dir(): raise NotADirectoryError(str(root))
    supplied={}
    if metadata_csv:
        meta=pd.read_csv(metadata_csv,dtype=str).fillna('')
        key='relative_path' if 'relative_path' in meta.columns else ('filename' if 'filename' in meta.columns else None)
        if not key: raise ValueError('Metadata CSV must contain a relative_path or filename column.')
        if meta[key].duplicated().any(): raise ValueError(f'Metadata key {key} contains duplicates.')
        supplied={str(r[key]):{k:str(v) for k,v in r.items() if k!=key} for _,r in meta.iterrows()}
    paths=sorted(root.rglob('*') if recursive else root.iterdir())
    records=[]
    for path in paths:
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES: continue
        rel=path.relative_to(root).as_posix(); stat=path.stat()
        rec={'filename':path.name,'relative_path':rel,'absolute_path':str(path),'format':path.suffix.lower().lstrip('.'),
             'size_bytes':stat.st_size,'modified_time_epoch':stat.st_mtime,'width_px':None,'height_px':None,
             'axes':None,'shape':None,'ome':False,'sha256':_sha256(path) if chunk_hash else None}
        try:
            import tifffile
            if path.suffix.lower() in {'.tif','.tiff'}:
                with tifffile.TiffFile(path) as tf:
                    if tf.series:
                        series=tf.series[0]; shape=tuple(int(x) for x in series.shape)
                        rec.update({'shape':'x'.join(map(str,shape)),'axes':str(series.axes),'ome':bool(tf.ome_metadata)})
                        if len(shape)>=2: rec.update({'height_px':shape[-2],'width_px':shape[-1]})
        except ImportError:
            pass
        except Exception as exc:
            rec['metadata_warning']=str(exc)
        if rec['width_px'] is None:
            try:
                from PIL import Image
                with Image.open(path) as im: rec.update({'width_px':im.width,'height_px':im.height,'shape':f'{im.height}x{im.width}'})
            except Exception as exc: rec['metadata_warning']=str(exc)
        extra=supplied.get(rel,supplied.get(path.name,{}))
        rec.update({f'metadata_{k}':v for k,v in extra.items()})
        records.append(rec)
    if not records: raise ValueError('No supported microscopy images were found in the selected folder.')
    df=pd.DataFrame(records)
    if output_csv: df.to_csv(output_csv,index=False)
    return df


def detect_image_channels(path: str) -> dict:
    """Read channel count/names from OME metadata or TIFF axes without guessing biology."""
    p=Path(path)
    if not p.is_file(): raise FileNotFoundError(path)
    result={'path':str(p.resolve()),'channel_count':1,'channel_names':[],'axes':None,'shape':None,'source':'image dimensions'}
    try:
        import tifffile
        with tifffile.TiffFile(p) as tf:
            if tf.series:
                s=tf.series[0]; result['axes']=str(s.axes); result['shape']='x'.join(map(str,s.shape))
                if 'C' in s.axes:
                    result['channel_count']=int(s.shape[s.axes.index('C')])
                if tf.ome_metadata:
                    import xml.etree.ElementTree as ET
                    root=ET.fromstring(tf.ome_metadata)
                    names=[]
                    for el in root.iter():
                        if el.tag.endswith('Channel'):
                            names.append(el.attrib.get('Name') or el.attrib.get('ID',''))
                    result['channel_names']=names
                    if names: result['source']='OME channel metadata'
    except ImportError:
        pass
    return result


def quantify_label_images(label_dir: str, output_csv: str) -> pd.DataFrame:
    """Summarize per-image instance count and object areas from label masks."""
    root=Path(label_dir).expanduser().resolve()
    if not root.is_dir(): raise NotADirectoryError(str(root))
    rows=[]
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.suffix.lower() not in {'.tif','.tiff'}: continue
        try:
            import tifffile
            labels=tifffile.imread(p)
            if labels.ndim>2: labels=labels[...,0]
            values, counts=__import__('numpy').unique(labels, return_counts=True)
            keep=values>0; areas=counts[keep]
            rows.append({'filename':p.name,'relative_path':p.relative_to(root).as_posix(),
                         'objects':int(len(areas)),'mean_area_px':float(areas.mean()) if len(areas) else 0.0,
                         'median_area_px':float(__import__('numpy').median(areas)) if len(areas) else 0.0,
                         'total_foreground_px':int(areas.sum())})
        except Exception as exc:
            rows.append({'filename':p.name,'relative_path':p.relative_to(root).as_posix(),
                         'objects':None,'error':str(exc)})
    if not rows: raise ValueError('No TIFF label masks found.')
    frame=pd.DataFrame(rows); frame.to_csv(output_csv,index=False); return frame
