import json
from pathlib import Path
import pytest

from biointel.core_reaction_discovery import (
    formula_atom_counts, check_reaction_balance, search_formula, search_rhea_by_chebi
)
from biointel import core_gene_impact


def test_formula_parser_simple_and_parentheses():
    assert formula_atom_counts("C6H12O6") == {"C":6,"H":12,"O":6}
    assert formula_atom_counts("Ca(OH)2") == {"Ca":1,"O":2,"H":2}


def test_formula_parser_rejects_invalid():
    with pytest.raises(ValueError):
        formula_atom_counts("C6H12O6??")


def test_reaction_balance_water():
    result=check_reaction_balance([("H2",2),("O2",1)],[("H2O",2)])
    assert result["balanced"] is True


def test_reaction_imbalance():
    result=check_reaction_balance([("H2",1),("O2",1)],[("H2O",1)])
    assert result["balanced"] is False
    assert result["atom_delta_products_minus_reactants"]["O"] == -1


def test_balance_rejects_zero_coeff():
    with pytest.raises(ValueError):
        check_reaction_balance([("H2",0)],[("H2",1)])


def test_formula_search_validates_input():
    with pytest.raises(ValueError):
        search_formula("not-a-formula")


def test_rhea_validates_chebi():
    with pytest.raises(ValueError):
        search_rhea_by_chebi("water")


def test_gene_requires_symbol():
    with pytest.raises(ValueError):
        core_gene_impact.analyse_single_gene(" ")


def test_gene_single_input_no_enrichment_p_value(tmp_path, monkeypatch):
    # Create a minimal pathway store with a single membership.
    from biointel.core_pathway_db import PathwayStore
    db=tmp_path/"p.sqlite"
    with PathwayStore(str(db)) as store:
        store.record_source("fixture", version="1", url="https://example.org",
                            licence="CC0", note="test")
        store.add_pathways("fixture",[{"pid":"P1","name":"Test pathway","species":"Homo sapiens","url":"https://example.org/P1"}])
        store.add_memberships("fixture",[{"pid":"P1","gene":"TP53","id_type":"symbol","evidence":"fixture"}])
        store.commit()
    monkeypatch.setattr(core_gene_impact.services,"string_map_ids",
                        lambda genes,species=9606:[{"stringId":"9606.fake","preferredName":"TP53"}])
    class Resp:
        text="stringId_A\tstringId_B\tpreferredName_A\tpreferredName_B\tscore\tescore\tdscore\tascore\ttscore\n9606.fake\t9606.p\tTP53\tMDM2\t0.9\t0.7\t0.2\t0.1\t0.3\n"
        def raise_for_status(self): pass
    import requests
    monkeypatch.setattr(requests,"get",lambda *a,**k:Resp())
    out=core_gene_impact.analyse_single_gene("TP53",9606,str(db),None,400,5)
    assert len(out["pathways"])==1
    assert out["interactions"][0]["partner"]=="MDM2"
    assert "p_value" not in json.dumps(out).lower()


def test_export_json(tmp_path):
    from biointel.core_reaction_discovery import export_json
    p=export_json({"ok":True},str(tmp_path/"x.json"))
    assert json.loads(Path(p).read_text(encoding="utf-8"))=={"ok":True}


def test_source_catalog_has_licence_and_api_for_every_record():
    from biointel.core_data_catalog import get_catalog
    rows=get_catalog()
    assert len(rows) >= 15
    assert all(r["name"] and r["api"] and r["licence"] for r in rows)


def test_cli_help_runs():
    from biointel.research_cli import main
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
