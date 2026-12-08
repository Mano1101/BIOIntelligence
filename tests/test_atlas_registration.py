import numpy as np
import pytest
from biointel import core_atlas_registration as a

def landmarks():
    src=np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,1],[2,2,2]],float)
    dst=src+np.array([3,4,5])
    return src,dst

def test_fit_translation_and_transform_points():
    src,dst=landmarks()
    reg=a.fit_affine_landmarks(src,dst)
    assert reg["landmark_rmse"]<1e-10
    mapped=a.transform_points([[1,2,3]],reg)
    assert mapped[0]==pytest.approx([4,6,8])

def test_fit_affine_scale_and_translation():
    src,dst=landmarks()
    linear=np.diag([2.,3.,4.]); offset=np.array([1.,2.,3.])
    target=src@linear.T+offset
    reg=a.fit_affine_landmarks(src,target)
    assert reg["linear"]==pytest.approx(linear)
    assert reg["offset"]==pytest.approx(offset)

def test_reject_coplanar_landmarks():
    src=np.array([[0,0,0],[1,0,0],[0,1,0],[1,1,0]],float)
    with pytest.raises(ValueError): a.fit_affine_landmarks(src,src)

def test_reject_too_few_or_invalid_landmarks():
    with pytest.raises(ValueError): a.fit_affine_landmarks(np.zeros((3,3)),np.zeros((3,3)))
    with pytest.raises(ValueError): a.fit_affine_landmarks(np.full((4,3),np.nan),np.zeros((4,3)))

def test_resample_label_volume_translation():
    src=np.zeros((5,5,5),dtype=np.uint16); src[1,1,1]=7
    reg={"linear":np.eye(3),"offset":np.array([1.,0.,0.])}
    out=a.resample_label_volume(src,(6,5,5),reg)
    assert out[2,1,1]==7

def test_resample_rejects_noninteger_and_singular():
    with pytest.raises(ValueError): a.resample_label_volume(np.zeros((2,2,2),float),(2,2,2),{"linear":np.eye(3),"offset":np.zeros(3)})
    with pytest.raises(ValueError): a.resample_label_volume(np.zeros((2,2,2),int),(2,2,2),{"linear":np.zeros((3,3)),"offset":np.zeros(3)})

def test_region_quantification():
    lab=np.zeros((5,5,5),int); lab[:2]=10; lab[2:]=20
    pts=np.array([[0,0,0],[3,1,1],[8,8,8],[1,1,1]],float)
    r=a.region_quantification(lab,pts)
    counts={x["region_label"]:x["cell_count"] for x in r["region_counts"]}
    assert counts=={10:2,20:1}
    assert r["outside_or_unlabelled"]==1

def test_region_specific_selection_and_empty_cells():
    lab=np.ones((2,2,2),int); lab[0]=2
    r=a.region_quantification(lab,np.empty((0,3)),labels=[2])
    assert r["region_counts"]==[{"region_label":2,"cell_count":0}]
    assert r["total_cells"]==0

def test_reject_bad_points():
    with pytest.raises(ValueError): a.transform_points([[1,2]],{"linear":np.eye(3),"offset":np.zeros(3)})
