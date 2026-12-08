import numpy as np
import pytest
from biointel import core_microscopy_3d as m

def test_metadata_physical_volume():
    a=np.zeros((2,3,4),dtype=np.uint16)
    x=m.stack_metadata(a,(2,1,0.5))
    assert x["physical_volume"] == pytest.approx(24.0)
    assert x["voxel_volume"] == pytest.approx(1.0)

@pytest.mark.parametrize("spacing",[(1,2),(1,0,1),(1,float("nan"),1)])
def test_invalid_spacing(spacing):
    with pytest.raises(ValueError): m.validate_voxel_size(spacing)

def test_manual_threshold_bright_and_dark():
    a=np.array([[[0,1],[2,3]]],dtype=float)
    b,t=m.threshold_stack(a,"Manual",1.5,True)
    assert t==1.5 and b.sum()==2
    c,_=m.threshold_stack(a,"Manual",1.5,False)
    assert c.sum()==2

def test_3d_connected_objects_and_min_size():
    a=np.zeros((4,5,6),bool)
    a[0:2,0:2,0:2]=1
    a[3,4,5]=1
    r=m.segment_3d_objects(a,min_voxels=2)
    assert r["object_count"]==1
    assert len(r["objects"])==1 and r["objects"][0]["voxels"]==8

def test_3d_measurement_calibrated_volume():
    a=np.zeros((3,3,3),float); a[1,1,1]=5; a[1,1,2]=7
    labels=np.zeros_like(a,dtype=int); labels[1,1,1:3]=1
    row=m.measure_3d_objects(a,labels,(2,1,0.5))[0]
    assert row["volume"]==pytest.approx(2.0)
    assert row["mean_intensity"]==pytest.approx(6.0)
    assert row["integrated_intensity"]==pytest.approx(12.0)

def test_3d_colocalisation_metrics():
    a=np.zeros((2,3,3),bool); b=a.copy()
    a[0,0,:2]=1; b[0,0,1:3]=1
    r=m.colocalisation_3d(a,b,(2,1,1))
    assert r["overlap_voxels"]==1
    assert r["dice"]==pytest.approx(0.5)
    assert r["overlap_volume"]==pytest.approx(2.0)

def test_z_profile_roi():
    a=np.arange(24).reshape(2,3,4)
    roi=np.zeros_like(a,bool); roi[:,0,0]=1
    rows=m.z_profile(a,roi,2.5)
    assert rows[1]["z_position"]==2.5
    assert rows[1]["mean_intensity"]==12

def test_reject_non_3d_and_shape_mismatch():
    with pytest.raises(ValueError): m.stack_metadata(np.zeros((4,4)))
    with pytest.raises(ValueError): m.colocalisation_3d(np.zeros((2,2,2)),np.zeros((2,2,3)))
