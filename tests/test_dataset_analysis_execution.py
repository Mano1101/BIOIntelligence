import pandas as pd
import pytest
from biointel import core_rnaseq as rn
from biointel import core_batch_images as bi


def test_import_nfcore_integer_counts(tmp_path):
    p=tmp_path/'gene_counts.tsv'
    p.write_text('Geneid\tChr\tStart\tEnd\tStrand\tLength\ts1\ts2\nG1\t1\t1\t9\t+\t9\t10\t12\nG2\t1\t10\t20\t-\t11\t4\t5\n', encoding="utf-8")
    df=rn.import_nfcore_counts(str(p))
    assert list(df.columns)==['Gene','s1','s2']
    assert df.shape==(2,3)


def test_import_rejects_tpm_as_counts(tmp_path):
    p=tmp_path/'counts.csv'; p.write_text('Gene,s1,s2\nG1,1.5,2.1\n', encoding="utf-8")
    with pytest.raises(ValueError, match='non-integer'):
        rn.import_nfcore_counts(str(p))


def test_detect_channel_metadata_without_inventing_names(tmp_path):
    tifffile=pytest.importorskip('tifffile')
    import numpy as np
    p=tmp_path/'multi.tif'
    tifffile.imwrite(p, np.zeros((2,16,16),dtype='uint8'), metadata={'axes':'CYX'})
    result=bi.detect_image_channels(str(p))
    assert result['channel_count']==2
    assert result['channel_names']==[]


def test_quantify_label_masks(tmp_path):
    tifffile=pytest.importorskip('tifffile')
    import numpy as np
    labels=np.zeros((10,10),dtype='uint16'); labels[1:3,1:3]=1; labels[5:8,5:8]=2
    tifffile.imwrite(tmp_path/'labels.tif',labels)
    out=tmp_path/'measurements.csv'
    df=bi.quantify_label_images(str(tmp_path),str(out))
    row=df.iloc[0]
    assert row.objects==2
    assert row.total_foreground_px==13
    assert out.exists()
