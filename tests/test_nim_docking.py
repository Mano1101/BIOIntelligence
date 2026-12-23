"""Hosted DiffDock: what is sent, what is read back, and what is refused.

No network. Every response comes from an injected poster, which is what makes
a changed API, a mismatched pair of lists and a missing key testable at all.

The facts asserted here were read out of NVIDIA's own agent toolkit, not
guessed: docs/NIM_DOCKING_AUDIT.md records the reading.
"""
import pytest

from biointel import core_nim as nim
from biointel import core_resources as resources


PROTEIN = "\n".join([
    "HEADER    A HEADER LINE",
    "ATOM      1  N   MET A   1      11.104  13.207  10.000  1.00 20.00           N",
    "ATOM      2  CA  MET A   1      12.104  13.207  10.000  1.00 20.00           C",
    "HETATM 2001  O   HOH A 301      20.000  20.000  20.000  1.00 30.00           O",
    "END",
])
ASPIRIN = "CC(=O)OC1=CC=CC=C1C(=O)O"


def answer(poses=2):
    return {"status": "success", "details": "ok",
            "ligand_positions": [f"POSE{i}\n$$$$" for i in range(poses)],
            "position_confidence": [-0.5 - i for i in range(poses)]}


class Recorder:
    def __init__(self, payload=None):
        self.payload = payload if payload is not None else answer()
        self.url = None
        self.body = None
        self.token = None

    def __call__(self, url, body, *, token="", **kw):
        self.url, self.body, self.token = url, body, token
        return self.payload


# ---------------------------------------------------------------- the host

def test_the_endpoint_is_on_the_allowlist():
    assert "health.api.nvidia.com" in resources.ALLOWED_HOSTS


def test_a_lookalike_host_is_not():
    """An exact match, never a suffix test."""
    for lookalike in ("health.api.nvidia.com.evil.com",
                      "nothealth.api.nvidia.com", "api.nvidia.com"):
        assert lookalike not in resources.ALLOWED_HOSTS


def test_the_hosted_path_is_used_not_the_local_one():
    """The local Docker NIM is a different path and needs a GPU."""
    assert nim.endpoint().endswith("/v1/biology/mit/diffdock")
    assert "molecular-docking" not in nim.endpoint()
    assert nim.endpoint().startswith("https://")


# ------------------------------------------------------------- what is sent

def test_only_atom_records_are_sent():
    sent = Recorder()
    nim.dock(PROTEIN, ASPIRIN, key="k", poster=sent)
    protein = sent.body["protein"]
    assert "HETATM" not in protein and "HEADER" not in protein
    assert protein.count("ATOM") == 2


def test_a_structure_with_no_atom_records_is_refused_before_sending():
    sent = Recorder()
    with pytest.raises(nim.NimError, match="no ATOM records"):
        nim.dock("HETATM 1  O   HOH A 1", ASPIRIN, key="k", poster=sent)
    assert sent.url is None, "nothing should have been sent"


def test_smiles_goes_as_txt_not_smiles():
    """NVIDIA's own documentation calls this out as the common mistake."""
    sent = Recorder()
    nim.dock(PROTEIN, ASPIRIN, key="k", poster=sent)
    assert sent.body["ligand_file_type"] == "txt"
    with pytest.raises(nim.NimError, match='"smiles" is not a value'):
        nim.dock(PROTEIN, ASPIRIN, ligand_file_type="smiles", key="k",
                 poster=Recorder())


def test_the_key_is_sent_as_a_bearer_token_and_is_not_in_the_body():
    sent = Recorder()
    nim.dock(PROTEIN, ASPIRIN, key="secret-key", poster=sent)
    assert sent.token == "secret-key"
    assert "secret-key" not in str(sent.body)


def test_without_a_key_nothing_is_sent_and_the_reason_says_why(monkeypatch):
    monkeypatch.delenv("NGC_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    sent = Recorder()
    with pytest.raises(nim.NimError, match="build.nvidia.com"):
        nim.dock(PROTEIN, ASPIRIN, poster=sent)
    assert sent.url is None


def test_the_key_is_read_from_either_environment_variable(monkeypatch):
    monkeypatch.delenv("NGC_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "from-env")
    assert nim.api_key() == "from-env"
    monkeypatch.setenv("NGC_API_KEY", "preferred")
    assert nim.api_key() == "preferred"
    assert nim.api_key("explicit") == "explicit"


@pytest.mark.parametrize("field,value", [
    ("num_poses", 101), ("num_poses", 0),
    ("time_divisions", 21), ("steps", 19),
])
def test_values_the_service_would_refuse_are_refused_here_first(field, value):
    sent = Recorder()
    with pytest.raises(nim.NimError, match=field):
        nim.dock(PROTEIN, ASPIRIN, key="k", poster=sent, **{field: value})
    assert sent.url is None


# --------------------------------------------------------- what is read back

def test_poses_come_back_ranked_with_their_confidences():
    result = nim.dock(PROTEIN, ASPIRIN, key="k", poster=Recorder(answer(3)))
    assert result["count"] == 3
    assert [p["rank"] for p in result["poses"]] == [1, 2, 3]
    assert result["poses"][0]["sdf"].startswith("POSE0")
    assert result["poses"][0]["confidence"] == -0.5


def test_every_result_carries_method_limitations_and_reference():
    result = nim.dock(PROTEIN, ASPIRIN, key="k", poster=Recorder())
    for key in ("method", "limitations", "reference"):
        assert result[key].strip(), f"{key} is empty"


def test_the_result_says_the_score_is_not_an_affinity():
    """A number that looks like a binding score and is not one is the
    failure this project guards against."""
    result = nim.dock(PROTEIN, ASPIRIN, key="k", poster=Recorder())
    limits = result["limitations"].lower()
    assert "not comparable between" in limits
    assert "affinity" in limits
    assert "blind" in limits


def test_the_result_says_the_work_happened_elsewhere():
    result = nim.dock(PROTEIN, ASPIRIN, key="k", poster=Recorder())
    assert "nothing was computed on this machine" in result["method"].lower()
    assert result["source"] == "NVIDIA hosted NIM"


# ------------------------------------------------- an API that changed shape

def test_a_missing_list_is_an_api_change_not_an_empty_result():
    bad = {"status": "success", "details": "nothing to report"}
    with pytest.raises(nim.NimError, match="API change"):
        nim.read_result(bad)


def test_an_empty_list_is_an_empty_result_not_an_error():
    """Zero poses is an answer. It must not be reported as a failure."""
    result = nim.read_result({"status": "success",
                              "ligand_positions": [], "position_confidence": []})
    assert result["count"] == 0
    assert result["poses"] == []


def test_lists_of_different_lengths_are_refused_rather_than_paired():
    bad = {"ligand_positions": ["a", "b"], "position_confidence": [-1.0]}
    with pytest.raises(nim.NimError, match="parallel"):
        nim.read_result(bad)


def test_an_answer_that_is_not_an_object_is_named_as_such():
    with pytest.raises(nim.NimError, match="API change"):
        nim.read_result(["not", "an", "object"])


# ---------------------------------------------------------------- readiness

def test_status_reports_without_making_a_request(monkeypatch):
    monkeypatch.delenv("NGC_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    report = nim.status()
    assert report["configured"] is False
    assert report["reason"]
    assert "leaves this computer" in report["note"]


# ===================================================================== the
# other eight hosted models. Same rules: no network, injected poster, and the
# quirk each one has is asserted because each was read out of NVIDIA's
# reference rather than guessed.

class Catch:
    def __init__(self, payload):
        self.payload, self.url, self.body = payload, None, None

    def __call__(self, url, body, *, token="", **kw):
        self.url, self.body = url, body
        return self.payload


def test_every_model_has_its_own_hosted_endpoint():
    seen = {nim.endpoint(m) for m in nim.PATHS}
    assert len(seen) == len(nim.PATHS), "two models share one URL"
    for url in seen:
        assert url.startswith("https://health.api.nvidia.com/v1/biology/")


def test_an_unknown_model_is_named_rather_than_guessed_at():
    with pytest.raises(nim.NimError, match="No hosted endpoint"):
        nim.endpoint("alphafold9")


def test_genmol_sends_temperature_and_noise_as_strings():
    """An API quirk NVIDIA's own reference calls out: numbers are refused."""
    sent = Catch({"status": "success", "molecules": [{"smiles": "CCO"}]})
    nim.genmol("C1=CC=CC=C1[*{1-5}]", temperature=1.2, noise=0.5,
               key="k", poster=sent)
    assert sent.body["temperature"] == "1.2"
    assert sent.body["noise"] == "0.5"
    assert isinstance(sent.body["num_molecules"], int)


def test_msa_database_names_are_case_sensitive_and_said_so():
    with pytest.raises(nim.NimError, match="case-sensitive"):
        nim.msa_search("MKV", databases=("uniref30_2302",), key="k",
                       poster=Catch({}))


def test_evo2_refuses_letters_that_are_not_dna():
    with pytest.raises(nim.NimError, match="not DNA letters"):
        nim.evo2("ACGTX", key="k", poster=Catch({}))


def test_evo2_top_k_is_bounded_as_the_service_bounds_it():
    with pytest.raises(nim.NimError, match="top_k"):
        nim.evo2("ACGT", top_k=7, key="k", poster=Catch({}))


def test_openfold3_refuses_a_ligand_with_both_smiles_and_ccd():
    with pytest.raises(nim.NimError, match="mutually exclusive"):
        nim.openfold3([{"type": "ligand", "smiles": "CCO", "ccd_codes": "ATP"}],
                      key="k", poster=Catch({}))


def test_openfold3_refuses_a_polymer_with_no_sequence():
    with pytest.raises(nim.NimError, match="needs a sequence"):
        nim.openfold3([{"type": "protein"}], key="k", poster=Catch({}))


def test_rfdiffusion_sends_a_structure_even_for_a_de_novo_design():
    """The hosted endpoint answers 422 when input_pdb is missing, even when
    there is nothing to start from."""
    sent = Catch({"output_pdb": "ATOM ..."})
    nim.rfdiffusion("50-50", key="k", poster=sent)
    assert sent.body["input_pdb"].startswith("ATOM")


def test_proteinmpnn_sampling_temperature_is_bounded():
    with pytest.raises(nim.NimError, match="sampling_temp"):
        nim.proteinmpnn("ATOM ...", sampling_temp=(1.5,), key="k",
                        poster=Catch({}))


def test_boltz2_chain_count_is_bounded():
    with pytest.raises(nim.NimError, match="1 to 12"):
        nim.boltz2([{"id": "A"}] * 13, key="k", poster=Catch({}))


@pytest.mark.parametrize("call,payload", [
    (lambda p: nim.evo2("ACGT", key="k", poster=p), {"nothing": 1}),
    (lambda p: nim.genmol("C[*{1-2}]", key="k", poster=p), {"status": "ok"}),
    (lambda p: nim.msa_search("MKV", key="k", poster=p), {"status": "ok"}),
    (lambda p: nim.proteinmpnn("ATOM", key="k", poster=p), {"status": "ok"}),
    (lambda p: nim.rfdiffusion("50", key="k", poster=p), {"status": "ok"}),
    (lambda p: nim.openfold3([{"type": "protein", "sequence": "MKV"}],
                             key="k", poster=p), {"status": "ok"}),
])
def test_a_missing_documented_field_is_an_api_change_not_an_empty_answer(
        call, payload):
    with pytest.raises(nim.NimError, match="API change"):
        call(Catch(payload))


@pytest.mark.parametrize("call,payload", [
    (lambda p: nim.evo2("ACGT", key="k", poster=p),
     {"generated_sequence": "ACGTACGT"}),
    (lambda p: nim.genmol("C[*{1-2}]", key="k", poster=p),
     {"molecules": [{"smiles": "CCO"}]}),
    (lambda p: nim.msa_search("MKV", key="k", poster=p),
     {"alignments": {"a3m": ">x\nMKV"}}),
    (lambda p: nim.proteinmpnn("ATOM", key="k", poster=p),
     {"mfasta": ">d\nMKV"}),
    (lambda p: nim.rfdiffusion("50", key="k", poster=p),
     {"output_pdb": "ATOM"}),
    (lambda p: nim.boltz2([{"id": "A", "molecule_type": "protein",
                            "sequence": "MKV"}], key="k", poster=p),
     {"structures": [{"format": "mmcif"}]}),
])
def test_every_model_returns_method_limitations_and_reference(call, payload):
    result = call(Catch(payload))
    for field in ("method", "limitations", "reference"):
        assert result[field].strip(), f"{field} is empty for {result['model']}"
    assert "nothing was computed on this machine" in result["method"].lower()


def test_no_model_can_be_called_without_a_key(monkeypatch):
    monkeypatch.delenv("NGC_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    sent = Catch({})
    for call in (lambda: nim.evo2("ACGT", poster=sent),
                 lambda: nim.genmol("C[*{1-2}]", poster=sent),
                 lambda: nim.msa_search("MKV", poster=sent),
                 lambda: nim.rfdiffusion("50", poster=sent)):
        with pytest.raises(nim.NimError, match="build.nvidia.com"):
            call()
    assert sent.url is None, "something was sent without a key"


# ===================================================================== the
# interface. Nine models, each on the page that owns its subject, and none
# of them on a page of its own.

def test_every_model_the_client_can_reach_is_reachable_in_the_interface(qapp):
    """A model in the client and on no page is a feature nobody can use."""
    from biointel import shell as sm
    from biointel.mod_nim_panel import NimPanel

    window = sm.Shell()
    on_screen = set()
    for index in range(len(sm.NAV_ITEMS)):
        frame = window.frame(index)
        if frame is None:
            continue
        on_screen |= {p.model for p in frame.findChildren(NimPanel)}
    on_screen.add("diffdock")           # its own tab on Molecular Docking
    missing = sorted(set(nim.MODELS) - on_screen)
    assert not missing, f"in the client but on no page: {missing}"


def test_the_models_did_not_grow_the_navigation(qapp):
    """New capability goes where its subject already lives."""
    from biointel import shell as sm
    assert not any("NVIDIA" in name or "NIM" in name for name in sm.NAV_ITEMS)


def test_every_panel_says_the_work_happens_elsewhere(qapp):
    from PySide6.QtWidgets import QLabel
    from biointel.mod_nim_panel import NimPanel, SPECS
    for model in SPECS:
        panel = NimPanel(model)
        words = " ".join(l.text() for l in panel.findChildren(QLabel)).lower()
        assert "nvidia's machines" in words, model
        assert "never written to disk" in words, model


def test_a_panel_is_described_for_every_model_but_diffdock():
    """DiffDock has its own tab on the Docking page, beside Vina."""
    from biointel.mod_nim_panel import SPECS
    assert set(SPECS) == set(nim.MODELS) - {"diffdock"}


def test_an_undescribed_model_is_refused_rather_than_drawn_empty(qapp):
    from biointel.mod_nim_panel import NimPanel
    with pytest.raises(KeyError, match="No panel is described"):
        NimPanel("alphafold9")
