from pathlib import Path
from biointel import core_ensemble_docking as ed


def test_discover_receptors(tmp_path):
    (tmp_path/'a.pdb').write_text('ATOM\n', encoding="utf-8")
    (tmp_path/'b.pdbqt').write_text('ATOM\n', encoding="utf-8")
    (tmp_path/'ignore.txt').write_text('x', encoding="utf-8")
    got = ed.discover_receptors(str(tmp_path))
    assert [Path(x).name for x in got] == ['a.pdb', 'b.pdbqt']


def test_discover_receptors_empty(tmp_path):
    try:
        ed.discover_receptors(str(tmp_path))
    except ValueError as exc:
        assert 'No PDB/PDBQT' in str(exc)
    else:
        assert False


def test_ensemble_run_writes_summary(monkeypatch, tmp_path):
    receptor = tmp_path/'model1.pdbqt'; receptor.write_text('ATOM\n', encoding="utf-8")
    ligand = tmp_path/'ligand.pdbqt'; ligand.write_text('ATOM\n', encoding="utf-8")
    monkeypatch.setattr(ed.shutil, 'which', lambda x: '/usr/bin/vina')
    def build(*args, **kwargs): return ['vina']
    def run(args, out):
        Path(out).write_text('MODEL\n', encoding="utf-8")
        return {'returncode': 0, 'stdout': '', 'stderr': '',
                'scores': [{'mode':1,'affinity_kcal_mol':-7.2,'rmsd_lower_A':0.0,'rmsd_upper_A':0.0}]}
    monkeypatch.setattr(ed.vina, 'build_vina_command', build)
    monkeypatch.setattr(ed.vina, 'run_vina', run)
    result = ed.run_ensemble([str(receptor)], str(ligand), str(tmp_path/'out'))
    assert result['models_scored'] == 1
    assert result['best_pose']['vina_score_kcal_mol'] == -7.2
    assert Path(result['summary_csv']).is_file()
    assert 'cannot determine inhibition' in result['functional_limitations']
