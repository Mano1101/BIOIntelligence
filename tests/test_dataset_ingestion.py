import gzip
from pathlib import Path
import pytest
from biointel.core_dataset_ingestion import detect_format, validate_import

def test_detects_supported_modalities():
    assert detect_format('GSE1_counts.csv') == 'tabular'
    assert detect_format('SRR1.fastq.gz') == 'fastq'
    assert detect_format('cells.h5ad') == 'h5ad'
    assert detect_format('brain.ome.tiff') == 'microscopy_image'
    assert detect_format('run.mzML') == 'mzml'
    assert detect_format('search.pep.xml') == 'pepxml'

def test_fastq_validation(tmp_path):
    p=tmp_path/'reads.fastq'
    p.write_text('@r1\nACGT\n+\n!!!!\n', encoding="utf-8")
    r=validate_import(p)
    assert r['format']=='fastq' and r['module_route']=='Transcriptomics'
    assert r['details']['sequence_length']==4

def test_gz_fastq_validation(tmp_path):
    p=tmp_path/'reads.fq.gz'
    with gzip.open(p,'wt') as f: f.write('@r1\nACGT\n+\n!!!!\n')
    assert validate_import(p)['status']=='validated'

def test_rejects_malformed_fastq(tmp_path):
    p=tmp_path/'bad.fastq'; p.write_text('not-fastq\nACGT\n+\n!!!\n', encoding="utf-8")
    with pytest.raises(ValueError): validate_import(p)

def test_tabular_routes_counts_to_transcriptomics(tmp_path):
    p=tmp_path/'counts.csv'; p.write_text('gene,ctrl_1,ctrl_2\nTP53,10,12\nEGFR,5,7\n', encoding="utf-8")
    r=validate_import(p)
    assert r['module_route']=='Transcriptomics'
    assert 'gene' in r['details']['columns']

def test_tabular_routes_protein_quant_by_headers(tmp_path):
    p=tmp_path/'protein.csv'; p.write_text('Protein IDs,LFQ intensity A,LFQ intensity B\nP1,10,12\n', encoding="utf-8")
    r=validate_import(p)
    assert r['module_route']=='Proteomics'

def test_mzml_xml_root_validation(tmp_path):
    p=tmp_path/'run.mzML'; p.write_text('<mzML><run/></mzML>', encoding="utf-8")
    assert validate_import(p)['workflow_target']=='mzML acquisition QC'

def test_rejects_wrong_mzml_root(tmp_path):
    p=tmp_path/'run.mzML'; p.write_text('<notMzML/>', encoding="utf-8")
    with pytest.raises(ValueError): validate_import(p)

def test_unknown_format_is_not_auto_analysed(tmp_path):
    p=tmp_path/'mystery.bin'; p.write_bytes(b'abc')
    r=validate_import(p)
    assert r['status']=='unrecognised' and r['module_route']=='Research Hub'
