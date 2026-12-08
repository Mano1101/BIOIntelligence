"""Staged-precision docking: screen everything cheaply, refine the survivors.

The question this answers is the one usually asked as "SP or XP" -- the two
Glide precision modes. Glide is commercial software from Schrodinger and
cannot be bundled here or reimplemented from its papers, so this module does
not provide SP or XP. What it provides is the practice those modes exist to
support, on the docking engine this application already has.

That practice is a funnel. Dock everything with settings tuned for speed,
keep the best fraction, then re-dock only those with settings tuned for
accuracy. It is worth doing because the expensive settings cost far more per
ligand than the cheap ones, and because most of a library is not worth the
expensive pass.

The reason to measure rather than assume
----------------------------------------
A funnel only works if the cheap stage's ranking is related to the expensive
stage's. Where it is not, the funnel throws away the answer before the
accurate stage ever sees it, and nothing in the final report would show it:
the surviving poses still get careful scores and still look convincing.

So every run reports what the funnel cost, not just what it produced:

* how the ranking moved between the stages (Spearman's rho),
* how many of the final best ligands the screen would have discarded at the
  cut that was used,
* and, when the user asks for it, the same ligands docked at full settings
  with no screen at all, so the funnel can be checked against the thing it is
  an approximation of.

Published context for the comparison
------------------------------------
Glide's three modes are a funnel rather than alternatives: HTVS at roughly 2
seconds a compound, SP at roughly 10, XP at roughly 2 minutes, with XP using
anchor-and-grow sampling and a different scoring function (Schrodinger,
"Docking and scoring"). XP reports roughly an order of magnitude better
enrichment than SP (Friesner et al. 2006, doi:10.1021/jm051256o), a comparison
internal to Glide. On pose accuracy the gap is much smaller: Schrodinger's 2024
benchmark over 765 self-docking cases gives SP 82.3% within 2 A at 27 s per
ligand and XP 84.1% at 158 s. The expensive mode buys enrichment, not pose
accuracy, and it buys it at several times the cost. That is what this module
is built around, and why it reports enrichment behaviour rather than claiming
an accuracy gain.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from . import core_dock_engine as engine

#: The settings each stage uses. Conformers and restarts drive the search
#: effort; spacing drives the grid error during the search, which the exact
#: rescoring of kept poses then removes. These are starting points chosen so
#: the screen is roughly an order of magnitude cheaper than the refinement,
#: which is the ratio the Glide funnel uses between its own modes. They are
#: defaults, not measured optima, and the report says so.
STAGES = {
    "screen": {"conformers": 3, "restarts": 4, "spacing": 0.6, "keep_poses": 1,
               "purpose": "Rank many ligands cheaply. Poses from this stage "
                          "are for ordering, not for reporting."},
    "refine": {"conformers": 12, "restarts": 20, "spacing": 0.25,
               "keep_poses": 5,
               "purpose": "Search hard in the pocket and keep several poses. "
                          "These are the poses to look at."},
}

#: The fraction of ligands carried from the screen into the refinement.
DEFAULT_KEEP_FRACTION = 0.25
#: Never carry fewer than this, so a small set is not cut to nothing.
MINIMUM_CARRIED = 3


@dataclass
class LigandResult:
    """One ligand's journey through the stages."""
    name: str
    screen_score: float | None = None
    screen_rank: int | None = None
    refine_score: float | None = None
    refine_rank: int | None = None
    carried: bool = False
    poses: list = field(default_factory=list)
    seconds: dict = field(default_factory=dict)
    error: str = ""

    @property
    def best_score(self) -> float | None:
        return self.refine_score if self.refine_score is not None else self.screen_score


def _rank(values: dict[str, float]) -> dict[str, int]:
    """Rank by score, best (most negative) first, ties sharing the lower rank."""
    ordered = sorted(values.items(), key=lambda item: item[1])
    ranks: dict[str, int] = {}
    for position, (name, score) in enumerate(ordered, start=1):
        if position > 1 and score == ordered[position - 2][1]:
            ranks[name] = ranks[ordered[position - 2][0]]
        else:
            ranks[name] = position
    return ranks


def spearman(first: dict[str, float], second: dict[str, float]) -> float | None:
    """Spearman's rho between two score maps, over the names both hold.

    Written out rather than taken from SciPy because the tie handling has to
    match the ranking used elsewhere in the report, and because a reader
    checking this number should be able to see exactly what was computed.
    """
    shared = sorted(set(first) & set(second))
    count = len(shared)
    if count < 3:
        return None
    first_ranks = _rank({name: first[name] for name in shared})
    second_ranks = _rank({name: second[name] for name in shared})
    mean_first = sum(first_ranks[n] for n in shared) / count
    mean_second = sum(second_ranks[n] for n in shared) / count
    covariance = sum((first_ranks[n] - mean_first) * (second_ranks[n] - mean_second)
                     for n in shared)
    spread_first = math.sqrt(sum((first_ranks[n] - mean_first) ** 2 for n in shared))
    spread_second = math.sqrt(sum((second_ranks[n] - mean_second) ** 2 for n in shared))
    if spread_first == 0 or spread_second == 0:
        return None
    return covariance / (spread_first * spread_second)


def _dock_one(receptor, ligand, centre, size, settings, should_stop=None):
    """Run the engine once with a stage's settings, and time it."""
    started = time.monotonic()
    outcome = engine.dock(receptor, ligand, centre, size,
                          conformers=settings["conformers"],
                          restarts=settings["restarts"],
                          keep_poses=settings["keep_poses"],
                          spacing=settings["spacing"],
                          should_stop=should_stop)
    outcome["seconds"] = time.monotonic() - started
    return outcome


def staged_dock(receptor, ligands, centre, size,
                keep_fraction: float = DEFAULT_KEEP_FRACTION,
                stages: dict | None = None,
                check_against_full: bool = False,
                progress=None, should_stop=None) -> dict:
    """Dock a set of ligands cheaply, then refine the best of them.

    `ligands` maps a name to whatever `core_dock_engine.dock` accepts for a
    ligand -- a SMILES string or a file with coordinates.

    With `check_against_full`, every ligand is also docked at the refinement
    settings without passing through the screen. That is the honest way to
    find out what the funnel cost on this particular target, and it is off by
    default because it undoes the saving the funnel exists to make.
    """
    settings = dict(STAGES)
    if stages:
        for name, values in stages.items():
            settings[name] = {**settings.get(name, {}), **values}
    if not ligands:
        raise ValueError("No ligands were supplied to dock.")
    if not 0 < keep_fraction <= 1:
        raise ValueError("The fraction carried forward must be above 0 and at "
                         "most 1.")

    results = {name: LigandResult(name=name) for name in ligands}

    def _say(message):
        if progress:
            progress(message)

    # ---- stage one: the screen
    _say(f"Screening {len(ligands)} ligand(s) at the cheap settings...")
    for index, (name, ligand) in enumerate(ligands.items(), start=1):
        if should_stop and should_stop():
            break
        try:
            outcome = _dock_one(receptor, ligand, centre, size,
                                settings["screen"], should_stop)
        except Exception as error:
            results[name].error = f"{type(error).__name__}: {error}"
            continue
        poses = outcome.get("poses") or []
        if not poses:
            results[name].error = "the screen found no pose in the box"
            continue
        results[name].screen_score = float(poses[0]["score_kcal_per_mol"])
        results[name].seconds["screen"] = outcome["seconds"]
        _say(f"  screened {index}/{len(ligands)}: {name}")

    screened = {name: result.screen_score for name, result in results.items()
                if result.screen_score is not None}
    if not screened:
        raise ValueError("No ligand produced a pose in the screen, so there is "
                         "nothing to refine. Check the box position and size.")
    screen_ranks = _rank(screened)
    for name, rank in screen_ranks.items():
        results[name].screen_rank = rank

    # ---- the cut
    carried_count = max(MINIMUM_CARRIED,
                        int(math.ceil(len(screened) * keep_fraction)))
    carried_count = min(carried_count, len(screened))
    carried = [name for name, _ in sorted(screened.items(),
                                          key=lambda item: item[1])][:carried_count]
    for name in carried:
        results[name].carried = True

    # ---- stage two: the refinement
    _say(f"Refining the best {len(carried)} of {len(screened)}...")
    for index, name in enumerate(carried, start=1):
        if should_stop and should_stop():
            break
        try:
            outcome = _dock_one(receptor, ligands[name], centre, size,
                                settings["refine"], should_stop)
        except Exception as error:
            results[name].error = f"{type(error).__name__}: {error}"
            continue
        poses = outcome.get("poses") or []
        if not poses:
            results[name].error = "the refinement found no pose in the box"
            continue
        results[name].refine_score = float(poses[0]["score_kcal_per_mol"])
        results[name].poses = poses
        results[name].seconds["refine"] = outcome["seconds"]
        _say(f"  refined {index}/{len(carried)}: {name}")

    refined = {name: result.refine_score for name, result in results.items()
               if result.refine_score is not None}
    for name, rank in _rank(refined).items():
        results[name].refine_rank = rank

    # ---- the check, when it was asked for
    full = {}
    if check_against_full:
        _say("Docking every ligand at the refinement settings, with no screen, "
             "to measure what the funnel cost...")
        for name, ligand in ligands.items():
            if should_stop and should_stop():
                break
            if name in refined:
                full[name] = refined[name]        # already done, same settings
                continue
            try:
                outcome = _dock_one(receptor, ligand, centre, size,
                                    settings["refine"], should_stop)
            except Exception:
                continue
            poses = outcome.get("poses") or []
            if poses:
                full[name] = float(poses[0]["score_kcal_per_mol"])

    return _report(results, settings, screened, refined, full, carried,
                   keep_fraction, check_against_full)


def _report(results, settings, screened, refined, full, carried,
            keep_fraction, checked) -> dict:
    """Assemble the report, including what the funnel cost."""
    rows = []
    for name, result in sorted(
            results.items(),
            key=lambda item: (item[1].best_score is None,
                              item[1].best_score if item[1].best_score is not None else 0)):
        rows.append({
            "ligand": name,
            "screen_score": (round(result.screen_score, 3)
                             if result.screen_score is not None else None),
            "screen_rank": result.screen_rank,
            "carried_forward": result.carried,
            "refined_score": (round(result.refine_score, 3)
                              if result.refine_score is not None else None),
            "refined_rank": result.refine_rank,
            "score_change": (round(result.refine_score - result.screen_score, 3)
                             if result.refine_score is not None
                             and result.screen_score is not None else None),
            "pose_count": len(result.poses),
            "seconds": {k: round(v, 2) for k, v in result.seconds.items()},
            "error": result.error,
        })

    screen_seconds = sum(r.seconds.get("screen", 0.0) for r in results.values())
    refine_seconds = sum(r.seconds.get("refine", 0.0) for r in results.values())
    per_screen = screen_seconds / len(screened) if screened else 0.0
    per_refine = refine_seconds / len(refined) if refined else 0.0

    cost = {
        "ligands_screened": len(screened),
        "ligands_refined": len(refined),
        "screen_seconds": round(screen_seconds, 2),
        "refine_seconds": round(refine_seconds, 2),
        "seconds_per_ligand_screened": round(per_screen, 2),
        "seconds_per_ligand_refined": round(per_refine, 2),
        "refinement_cost_ratio": (round(per_refine / per_screen, 1)
                                  if per_screen > 0 else None),
        "seconds_saved_against_refining_everything": round(
            max(0.0, per_refine * (len(screened) - len(refined))), 2),
    }

    agreement = spearman(screened, refined)
    funnel = {
        "keep_fraction": keep_fraction,
        "carried_forward": sorted(carried),
        "rank_agreement_on_the_refined_set": (round(agreement, 3)
                                              if agreement is not None else None),
        "rank_agreement_note": (
            "Spearman's rho between the screen's scores and the refinement's, "
            "over the ligands that were refined. It says how far the "
            "refinement moved the order of the ligands the screen let "
            "through. It cannot say anything about the ligands the screen "
            "rejected, because those were never refined."),
    }

    if checked and full:
        order = sorted(full.items(), key=lambda item: item[1])
        for top_k in (1, 3, 5, 10):
            if top_k > len(order):
                break
            best = {name for name, _ in order[:top_k]}
            kept = best & set(carried)
            funnel[f"top_{top_k}_recovered_by_the_screen"] = {
                "found": sorted(kept),
                "missed": sorted(best - kept),
                "recovery": round(len(kept) / top_k, 3),
            }
        funnel["checked_against_refining_everything"] = True
        funnel["check_note"] = (
            "Every ligand was also docked at the refinement settings with no "
            "screen. 'Missed' names are ligands that would have been among "
            "the best had they been refined, and which the screen discarded. "
            "Nothing in a funnel's own output would have revealed them.")
    else:
        funnel["checked_against_refining_everything"] = False
        funnel["check_note"] = (
            "The funnel was not checked against refining everything, so how "
            "many good ligands the screen discarded is unknown. It is not "
            "zero merely because none are listed. Run with "
            "check_against_full to measure it on this target.")

    best = rows[0] if rows and rows[0]["refined_score"] is not None else None
    return {
        "ligands": rows,
        "ligand_count": len(results),
        "stages": {name: dict(values) for name, values in settings.items()},
        "funnel": funnel,
        "cost": cost,
        "best_ligand": best["ligand"] if best else None,
        "best_score": best["refined_score"] if best else None,
        "errors": {name: result.error for name, result in results.items()
                   if result.error},
        "summary": _summary(rows, funnel, cost),
        "method": (
            "Two passes of the same scoring function. The first uses few "
            f"conformers ({settings['screen']['conformers']}), few restarts "
            f"({settings['screen']['restarts']}) and a coarse grid "
            f"({settings['screen']['spacing']} A) to order the ligands. The "
            f"best {keep_fraction:.0%} are then docked again with "
            f"{settings['refine']['conformers']} conformers, "
            f"{settings['refine']['restarts']} restarts and a "
            f"{settings['refine']['spacing']} A grid, and the kept poses are "
            "rescored exactly, pairwise, so the reported numbers carry no "
            "grid error. Both stages use the same scoring function: the "
            "second searches harder, it does not score differently."),
        "limitations": (
            "A funnel can only refine what the screen let through, so a good "
            "ligand ranked badly by the cheap stage is lost before the "
            "accurate stage sees it, and the final report looks no different "
            "for its absence. The stage settings are defaults chosen for a "
            "ten-to-one cost ratio, not optima measured on any target. Both "
            "stages share one scoring function, so a ligand that function "
            "scores badly is not rescued by searching harder -- this is not "
            "the Glide SP-to-XP step, which changes the scoring function as "
            "well as the sampling. And the whole thing remains docking: a "
            "score is not a binding affinity, and neither stage says whether "
            "binding inhibits, activates or does nothing."),
        "reference": reference(),
    }


def _summary(rows, funnel, cost) -> list[str]:
    lines = []
    refined = [row for row in rows if row["refined_score"] is not None]
    lines.append(
        f"{cost['ligands_screened']} ligand(s) screened, "
        f"{cost['ligands_refined']} refined"
        + (f"; refining one costs about {cost['refinement_cost_ratio']}x "
           "screening one" if cost["refinement_cost_ratio"] else "")
        + ".")
    if refined:
        lines.append(
            f"Best after refinement: {refined[0]['ligand']} at "
            f"{refined[0]['refined_score']} kcal/mol.")
        moved = [row for row in refined
                 if row["screen_rank"] is not None
                 and row["refined_rank"] is not None
                 and row["screen_rank"] != row["refined_rank"]]
        lines.append(
            f"The refinement changed the order of {len(moved)} of "
            f"{len(refined)} refined ligand(s)"
            + (f"; rank agreement with the screen was "
               f"{funnel['rank_agreement_on_the_refined_set']}."
               if funnel.get("rank_agreement_on_the_refined_set") is not None
               else "."))
    missed = funnel.get("top_3_recovered_by_the_screen", {}).get("missed")
    if funnel.get("checked_against_refining_everything"):
        lines.append(
            "Checked against refining everything: the screen "
            + ("kept every one of the best three."
               if not missed else
               f"discarded {', '.join(missed)}, which would have been among "
               "the best three."))
    else:
        lines.append(
            "How many good ligands the screen discarded was not measured on "
            "this run.")
    lines.append(
        "A docking score is a ranking number, not a binding affinity, and "
        "nothing here says what the ligand does to the protein.")
    return lines


def reference() -> list[dict]:
    """Where the scoring function and the funnel comparison come from."""
    return [
        {"what": "the scoring function both stages use",
         "citation": "Trott O, Olson AJ. AutoDock Vina: improving the speed "
                     "and accuracy of docking with a new scoring function, "
                     "efficient optimization, and multithreading. J Comput "
                     "Chem. 2010;31(2):455-461.",
         "doi": "10.1002/jcc.21334"},
        {"what": "the precision-funnel practice this follows, and the "
                 "enrichment claim for the expensive stage",
         "citation": "Friesner RA, Murphy RB, Repasky MP, et al. Extra "
                     "precision Glide: docking and scoring incorporating a "
                     "model of hydrophobic enclosure for protein-ligand "
                     "complexes. J Med Chem. 2006;49(21):6177-6196. Glide is "
                     "commercial software from Schrodinger and is neither "
                     "included in nor reimplemented by this application.",
         "doi": "10.1021/jm051256o"},
        {"what": "the published speed and pose-accuracy figures quoted in the "
                 "module documentation",
         "citation": "Schrodinger. Docking and scoring "
                     "(schrodinger.com/science-articles/docking-and-scoring), "
                     "and the 2024 Glide WS white paper, which reports SP at "
                     "82.3% and XP at 84.1% of 765 self-docking cases within "
                     "2 A, at 27 and 158 seconds per ligand.",
         "doi": ""},
    ]
