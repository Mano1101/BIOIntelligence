"""3D neuron morphology and brain-region measurements (BIOINTELLIGENCE v0.42.0).

Inputs are user-reviewed binary traces/masks. This module does not infer neuron
identity, trace dendrites, or assign anatomical brain regions.
"""
from __future__ import annotations
import numpy as np
from .lazy_import import lazy_module

# Loaded on first use: see lazy_import for why.
ndi = lazy_module("scipy.ndimage")
from skimage.morphology import skeletonize

def _mask3d(value,name):
    a=np.asarray(value,dtype=bool)
    if a.ndim!=3 or not a.size or not a.any():
        raise ValueError(f"{name} must be a non-empty 3D (Z,Y,X) mask")
    return a

def _spacing(value):
    v=np.asarray(value,dtype=float)
    if v.shape!=(3,) or not np.isfinite(v).all() or (v<=0).any():
        raise ValueError("voxel_size_zyx must contain three positive finite values")
    return tuple(map(float,v))

def neuron_morphology_3d(trace_mask,voxel_size_zyx=(1,1,1),soma_mask=None):
    """Measure a supplied neuronal trace using 26-neighbour skeleton graph metrics."""
    mask=_mask3d(trace_mask,"trace_mask"); spacing=_spacing(voxel_size_zyx)
    sk=skeletonize(mask)
    # Count 26-neighbour skeleton links with physical anisotropic edge lengths.
    structure=np.ones((3,3,3),dtype=bool); structure[1,1,1]=False
    degree=np.zeros(sk.shape,dtype=np.uint8)
    length=0.0
    for dz in (-1,0,1):
      for dy in (-1,0,1):
       for dx in (-1,0,1):
        if (dz,dy,dx)==(0,0,0): continue
        shifted=ndi.shift(sk.astype(np.uint8),shift=(-dz,-dy,-dx),order=0,mode="constant",cval=0).astype(bool)
        degree += (sk & shifted)
        # Count each undirected edge once.
        if (dz,dy,dx) > (0,0,0):
            length += float(np.count_nonzero(sk & shifted)*np.linalg.norm(np.array([dz,dy,dx])*np.array(spacing)))
    endpoints=int(np.count_nonzero(sk & (degree==1)))
    branch_voxels=int(np.count_nonzero(sk & (degree>=3)))
    components,ncomp=ndi.label(sk,structure=structure)
    soma={}
    if soma_mask is not None:
        sm=np.asarray(soma_mask,dtype=bool)
        if sm.shape!=mask.shape or not sm.any(): raise ValueError("soma_mask must match trace and contain voxels")
        soma={"soma_voxels":int(sm.sum()),"soma_volume":float(sm.sum()*np.prod(spacing))}
    coords=np.argwhere(sk)
    return {"trace_voxels":int(mask.sum()),"skeleton_voxels":int(sk.sum()),
      "skeleton_length":float(length),"endpoints_26n":endpoints,
      "branch_voxels_26n":branch_voxels,"skeleton_components":int(ncomp),
      "skeleton_centroid_z":float(coords[:,0].mean()),
      "skeleton_centroid_y":float(coords[:,1].mean()),
      "skeleton_centroid_x":float(coords[:,2].mean()),
      "voxel_size_zyx":spacing,"length_unit":"calibrated" if spacing!=(1.,1.,1.) else "voxel",
      **soma,"method":"26-neighbour skeleton graph; validate against 3D trace overlay"}

def sholl_3d(trace_mask,center_zyx,radii,voxel_size_zyx=(1,1,1)):
    """Count skeleton components intersecting spherical shells at supplied radii."""
    mask=_mask3d(trace_mask,"trace_mask"); spacing=np.asarray(_spacing(voxel_size_zyx))
    c=np.asarray(center_zyx,dtype=float)
    if c.shape!=(3,) or not np.isfinite(c).all(): raise ValueError("center_zyx must be finite (z,y,x)")
    if np.any(c<0) or np.any(c>=np.array(mask.shape)): raise ValueError("center_zyx is outside the stack")
    rr=np.asarray(list(radii),dtype=float)
    if not rr.size or not np.isfinite(rr).all() or (rr<=0).any() or np.any(np.diff(rr)<=0):
        raise ValueError("radii must be positive, finite and strictly increasing")
    sk=skeletonize(mask)
    zz,yy,xx=np.indices(mask.shape)
    dist=np.sqrt(((zz-c[0])*spacing[0])**2+((yy-c[1])*spacing[1])**2+((xx-c[2])*spacing[2])**2)
    out=[]
    for r in rr:
        # Shell thickness is one minimum voxel spacing, centred on requested radius.
        half=float(np.min(spacing))/2
        shell=(dist>=r-half)&(dist<r+half)&sk
        labels,n=ndi.label(shell,structure=np.ones((3,3,3),bool))
        out.append({"radius":float(r),"intersections":int(n)})
    return {"center_zyx":tuple(map(float,c)),"points":out,
      "method":"skeleton connected components in spherical shells; inspect overlays"}

def soma_mask_volume(soma_mask,voxel_size_zyx=(1,1,1)):
    m=_mask3d(soma_mask,"soma_mask"); spacing=_spacing(voxel_size_zyx)
    labels,n=ndi.label(m,structure=np.ones((3,3,3),bool))
    return {"soma_voxels":int(m.sum()),"soma_volume":float(m.sum()*np.prod(spacing)),
            "components":int(n),"voxel_size_zyx":spacing}

def brain_region_cell_density(region_mask,cell_centers_zyx,voxel_size_zyx=(1,1,1),unit="um"):
    """Count supplied cell-centre coordinates inside a user-defined 3D region mask."""
    region=_mask3d(region_mask,"region_mask"); spacing=_spacing(voxel_size_zyx)
    coords=np.asarray(cell_centers_zyx,dtype=float)
    if coords.size==0: coords=np.empty((0,3),dtype=float)
    if coords.ndim!=2 or coords.shape[1]!=3 or not np.isfinite(coords).all():
        raise ValueError("cell_centers_zyx must be finite coordinates with shape (N,3)")
    inside=[]
    for c in coords:
        idx=np.rint(c).astype(int)
        if np.all(idx>=0) and np.all(idx<np.array(region.shape)) and region[tuple(idx)]:
            inside.append(c)
    volume=float(region.sum()*np.prod(spacing))
    count=len(inside)
    return {"region_voxels":int(region.sum()),"region_volume":volume,
      "cell_count":count,"cell_density_per_volume":float(count/volume) if volume else 0.0,
      "unit":unit,"volume_unit":f"{unit}^3","cells_per_mm3":float(count/(volume*1e-9)) if unit=="um" and volume else None,
      "outside_region_or_stack":int(len(coords)-count),
      "interpretation":"Density from supplied cell-centre coordinates and user-defined region mask."}

def region_label_summary(label_stack,voxel_size_zyx=(1,1,1),unit="um"):
    """Summarise user-supplied integer anatomical labels; no atlas registration."""
    labels=np.asarray(label_stack)
    if labels.ndim!=3 or not labels.size or not np.issubdtype(labels.dtype,np.integer):
        raise ValueError("label_stack must be a non-empty integer 3D array")
    spacing=_spacing(voxel_size_zyx); voxel_vol=float(np.prod(spacing))
    rows=[]
    for lab in np.unique(labels):
        if int(lab)==0: continue
        n=int(np.count_nonzero(labels==lab))
        rows.append({"region_label":int(lab),"voxels":n,"volume":n*voxel_vol,
                     "volume_unit":f"{unit}^3"})
    return rows
