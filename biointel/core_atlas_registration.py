"""Landmark-based 3D brain atlas registration and region quantification.

This is an affine registration helper using user-supplied corresponding landmarks.
It is not an automatic atlas registration or anatomical segmentation system.
"""
from __future__ import annotations
import numpy as np
from scipy.ndimage import affine_transform

def fit_affine_landmarks(source_zyx, target_zyx):
    """Fit target = source @ linear.T + offset from >=4 non-coplanar 3D points."""
    src=np.asarray(source_zyx,dtype=float); dst=np.asarray(target_zyx,dtype=float)
    if src.ndim!=2 or dst.ndim!=2 or src.shape!=dst.shape or src.shape[1]!=3:
        raise ValueError("source_zyx and target_zyx must have matching shape (N,3)")
    if len(src)<4 or not np.isfinite(src).all() or not np.isfinite(dst).all():
        raise ValueError("At least four finite 3D landmark pairs are required")
    design=np.column_stack([src,np.ones(len(src))])
    if np.linalg.matrix_rank(design)<4:
        raise ValueError("Source landmarks are coplanar or geometrically degenerate")
    coeff,_,_,_=np.linalg.lstsq(design,dst,rcond=None)
    linear=coeff[:3,:].T
    offset=coeff[3,:]
    pred=src@linear.T+offset
    residual=np.linalg.norm(pred-dst,axis=1)
    return {"linear":linear,"offset":offset,"landmark_rmse":float(np.sqrt(np.mean(residual**2))),
            "landmark_residuals":residual,"n_landmarks":int(len(src)),
            "source_to_target_convention":"target_zyx = linear @ source_zyx + offset"}

def transform_points(points_zyx, registration):
    p=np.asarray(points_zyx,dtype=float)
    if p.size==0: return np.empty((0,3),dtype=float)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all():
        raise ValueError("points_zyx must be finite with shape (N,3)")
    linear=np.asarray(registration["linear"],dtype=float)
    offset=np.asarray(registration["offset"],dtype=float)
    if linear.shape!=(3,3) or offset.shape!=(3,): raise ValueError("Invalid registration object")
    return p@linear.T+offset

def resample_label_volume(source_labels, target_shape_zyx, registration, order=0):
    """Resample integer labels into target grid; nearest-neighbour only."""
    src=np.asarray(source_labels)
    shape=tuple(int(v) for v in target_shape_zyx)
    if src.ndim!=3 or not np.issubdtype(src.dtype,np.integer):
        raise ValueError("source_labels must be a 3D integer label volume")
    if len(shape)!=3 or any(v<=0 for v in shape): raise ValueError("target_shape_zyx must be three positive dimensions")
    if order!=0: raise ValueError("Label resampling only supports nearest-neighbour order=0")
    linear=np.asarray(registration["linear"],dtype=float); offset=np.asarray(registration["offset"],dtype=float)
    if linear.shape!=(3,3) or offset.shape!=(3,) or not np.isfinite(linear).all() or not np.isfinite(offset).all():
        raise ValueError("Invalid affine registration matrix")
    if abs(np.linalg.det(linear))<1e-10: raise ValueError("Affine transform is singular")
    inv=np.linalg.inv(linear)
    # scipy maps output target indices to input source indices.
    matrix=inv
    shift=-inv@offset
    out=affine_transform(src,matrix=matrix,offset=shift,output_shape=shape,
                         order=0,mode="constant",cval=0,prefilter=False)
    return out.astype(src.dtype,copy=False)

def region_quantification(label_volume, cell_centers_zyx, labels=None):
    """Count transformed cell centres in each non-zero integer atlas region."""
    lab=np.asarray(label_volume)
    if lab.ndim!=3 or not np.issubdtype(lab.dtype,np.integer):
        raise ValueError("label_volume must be a 3D integer volume")
    pts=np.asarray(cell_centers_zyx,dtype=float)
    if pts.size==0: pts=np.empty((0,3),dtype=float)
    if pts.ndim!=2 or pts.shape[1]!=3 or not np.isfinite(pts).all():
        raise ValueError("cell_centers_zyx must have shape (N,3)")
    selected=sorted(int(x) for x in (np.unique(lab) if labels is None else labels) if int(x)!=0)
    counts={x:0 for x in selected}; outside=0
    for p in pts:
        idx=np.rint(p).astype(int)
        if np.any(idx<0) or np.any(idx>=np.array(lab.shape)):
            outside+=1; continue
        value=int(lab[tuple(idx)])
        if value in counts: counts[value]+=1
        else: outside+=1
    return {"region_counts":[{"region_label":k,"cell_count":v} for k,v in counts.items()],
            "total_cells":int(len(pts)),"cells_assigned":int(sum(counts.values())),
            "outside_or_unlabelled":int(outside),
            "note":"Counts depend on landmark registration and cell-centre coordinate accuracy."}
