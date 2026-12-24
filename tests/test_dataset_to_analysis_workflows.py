import pandas as pd
import pytest
from biointel import core_rnaseq as rnaseq
from biointel import core_batch_images


def test_fastq_pair_discovery_and_sample_sheet(tmp_path):
    (tmp_path / 'A_S1_L001_R1_001.fastq.gz').write_bytes(b'')
    (tmp_path / 'A_S1_L001_R2_001.fastq.gz').write_bytes(b'')
    (tmp_path / 'B_R1.fastq.gz').write_bytes(b'')
    df = rnaseq.discover_fastq_pairs(str(tmp_path))
    assert set(df['sample']) == {'A', 'B'}
    a = df[df['sample'] == 'A'].iloc[0]
    assert a.fastq_1.endswith('A_S1_L001_R1_001.fastq.gz')
    assert a.fastq_2.endswith('A_S1_L001_R2_001.fastq.gz')
    out = tmp_path / 'samplesheet.csv'
    rnaseq.write_nfcore_samplesheet(df, str(out))
    loaded = pd.read_csv(out)
    assert list(loaded.columns) == ['sample', 'fastq_1', 'fastq_2', 'strandedness']
    assert len(loaded) == 2


def test_fastq_discovery_reports_unmatched(tmp_path):
    (tmp_path / 'weird.fastq').write_text('@r\nA\n+\n!\n', encoding="utf-8")
    with pytest.raises(ValueError, match='No usable FASTQ'):
        rnaseq.discover_fastq_pairs(str(tmp_path))


def test_batch_image_manifest_preserves_metadata(tmp_path):
    from PIL import Image
    Image.new('RGB', (20, 10)).save(tmp_path / 'slide1.png')
    metadata = tmp_path / 'metadata.csv'
    pd.DataFrame([{'filename':'slide1.png','animal_id':'M01','group':'Control'}]).to_csv(metadata,index=False)
    out = tmp_path / 'manifest.csv'
    frame = core_batch_images.build_image_manifest(str(tmp_path), metadata_csv=str(metadata), output_csv=str(out))
    assert len(frame) == 1
    assert frame.iloc[0]['width_px'] == 20
    assert frame.iloc[0]['height_px'] == 10
    assert frame.iloc[0]['metadata_animal_id'] == 'M01'
    assert out.is_file()


def test_backed_h5ad_qc_streams_chunks_and_keeps_obs(monkeypatch, tmp_path):
    import sys, types, numpy as np
    class FakeFile:
        closed = False
        def close(self): self.closed = True
    class FakeAdata:
        n_obs, n_vars = 3, 2
        obs_names = ['c1','c2','c3']
        var_names = ['GeneA','MT-ND1']
        obs = pd.DataFrame({'batch':['b1','b1','b2'], 'condition':['ctl','ctl','trt']})
        X = np.array([[1,1],[0,2],[3,0]])
        file = FakeFile()
    fake = FakeAdata()
    monkeypatch.setitem(sys.modules, 'anndata', types.SimpleNamespace(read_h5ad=lambda *a, **k: fake))
    from biointel import core_singlecell
    out = tmp_path / 'qc.csv'
    result = core_singlecell.backed_h5ad_qc('fake.h5ad', str(out), chunk_size=2)
    assert len(result) == 3
    assert 'obs_batch' in result.columns and result.loc[2, 'obs_condition'] == 'trt'
    assert fake.file.closed
    assert out.is_file()
