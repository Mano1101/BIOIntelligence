"""DiffDock over NVIDIA's hosted NIM endpoint — the user's own key.

The Docking page can stage a pose and analyse its interaction chemistry, and
it can check whether AutoDock Vina is on the PATH. On a machine with no Vina
installed it cannot dock anything at all. This module docks without a local
engine and without a GPU, by asking NVIDIA's hosted DiffDock to do it.

**What the API actually requires**, read out of NVIDIA's own BioNeMo agent
toolkit rather than guessed at (``docs/NIM_DOCKING_AUDIT.md`` records the
reading):

* ``POST https://health.api.nvidia.com/v1/biology/mit/diffdock``. The local
  Docker NIM is a *different* path -- ``/molecular-docking/diffdock/generate``,
  no ``/v1/`` -- and needs a GPU, so only the hosted route is implemented;
* ``Authorization: Bearer <key>``, a key the user creates at build.nvidia.com.
  There is no unauthenticated path;
* ``protein`` is PDB text holding **ATOM records only**. Headers, water and
  HETATM must be stripped, or the request is rejected;
* ``ligand_file_type`` is ``"txt"`` for SMILES -- *not* ``"smiles"``, which is
  the mistake NVIDIA's own documentation calls out.

**No key is bundled, none is written to disk and none is compiled in.** It is
read from ``NGC_API_KEY`` (or ``NVIDIA_API_KEY``) or handed in by the caller.

**Nothing is cached.** The rest of this application caches aggressively, which
is right for public reference data and wrong here: this is the user's own
protein and the user's own ligand, and they leave this computer when the
request is made. The result is returned and labelled, not stored.

**A confidence score is not a measured affinity.** NVIDIA's documentation says
the scores "rank better within a response"; they order the poses of one run
and mean nothing between runs. Every result from here carries that in
``limitations``, because a number that looks like a binding score and is not
one is exactly the failure this project guards against.
"""
from __future__ import annotations

import os
from typing import Any, Callable

from . import core_resources as resources

#: The hosted path of each model, read out of NVIDIA's own agent toolkit.
#: The local Docker NIMs use different paths and need a GPU; none of them is
#: implemented here, and the difference is why these are spelled out rather
#: than built from the model's name.
PATHS = {
    "diffdock":    "/biology/mit/diffdock",
    "boltz2":      "/biology/mit/boltz2/predict",
    "evo2":        "/biology/arc/evo2-40b/generate",
    "genmol":      "/biology/nvidia/genmol/generate",
    "molmim":      "/biology/nvidia/molmim/generate",
    "msa_search":  "/biology/colabfold/msa-search/predict",
    "openfold2":   "/biology/openfold/openfold2/"
                   "predict-structure-from-msa-and-template",
    "openfold3":   "/biology/openfold/openfold3/predict",
    "proteinmpnn": "/biology/ipd/proteinmpnn/predict",
    "rfdiffusion": "/biology/ipd/rfdiffusion/generate",
    "rfd4":        "/biology/ipd/rfd4-proteina/generative",
}

#: Kept so the older spelling still works.
PATH = PATHS["diffdock"]

#: What the API accepts, from NVIDIA's reference. Sending more is refused by
#: the service, so it is refused here first, with a sentence that says why.
MAX_POSES = 100
MAX_TIME_DIVISIONS = 20
MAX_STEPS = 18

#: ``"smiles"`` is not a value this API takes.
LIGAND_TYPES = ("txt", "sdf", "mol2")

REFERENCE = ("NVIDIA BioNeMo agent toolkit, diffdock-nim/references/api.md "
             "(Apache-2.0). Corso et al., DiffDock, ICLR 2023. "
             "doi:10.48550/arXiv.2210.01776")


class NimError(RuntimeError):
    """The request could not be made, or the service refused it."""


def endpoint(model: str = "diffdock") -> str:
    """The URL for one model, allowlist-checked by core_resources."""
    try:
        path = PATHS[model]
    except KeyError:
        raise NimError(
            f"No hosted endpoint is recorded for {model!r}. Known: "
            + ", ".join(sorted(PATHS))) from None
    return resources.resource("nvidia_nim").base.rstrip("/") + path


def api_key(supplied: str = "") -> str:
    """The user's key, from the caller or the environment. Never from disk."""
    return (supplied
            or os.environ.get("NGC_API_KEY", "")
            or os.environ.get("NVIDIA_API_KEY", "")).strip()


def configured(supplied: str = "") -> bool:
    return bool(api_key(supplied))


def atom_records_only(pdb_text: str) -> str:
    """Strip a PDB down to what DiffDock accepts.

    Headers, water, HETATM and anything else are dropped. The service rejects
    a file that still carries them, and an empty result here is reported as
    such rather than sent and refused remotely.
    """
    kept = [line for line in str(pdb_text).splitlines()
            if line.startswith("ATOM")]
    if not kept:
        raise NimError(
            "This structure has no ATOM records, so there is no receptor to "
            "dock to. A file of only HETATM or only headers is not a protein "
            "DiffDock can read.")
    return "\n".join(kept)


def _checked(num_poses: int, time_divisions: int, steps: int) -> dict:
    if not 1 <= num_poses <= MAX_POSES:
        raise NimError(f"num_poses must be between 1 and {MAX_POSES}; "
                       f"{num_poses} was asked for.")
    if not 1 <= time_divisions <= MAX_TIME_DIVISIONS:
        raise NimError(f"time_divisions must be between 1 and "
                       f"{MAX_TIME_DIVISIONS}; {time_divisions} was asked for.")
    if not 1 <= steps <= MAX_STEPS:
        raise NimError(f"steps must be between 1 and {MAX_STEPS}; "
                       f"{steps} was asked for.")
    return {"num_poses": int(num_poses),
            "time_divisions": int(time_divisions),
            "steps": int(steps)}


def dock(protein_pdb: str, ligand: str, *, ligand_file_type: str = "txt",
         num_poses: int = 10, time_divisions: int = 20, steps: int = 18,
         key: str = "", poster: Callable[..., Any] | None = None) -> dict:
    """Dock one ligand into one receptor and return the ranked poses.

    `protein_pdb` may be a whole PDB; it is reduced to ATOM records here.
    `ligand` is SMILES text, or the contents of an SDF or MOL2 file; say which
    with `ligand_file_type` ("txt" means SMILES).

    The returned dict carries `method`, `limitations` and `reference` like
    every other result in this codebase, and `poses`, each with its rank, its
    SDF text and the confidence that ordered it.
    """
    if ligand_file_type not in LIGAND_TYPES:
        raise NimError(
            f"ligand_file_type must be one of {', '.join(LIGAND_TYPES)}. "
            f"SMILES is sent as \"txt\"; \"smiles\" is not a value this API "
            f"takes.")
    if not str(ligand).strip():
        raise NimError("No ligand was given.")
    token = api_key(key)
    if not token:
        raise NimError(
            "No NVIDIA API key. DiffDock runs on NVIDIA's machines and there "
            "is no unauthenticated route. Create a key at build.nvidia.com "
            "and paste it in, or set NGC_API_KEY. It is kept in memory for "
            "this session only and never written to disk.")

    body = {"protein": atom_records_only(protein_pdb),
            "ligand": str(ligand).strip(),
            "ligand_file_type": ligand_file_type,
            **_checked(num_poses, time_divisions, steps)}

    send = poster or resources.post_json
    payload = send(endpoint(), body, token=token)
    return read_result(payload, ligand_file_type=ligand_file_type)


def read_result(payload: Any, *, ligand_file_type: str = "txt") -> dict:
    """Turn the service's answer into a result dict, or say what it was.

    A response that is not the documented shape is reported as a changed API,
    never as "no poses found": an empty list and an unreadable answer are
    different things, and this project's rule is that the difference is said
    out loud.
    """
    if not isinstance(payload, dict):
        raise NimError("The service did not answer with a JSON object. This "
                       "is an API change, not a docking result.")
    positions = payload.get("ligand_positions")
    scores = payload.get("position_confidence")
    if positions is None or scores is None:
        raise NimError(
            "The answer carries no ligand_positions/position_confidence. "
            "This is an API change, not an empty result. The service said: "
            + str(payload.get("details") or payload.get("status")
                  or "nothing further"))
    if not isinstance(positions, list) or not isinstance(scores, list):
        raise NimError("ligand_positions and position_confidence are not "
                       "lists. This is an API change.")
    if len(positions) != len(scores):
        raise NimError(
            f"The service returned {len(positions)} poses but {len(scores)} "
            f"confidences. They are documented as parallel, so pairing them "
            f"would be a guess.")

    poses = [{"rank": i + 1, "sdf": str(sdf), "confidence": float(score)}
             for i, (sdf, score) in enumerate(zip(positions, scores))]
    return {
        "poses": poses,
        "count": len(poses),
        "status": str(payload.get("status") or ""),
        "details": str(payload.get("details") or ""),
        "ligand_file_type": ligand_file_type,
        "source": "NVIDIA hosted NIM",
        "endpoint": endpoint(),
        "method": ("DiffDock, run on NVIDIA's hosted NIM endpoint. The "
                   "receptor and ligand were sent to NVIDIA; nothing was "
                   "computed on this machine."),
        "limitations": (
            "A predicted pose, not a measured one. The confidence scores "
            "order the poses of this one run and are not comparable between "
            "runs, and none of them is a binding affinity. DiffDock docks "
            "blind: it was given no pocket, so a pose may sit anywhere on "
            "the receptor. Only ATOM records were sent, so cofactors, metals "
            "and waters that shape a real site were not present."),
        "reference": REFERENCE,
    }


def status() -> dict:
    """What this module can do right now, without making a request."""
    resource = resources.resource("nvidia_nim")
    have = configured()
    return {
        "name": resource.name,
        "endpoint": endpoint(),
        "configured": have,
        "reason": ("" if have else
                   "No NGC_API_KEY or NVIDIA_API_KEY, and no key supplied."),
        "licence": resource.licence,
        "note": ("The request leaves this computer. Offline mode must not "
                 "call this."),
    }


# ===================================================================== the
# rest of the hosted models. One function each, because each takes different
# inputs and each lies about something different if you let it.

def _send(model: str, body: dict, key: str, poster) -> dict:
    token = api_key(key)
    if not token:
        raise NimError(
            "No NVIDIA API key. These models run on NVIDIA's machines and "
            "there is no unauthenticated route. Create a key at "
            "build.nvidia.com and paste it in, or set NGC_API_KEY. It is "
            "kept in memory for this session only and never written to disk.")
    send = poster or resources.post_json
    answer = send(endpoint(model), body, token=token)
    if not isinstance(answer, dict):
        raise NimError(f"{model} did not answer with a JSON object. This is "
                       f"an API change, not a result.")
    return answer


def _result(model: str, payload: dict, *, method: str, limitations: str,
            reference: str, **extra) -> dict:
    out = {"model": model, "source": "NVIDIA hosted NIM",
           "endpoint": endpoint(model),
           "method": method + (" Run on NVIDIA's hosted endpoint; nothing was "
                               "computed on this machine."),
           "limitations": limitations, "reference": reference}
    out.update(extra)
    return out


def _need(payload: dict, field: str, model: str):
    """Read a documented field, or say the API changed. Never guess."""
    if field not in payload:
        raise NimError(
            f"{model}'s answer carries no {field!r}. This is an API change, "
            f"not an empty result. The service said: "
            + str(payload.get("detail") or payload.get("message")
                  or payload.get("status") or "nothing further"))
    return payload[field]


# ------------------------------------------------------------------ Boltz-2

def boltz2(polymers, *, ligands=None, recycling_steps: int = 3,
           sampling_steps: int = 50, diffusion_samples: int = 1,
           key: str = "", poster=None) -> dict:
    """Predict a complex structure, and an affinity when a ligand is given.

    `polymers` is a list of dicts, each with `id`, `molecule_type`
    ("protein" | "dna" | "rna") and `sequence`.
    """
    if not polymers:
        raise NimError("Boltz-2 needs at least one polymer chain.")
    if not 1 <= len(polymers) <= 12:
        raise NimError(f"Boltz-2 takes 1 to 12 polymer chains; "
                       f"{len(polymers)} were given.")
    if not 1 <= recycling_steps <= 10:
        raise NimError("recycling_steps must be between 1 and 10.")
    if not 10 <= sampling_steps <= 1000:
        raise NimError("sampling_steps must be between 10 and 1000.")
    if not 1 <= diffusion_samples <= 25:
        raise NimError("diffusion_samples must be between 1 and 25.")
    body = {"polymers": list(polymers), "ligands": list(ligands or []),
            "recycling_steps": int(recycling_steps),
            "sampling_steps": int(sampling_steps),
            "diffusion_samples": int(diffusion_samples)}
    payload = _send("boltz2", body, key, poster)
    return _result(
        "boltz2", payload,
        structures=_need(payload, "structures", "boltz2"),
        confidence=payload.get("confidence_scores"),
        method="Boltz-2 co-folding of the chains and ligands given.",
        limitations=(
            "A predicted structure, not an experimental one, and a predicted "
            "affinity is not a measurement. Confidence is the model's own and "
            "is not an error bar. Nothing here was validated against a "
            "crystal structure or an assay."),
        reference=("Wohlwend et al., Boltz-1/Boltz-2. "
                   "doi:10.1101/2024.11.19.624167"))


# -------------------------------------------------------------------- Evo 2

def evo2(sequence: str, *, num_tokens: int = 100, temperature: float = 0.7,
         top_k: int = 3, top_p: float = 0.0, key: str = "",
         poster=None) -> dict:
    """Continue a DNA sequence with Evo 2."""
    seq = str(sequence).strip().upper()
    if not seq:
        raise NimError("Evo 2 needs a DNA sequence to continue.")
    bad = set(seq) - set("ACGTN")
    if bad:
        raise NimError(f"Evo 2 takes DNA. These are not DNA letters: "
                       f"{', '.join(sorted(bad))}")
    if num_tokens < 1:
        raise NimError("num_tokens must be at least 1.")
    if not 0 <= top_k <= 6:
        raise NimError("top_k must be between 0 and 6; 0 considers all.")
    if not 0.0 <= top_p <= 1.0:
        raise NimError("top_p must be between 0.0 and 1.0.")
    body = {"sequence": seq, "num_tokens": int(num_tokens),
            "temperature": float(temperature), "top_k": int(top_k),
            "top_p": float(top_p)}
    payload = _send("evo2", body, key, poster)
    return _result(
        "evo2", payload,
        generated=_need(payload, "generated_sequence", "evo2"),
        method="Evo 2 (40B) continuing the prompt sequence.",
        limitations=(
            "Generated DNA, not observed DNA. It resembles sequences the "
            "model was trained on; it is not evidence that any organism "
            "carries it, and nothing here checks that it folds, expresses or "
            "is safe to synthesise."),
        reference=("Brixi et al., Evo 2. "
                   "doi:10.1101/2025.02.18.638918"))


# ------------------------------------------------------------------- GenMol

def genmol(safe_smiles: str, *, num_molecules: int = 30,
           temperature: float = 1.0, noise: float = 1.0, step_size: int = 1,
           scoring: str = "QED", unique: bool = False, key: str = "",
           poster=None) -> dict:
    """Generate molecules from a SAFE string with masked fragments."""
    if not str(safe_smiles).strip():
        raise NimError("GenMol needs a SAFE string to work from.")
    if not 1 <= num_molecules <= 1000:
        raise NimError("num_molecules must be between 1 and 1000.")
    if scoring not in ("QED", "LogP"):
        raise NimError('scoring must be "QED" or "LogP".')
    if not 1 <= step_size <= 10:
        raise NimError("step_size must be between 1 and 10.")
    # temperature and noise go as STRINGS. This is an API quirk NVIDIA's own
    # reference calls out; sending numbers is refused by the service.
    body = {"smiles": str(safe_smiles).strip(),
            "num_molecules": int(num_molecules),
            "temperature": str(temperature), "noise": str(noise),
            "step_size": int(step_size), "scoring": scoring,
            "unique": bool(unique)}
    payload = _send("genmol", body, key, poster)
    return _result(
        "genmol", payload,
        molecules=_need(payload, "molecules", "genmol"),
        method=f"GenMol generation scored by {scoring}.",
        limitations=(
            "Generated structures. The count returned is usually lower than "
            "asked for, because invalid molecules are filtered after "
            "generation. A QED or LogP score is a computed property of the "
            "drawn structure, not a measured one, and says nothing about "
            "whether the molecule can be made or is active."),
        reference="Lee et al., GenMol. doi:10.48550/arXiv.2501.06158")


# ------------------------------------------------------------------- MolMIM

def molmim(smiles: str, *, num_molecules: int = 30, algorithm: str = "CMA-ES",
           iterations: int = 10, key: str = "", poster=None) -> dict:
    """Optimise around a seed molecule in MolMIM's latent space."""
    if not str(smiles).strip():
        raise NimError("MolMIM needs a seed SMILES.")
    body = {"smi": str(smiles).strip(), "num_molecules": int(num_molecules),
            "algorithm": algorithm, "iterations": int(iterations)}
    payload = _send("molmim", body, key, poster)
    return _result(
        "molmim", payload,
        molecules=_need(payload, "molecules", "molmim"),
        method=f"MolMIM latent-space optimisation ({algorithm}).",
        limitations=(
            "Generated structures, optimised against a computed objective. "
            "Nothing here measures activity, synthesisability or toxicity."),
        reference="Reidenbach et al., MolMIM. doi:10.48550/arXiv.2208.09016")


# --------------------------------------------------------------- MSA search

MSA_DATABASES = ("Uniref30_2302", "colabfold_envdb_202108", "all")


def msa_search(sequence: str, *, databases=("all",),
               search_type: str = "colabfold", e_value: float = 0.0001,
               max_msa_sequences: int = 500, key: str = "",
               poster=None) -> dict:
    """Build a multiple sequence alignment for one protein sequence."""
    seq = str(sequence).strip().upper()
    if not 1 <= len(seq) <= 4096:
        raise NimError("The sequence must be 1 to 4096 residues.")
    bad = set(seq) - set("ARNDCQEGHILKMFPSTWYVX")
    if bad:
        raise NimError("These are not amino-acid letters: "
                       + ", ".join(sorted(bad)))
    # The database names are case-sensitive; a lowercased name is simply not
    # found, and the service does not say which one was wrong.
    unknown = [d for d in databases if d not in MSA_DATABASES]
    if unknown:
        raise NimError(
            f"Unknown database name(s): {', '.join(unknown)}. These names are "
            f"case-sensitive. Known: {', '.join(MSA_DATABASES)}")
    if not 1 <= max_msa_sequences <= 500:
        raise NimError("max_msa_sequences must be between 1 and 500.")
    body = {"sequence": seq, "databases": list(databases),
            "search_type": search_type, "e_value": float(e_value),
            "max_msa_sequences": int(max_msa_sequences),
            "output_alignment_formats": ["a3m"]}
    payload = _send("msa_search", body, key, poster)
    return _result(
        "msa_search", payload,
        alignments=_need(payload, "alignments", "msa_search"),
        method=f"ColabFold MSA search ({search_type}) over "
               f"{', '.join(databases)}.",
        limitations=(
            "An alignment of what the searched databases hold. A shallow "
            "alignment usually means the databases are thin for this family, "
            "not that the protein has no relatives."),
        reference=("Mirdita et al., ColabFold. Nat Methods 19:679-682 (2022). "
                   "doi:10.1038/s41592-022-01488-1"))


# ---------------------------------------------------------------- OpenFold3

def openfold3(molecules, *, output_format: str = "cif", input_id: str = "",
              key: str = "", poster=None) -> dict:
    """Predict a biomolecular complex from its chains.

    `molecules` is a list of dicts: `type` is "protein", "rna", "dna" or
    "ligand"; a polymer carries `sequence`, a ligand carries `smiles` or
    `ccd_codes`.
    """
    if not 1 <= len(molecules or []) <= 32:
        raise NimError("OpenFold3 takes 1 to 32 molecules.")
    if output_format not in ("cif", "pdb"):
        raise NimError('output_format must be "cif" or "pdb".')
    for m in molecules:
        kind = m.get("type")
        if kind not in ("protein", "rna", "dna", "ligand"):
            raise NimError(f"Unknown molecule type {kind!r}. Use protein, "
                           f"rna, dna or ligand.")
        if kind == "ligand":
            if not (m.get("smiles") or m.get("ccd_codes")):
                raise NimError("A ligand needs smiles or ccd_codes.")
            if m.get("smiles") and m.get("ccd_codes"):
                raise NimError("smiles and ccd_codes are mutually exclusive.")
        elif not m.get("sequence"):
            raise NimError(f"A {kind} chain needs a sequence.")
    body = {"molecules": list(molecules), "output_format": output_format}
    if input_id:
        body["input_id"] = str(input_id)[:128]
    payload = _send("openfold3", body, key, poster)
    return _result(
        "openfold3", payload,
        structures=_need(payload, "structures", "openfold3"),
        output_format=output_format,
        method="OpenFold3 complex structure prediction.",
        limitations=(
            "A prediction. Confidence is the model's own and is not an error "
            "bar; a confident wrong answer is possible, and nothing here "
            "compares the result with an experimental structure."),
        reference=("Ahdritz et al., OpenFold. Nat Methods 21:1514-1524 "
                   "(2024). doi:10.1038/s41592-024-02272-z"))


# -------------------------------------------------------------- ProteinMPNN

def proteinmpnn(input_pdb: str, *, chains=None, num_seq_per_target: int = 1,
                sampling_temp=(0.1,), ca_only: bool = False,
                use_soluble_model: bool = False, key: str = "",
                poster=None) -> dict:
    """Design sequences for a backbone (inverse folding)."""
    if not str(input_pdb).strip():
        raise NimError("ProteinMPNN needs a PDB structure to design for.")
    if not 1 <= num_seq_per_target <= 100:
        raise NimError("num_seq_per_target must be between 1 and 100.")
    for t in sampling_temp:
        if not 0.0 <= float(t) <= 1.0:
            raise NimError("sampling_temp values must be between 0.0 and "
                           "1.0; 0.1 to 0.3 is what NVIDIA recommends.")
    body = {"input_pdb": str(input_pdb),
            "num_seq_per_target": int(num_seq_per_target),
            "sampling_temp": [float(t) for t in sampling_temp],
            "ca_only": bool(ca_only),
            "use_soluble_model": bool(use_soluble_model)}
    if chains:
        body["input_pdb_chains"] = list(chains)
    payload = _send("proteinmpnn", body, key, poster)
    return _result(
        "proteinmpnn", payload,
        designs=_need(payload, "mfasta", "proteinmpnn"),
        method="ProteinMPNN inverse folding for the given backbone.",
        limitations=(
            "Designed sequences, not tested ones. The model's score is a "
            "likelihood under its own training, not a measure of folding, "
            "expression, solubility or function. Nothing here was expressed."),
        reference=("Dauparas et al., Science 378:49-56 (2022). "
                   "doi:10.1126/science.add2187"))


# -------------------------------------------------------------- RFdiffusion

def rfdiffusion(contigs: str, *, input_pdb: str = "",
                hotspot_res=None, diffusion_steps: int = 50,
                key: str = "", poster=None) -> dict:
    """Generate a protein backbone to a contig specification."""
    if not str(contigs).strip():
        raise NimError("RFdiffusion needs a contigs specification.")
    if not 1 <= diffusion_steps <= 50:
        raise NimError("diffusion_steps must be between 1 and 50.")
    # The hosted endpoint returns 422 when no structure is sent, even for a
    # de novo design that has nothing to start from; a single ATOM record is
    # what NVIDIA's own reference passes in that case.
    pdb = str(input_pdb).strip() or (
        "ATOM      1  CA  GLY A   1       0.000   0.000   0.000  "
        "1.00  0.00           C")
    body = {"contigs": str(contigs).strip(), "input_pdb": pdb,
            "diffusion_steps": int(diffusion_steps)}
    if hotspot_res:
        body["hotspot_res"] = list(hotspot_res)
    payload = _send("rfdiffusion", body, key, poster)
    return _result(
        "rfdiffusion", payload,
        backbone=_need(payload, "output_pdb", "rfdiffusion"),
        method="RFdiffusion backbone generation.",
        limitations=(
            "A generated backbone with no sequence. It has not been designed "
            "for, folded, expressed or tested, and a generated backbone is "
            "not evidence that a protein with this shape can exist."),
        reference=("Watson et al., Nature 620:1089-1100 (2023). "
                   "doi:10.1038/s41586-023-06415-8"))


#: Every model this module can reach, for the interface to list.
MODELS = {
    "diffdock":    "Dock a ligand into a receptor (blind docking)",
    "boltz2":      "Co-fold a complex, and predict affinity for a ligand",
    "evo2":        "Continue a DNA sequence",
    "genmol":      "Generate molecules from a SAFE string",
    "molmim":      "Optimise around a seed molecule",
    "msa_search":  "Build a multiple sequence alignment",
    "openfold3":   "Predict a biomolecular complex structure",
    "proteinmpnn": "Design sequences for a backbone",
    "rfdiffusion": "Generate a protein backbone",
}
