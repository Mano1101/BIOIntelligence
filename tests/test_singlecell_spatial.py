import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from biointel import core_singlecell as sc


class SingleCellTests(unittest.TestCase):
    def setUp(self):
        self.genes=["GeneA","GeneB","MT-ND1","GeneD"]
        self.cells=["C1","C2","C3","C4","C5","C6"]
        self.counts=np.array([[10,12,0,20,21,19],
                              [0,1,10,0,1,0],
                              [1,1,2,1,1,1],
                              [5,6,8,9,10,11]])

    def test_counts_from_frame(self):
        df=pd.DataFrame({"gene":self.genes,**{c:self.counts[:,i] for i,c in enumerate(self.cells)}})
        genes,cells,x=sc.counts_from_frame(df,"gene")
        self.assertEqual(genes,self.genes)
        self.assertEqual(x.shape,(4,6))

    def test_counts_reject_non_integer(self):
        df=pd.DataFrame({"gene":["A","B"],"C1":[1.2,2]})
        with self.assertRaises(ValueError): sc.counts_from_frame(df,"gene")

    def test_qc_metrics(self):
        m=sc.qc_metrics(self.genes,self.cells,self.counts)
        self.assertEqual(m.loc[0,"detected_genes"],3)
        self.assertGreater(m.loc[0,"mitochondrial_percent"],0)

    def test_filter_cells(self):
        m=sc.qc_metrics(self.genes,self.cells,self.counts)
        filtered,keep=sc.filter_cells(self.counts,m,min_genes=2,min_counts=1,max_mito_percent=100)
        self.assertEqual(filtered.shape[1],int(keep.sum()))

    def test_normalize_log1p(self):
        x=sc.normalize_log1p(self.counts)
        self.assertEqual(x.shape,self.counts.shape)
        self.assertTrue(np.isfinite(x).all())

    def test_hvg_and_pca(self):
        x=sc.normalize_log1p(self.counts)
        mask,stats=sc.highly_variable_genes(x,3)
        self.assertEqual(int(mask.sum()),3)
        pcs,var=sc.pca_embedding(x[mask],3)
        self.assertEqual(pcs.shape[0],6)
        self.assertAlmostEqual(float(var.sum()),1.0,places=5)

    def test_kmeans_clusters(self):
        x=sc.normalize_log1p(self.counts)
        pcs,_=sc.pca_embedding(x,3)
        labels=sc.cluster_cells(pcs[:,:2],2)
        self.assertEqual(len(labels),6)
        self.assertEqual(len(set(labels)),2)

    def test_marker_tests(self):
        x=sc.normalize_log1p(self.counts)
        labels=np.array([0,0,0,1,1,1])
        markers=sc.marker_tests(x,self.genes,labels)
        self.assertEqual(set(markers.cluster),{0,1})
        self.assertIn("q_fdr_bh",markers.columns)

    def test_spatial_coordinates_and_mapping(self):
        coords=pd.DataFrame({"spot":self.cells,"x":range(6),"y":[0,1,0,1,0,1]})
        result=sc.spatial_expression_summary(self.genes,self.cells,self.counts,coords,"GeneA")
        self.assertEqual(len(result),6)
        self.assertIn("expression_count",result.columns)

    def test_spatial_reject_duplicate_spot(self):
        coords=pd.DataFrame({"spot":["s1","s1"],"x":[0,1],"y":[1,2]})
        with self.assertRaises(ValueError): sc.validate_spatial_coordinates(coords)


if __name__=="__main__": unittest.main()
