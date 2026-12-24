import numpy as np
import pytest
from biointel import core_neuron_3d as n

def test_straight_trace_length_and_endpoints():
    a=np.zeros((7,7,7),bool); a[3,3,1:6]=1
    r=n.neuron_morphology_3d(a,(2,1,1))
    assert r["skeleton_length"]==pytest.approx(4.0)
    assert r["endpoints_26n"]==2
    assert r["skeleton_components"]==1

def test_branching_trace_detects_branch_voxels():
    a=np.zeros((9,9,9),bool)
    a[4,4,1:8]=1; a[4,1:8,4]=1
    r=n.neuron_morphology_3d(a)
    assert r["branch_voxels_26n"]>=1
    assert r["endpoints_26n"]>=3

def test_soma_volume_calibrated():
    a=np.zeros((4,4,4),bool); a[1:3,1:3,1:3]=1
    r=n.soma_mask_volume(a,(2,1,0.5))
    assert r["soma_volume"]==pytest.approx(8.0)
    assert r["components"]==1

def test_sholl_3d_returns_sorted_radii():
    a=np.zeros((11,11,11),bool); a[5,5,1:10]=1
    r=n.sholl_3d(a,(5,5,5),[1,2,3,4],(1,1,1))
    assert [x["radius"] for x in r["points"]]==[1,2,3,4]
    assert all(x["intersections"]>=0 for x in r["points"])

def test_region_cell_density_and_outside():
    roi=np.zeros((5,5,5),bool); roi[1:4,1:4,1:4]=1
    coords=np.array([[1,1,1],[2,2,2],[0,0,0],[9,9,9]])
    r=n.brain_region_cell_density(roi,coords,(1,1,1))
    assert r["cell_count"]==2
    assert r["outside_region_or_stack"]==2
    assert r["region_volume"]==27
    assert r["cells_per_mm3"]==pytest.approx(2/27*1e9)

def test_integer_region_label_summary():
    labels=np.zeros((2,3,4),dtype=np.uint16); labels[0]=1; labels[1,:,0:2]=2
    r=n.region_label_summary(labels,(2,1,1))
    assert len(r)==2 and r[0]["volume"]==pytest.approx(24)

@pytest.mark.parametrize("bad",[(1,2),(1,0,1),(1,float("nan"),1)])
def test_bad_voxel_spacing(bad):
    a=np.ones((2,2,2),bool)
    with pytest.raises(ValueError): n.neuron_morphology_3d(a,bad)

def test_reject_invalid_center_and_region_shape():
    a=np.ones((3,3,3),bool)
    with pytest.raises(ValueError): n.sholl_3d(a,(-1,1,1),[1])
    with pytest.raises(ValueError): n.brain_region_cell_density(a,np.ones((2,2)))
