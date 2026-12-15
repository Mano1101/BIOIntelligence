"""3D microscopy stack quantification for BIOINTELLIGENCE v0.41.0.

Quantifies voxel masks and intensity channels supplied by the user. It does not
identify biological markers or infer colocalisation causality.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
import numpy as np
from .lazy_import import lazy_module

# Loaded on first use: see lazy_import for why.
ndi = lazy_module("scipy.ndimage")
from skimage import filters, measure

def _stack(a, name="stack"):
    x=np.asarray(a)
    if x.ndim != 3 or any(d < 1 for d in x.shape):
        raise ValueError(f"{name} must be a non-empty 3D (Z,Y,X) array")
    if not np.isfinite(x).all():
        raise ValueError(f"{name} must contain only finite values")
    return x

def validate_voxel_size(voxel_size_zyx):
    v=np.asarray(voxel_size_zyx,dtype=float)
    if v.shape != (3,) or not np.isfinite(v).all() or (v<=0).any():
        raise ValueError("voxel_size_zyx must contain three positive finite values (Z,Y,X)")
    return tuple(map(float,v))

def stack_metadata(stack, voxel_size_zyx=(1,1,1), unit="um"):
    a=_stack(stack); vz,vy,vx=validate_voxel_size(voxel_size_zyx)
    z,y,x=a.shape
    return {"shape_z_y_x":(int(z),int(y),int(x)),"dtype":str(a.dtype),
            "voxel_size_z_y_x":(vz,vy,vx),"unit":str(unit),
            "voxel_volume":vz*vy*vx,"physical_volume":float(z*y*x*vz*vy*vx)}

def threshold_stack(stack, method="Otsu", manual_threshold=None, bright=True):
    a=_stack(stack).astype(float,copy=False)
    if method=="Otsu": t=float(filters.threshold_otsu(a))
    elif method=="Li": t=float(filters.threshold_li(a))
    elif method=="Yen": t=float(filters.threshold_yen(a))
    elif method=="Manual":
        if manual_threshold is None or not np.isfinite(manual_threshold):
            raise ValueError("Manual threshold requires a finite threshold value")
        t=float(manual_threshold)
    else: raise ValueError("method must be Otsu, Li, Yen or Manual")
    mask=a>t if bright else a<t
    return mask, t

def segment_3d_objects(binary_mask, min_voxels=1, connectivity=3):
    m=np.asarray(binary_mask,dtype=bool)
    _stack(m,"binary_mask")
    if int(min_voxels)<1: raise ValueError("min_voxels must be >= 1")
    if connectivity not in (1,2,3): raise ValueError("connectivity must be 1, 2 or 3")
    structure=ndi.generate_binary_structure(3,int(connectivity))
    labels,n=ndi.label(m,structure=structure)
    counts=np.bincount(labels.ravel())
    keep=np.flatnonzero(counts>=int(min_voxels)); keep=keep[keep!=0]
    out=np.zeros_like(labels,dtype=np.int32)
    objects=[]
    for new_id,old_id in enumerate(keep,1):
        coords=np.argwhere(labels==old_id)
        out[labels==old_id]=new_id
        z,y,x=coords.mean(axis=0)
        objects.append({"object_id":new_id,"voxels":int(len(coords)),
                        "centroid_z_px":float(z),"centroid_y_px":float(y),
                        "centroid_x_px":float(x)})
    return {"labels":out,"objects":objects,"object_count":len(objects),
            "connectivity":int(connectivity),"min_voxels":int(min_voxels)}

def measure_3d_objects(intensity_stack, labels, voxel_size_zyx=(1,1,1), unit="um"):
    a=_stack(intensity_stack,"intensity_stack").astype(float,copy=False)
    lab=np.asarray(labels)
    if lab.shape!=a.shape or lab.ndim!=3 or not np.issubdtype(lab.dtype,np.integer):
        raise ValueError("labels must be an integer 3D array matching intensity_stack")
    vz,vy,vx=validate_voxel_size(voxel_size_zyx)
    rows=[]
    for region in measure.regionprops(lab,intensity_image=a):
        coords=region.coords
        rows.append({"object_id":int(region.label),"voxels":int(region.area),
          "volume":float(region.area*vz*vy*vx),
          "centroid_z":float(region.centroid[0]*vz),
          "centroid_y":float(region.centroid[1]*vy),
          "centroid_x":float(region.centroid[2]*vx),
          "mean_intensity":float(region.intensity_mean),
          "max_intensity":float(a[tuple(coords.T)].max()),
          "integrated_intensity":float(a[tuple(coords.T)].sum()),
          "unit":unit,"volume_unit":f"{unit}^3"})
    return rows

def colocalisation_3d(mask_a, mask_b, voxel_size_zyx=(1,1,1)):
    a=np.asarray(mask_a,dtype=bool); b=np.asarray(mask_b,dtype=bool)
    _stack(a,"mask_a"); _stack(b,"mask_b")
    if a.shape!=b.shape: raise ValueError("colocalisation masks must have matching shapes")
    validate_voxel_size(voxel_size_zyx)
    inter=int(np.count_nonzero(a&b)); na=int(a.sum()); nb=int(b.sum())
    union=int(np.count_nonzero(a|b))
    return {"voxels_a":na,"voxels_b":nb,"overlap_voxels":inter,
       "volume_a":float(na*np.prod(voxel_size_zyx)),
       "volume_b":float(nb*np.prod(voxel_size_zyx)),
       "overlap_volume":float(inter*np.prod(voxel_size_zyx)),
       "dice":float(2*inter/(na+nb)) if na+nb else 0.0,
       "jaccard":float(inter/union) if union else 0.0,
       "interpretation":"Voxel-mask overlap only; not proof of molecular interaction."}

def z_profile(stack, roi_mask=None, voxel_size_z=1.0):
    a=_stack(stack).astype(float,copy=False)
    if not np.isfinite(voxel_size_z) or voxel_size_z<=0: raise ValueError("voxel_size_z must be positive")
    if roi_mask is None: roi=np.ones(a.shape,dtype=bool)
    else:
        roi=np.asarray(roi_mask,dtype=bool)
        if roi.shape!=a.shape or not roi.any(): raise ValueError("roi_mask must match stack and contain voxels")
    vals=[]
    for z in range(a.shape[0]):
        v=a[z][roi[z]]
        vals.append({"z_index":z,"z_position":float(z*voxel_size_z),
                     "voxel_count":int(v.size),"mean_intensity":float(v.mean()) if v.size else float("nan"),
                     "integrated_intensity":float(v.sum()) if v.size else 0.0})
    return vals

def sha256_stack_file(path, chunk_size=1024*1024):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(chunk_size),b""): h.update(block)
    return h.hexdigest()
