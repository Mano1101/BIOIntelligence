
from pathlib import Path
import json
from biointel import core_ensemble_docking as ed


def _atom(serial, name, resname, chain, resi, x, y, z, element="C", rec="ATOM"):
    return (f"{rec:<6}{serial:5d} {name:4s} {resname:>3s} {chain:1s}{resi:4d}    "
            f"{x:8.3f}{y:8.3f}{z:8.3f}{1.00:6.2f}{20.00:6.2f}          {element:>2s}  \n")


def _protein(path, shift=0.0):
    lines=[]; serial=1
    for resi, x in [(1,0.0),(2,3.0),(3,6.0),(4,9.0)]:
        for name, dx, el in [("CA",0.0,"C"),("N",-0.4,"N"),("O",0.4,"O")]:
            lines.append(_atom(serial,name,"ALA","A",resi,x+dx+shift,0.0,0.0,el)); serial+=1
    path.write_text("".join(lines)+"TER\nEND\n", encoding="utf-8")
    return path


def _ligand(path):
    path.write_text(
        "MODEL        1\n"
        "HETATM    1 C1   LIG L   1       0.000   2.000   0.000  1.00  0.00     0.000 C\n"
        "HETATM    2 O1   LIG L   1       0.000   2.800   0.000  1.00  0.00     0.000 OA\n"
        "HETATM    3 N1   LIG L   1       1.000   2.000   0.000  1.00  0.00     0.000 N\n"
        "ENDMDL\n", encoding="utf-8")
    return path


def test_align_ensemble_creates_multimodel_overlay(tmp_path):
    a=_protein(tmp_path/"a.pdb",0)
    b=_protein(tmp_path/"b.pdb",5)
    result=ed.align_ensemble([str(a),str(b)],str(tmp_path/"out"))
    text=Path(result["multi_model_pdb"]).read_text(encoding="utf-8")
    assert text.count("MODEL") == 2
    assert result["matched_ca_atoms"] == 4
    assert Path(result["alignment_csv"]).is_file()


def test_interaction_fingerprint_and_heatmap(tmp_path):
    receptor=_protein(tmp_path/"protein.pdb")
    ligand=_ligand(tmp_path/"pose.pdbqt")
    result=ed.interaction_fingerprint(str(receptor),str(ligand),str(tmp_path/"out"))
    assert result["counts"]["contacts"] > 0
    assert Path(result["csv"]).is_file()
    hm=ed.write_interaction_heatmap_html({"modelA":result["interactions"]},str(tmp_path/"heat.html"))
    assert "Residue" in Path(hm).read_text(encoding="utf-8")


def test_functional_report_is_cautious():
    report=ed.build_functional_impact_report(
        [{"vina_score_kcal_mol":-8.1}],
        {"counts":{"contacts":2}},
        {"active_site_contacts":2,"allosteric_site_contacts":0})
    assert "Possible active-site occupancy" in report["hypotheses"][0]["hypothesis"]
    assert "do not establish" in report["interpretation"]


def test_split_pose_models(tmp_path):
    pose=tmp_path/"poses.pdbqt"
    pose.write_text("MODEL 1\nATOM      1  C1  LIG L   1       0.000   0.000   0.000  1.00  0.00     0.000 C\nENDMDL\nMODEL 2\nATOM      1  C1  LIG L   1       1.000   0.000   0.000  1.00  0.00     0.000 C\nENDMDL\n", encoding="utf-8")
    out=ed.split_vina_pose_models(str(pose),str(tmp_path/"split"))
    assert len(out)==2
    assert "1.000" in Path(out[1]).read_text(encoding="utf-8")


def test_pose_comparison_writes_csv(tmp_path):
    a=_ligand(tmp_path/"a.pdbqt")
    b=tmp_path/"b.pdbqt"
    b.write_text(a.read_text(encoding="utf-8").replace("2.000","3.000").replace("2.800","3.800"), encoding="utf-8")
    result=ed.compare_ligand_poses([str(a),str(b)],str(tmp_path/"out"))
    assert result["rows"][1]["rmsd_A"] is not None
    assert Path(result["csv"]).is_file()
