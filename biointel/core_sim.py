"""BIOINTELLIGENCE — dynamic biological simulation (section 12).

Three model kinds:
  ODE      — continuous kinetics, integrated with scipy's LSODA
  Boolean  — discrete logical networks, synchronous or asynchronous
  SBML     — imported through libsbml and converted to the ODE form

Rate laws are written as arithmetic expressions. They are evaluated in a
namespace that contains only the model's own symbols and a fixed list of maths
functions: no builtins, no imports, no attribute access. That is enough for a
tool where the user writes their own model, and it is stated in the UI.
"""
from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field

import numpy as np
from scipy.integrate import solve_ivp

# ------------------------------------------------------------------ safe eval
SAFE_FUNCS = {
    "abs": abs, "min": min, "max": max, "round": round,
    "exp": math.exp, "log": math.log, "log10": math.log10, "log2": math.log2,
    "sqrt": math.sqrt, "pow": pow, "sin": math.sin, "cos": math.cos,
    "tan": math.tan, "atan": math.atan, "tanh": math.tanh, "sinh": math.sinh,
    "cosh": math.cosh, "floor": math.floor, "ceil": math.ceil,
    "pi": math.pi, "e": math.e,
}

_ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Name, ast.Load, ast.Call,
    ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
    ast.USub, ast.UAdd, ast.Compare, ast.Lt, ast.Gt, ast.LtE, ast.GtE,
    ast.Eq, ast.NotEq, ast.IfExp, ast.BoolOp, ast.And, ast.Or, ast.Not,
    ast.FloorDiv,
)


def compile_expression(expr: str, allowed_names: set[str]):
    """Parse and compile an arithmetic expression, rejecting anything unsafe."""
    expr = (expr or "").strip()
    if not expr:
        raise ValueError("Empty expression.")
    expr = expr.replace("^", "**")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"Could not parse '{expr}': {e.msg}") from e
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise ValueError(f"'{type(node).__name__}' is not allowed in a rate law. "
                             "Use numbers, model symbols, + - * / ** and the listed functions.")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in SAFE_FUNCS:
                raise ValueError("Only these functions are allowed: "
                                 + ", ".join(sorted(k for k in SAFE_FUNCS
                                                    if callable(SAFE_FUNCS[k]))))
        if isinstance(node, ast.Name) and node.id not in allowed_names and node.id not in SAFE_FUNCS:
            raise ValueError(f"Unknown symbol '{node.id}'. Define it as a species "
                             "or a parameter first.")
    return compile(tree, "<rate law>", "eval")


def eval_compiled(code, namespace: dict) -> float:
    return float(eval(code, {"__builtins__": {}}, namespace))


# ===================================================================== ODE
@dataclass
class Reaction:
    name: str
    rate_law: str
    stoichiometry: dict[str, float]      # species -> signed coefficient
    _code: object = None

    def describe(self) -> str:
        left = " + ".join(f"{abs(c):g} {s}" if abs(c) != 1 else s
                          for s, c in self.stoichiometry.items() if c < 0) or "∅"
        right = " + ".join(f"{c:g} {s}" if c != 1 else s
                           for s, c in self.stoichiometry.items() if c > 0) or "∅"
        return f"{left} → {right}"


@dataclass
class OdeModel:
    name: str = "model"
    species: dict[str, float] = field(default_factory=dict)       # name -> initial value
    parameters: dict[str, float] = field(default_factory=dict)
    reactions: list[Reaction] = field(default_factory=list)
    notes: str = ""

    def symbols(self) -> set[str]:
        return set(self.species) | set(self.parameters) | {"t", "time"}

    def compile(self):
        names = self.symbols()
        for r in self.reactions:
            r._code = compile_expression(r.rate_law, names)
            for s in r.stoichiometry:
                if s not in self.species:
                    raise ValueError(f"Reaction '{r.name}' changes '{s}', "
                                     "which is not a species.")
        return self

    def derivatives(self, t: float, y: np.ndarray) -> np.ndarray:
        names = list(self.species)
        ns = dict(self.parameters)
        ns.update(zip(names, y))
        ns["t"] = ns["time"] = t
        ns.update(SAFE_FUNCS)
        d = np.zeros(len(names))
        idx = {n: i for i, n in enumerate(names)}
        for r in self.reactions:
            v = eval_compiled(r._code, ns)
            for s, coeff in r.stoichiometry.items():
                d[idx[s]] += coeff * v
        return d

    def fluxes(self, t: float, y: np.ndarray) -> dict[str, float]:
        ns = dict(self.parameters)
        ns.update(zip(self.species, y))
        ns["t"] = ns["time"] = t
        ns.update(SAFE_FUNCS)
        return {r.name: eval_compiled(r._code, ns) for r in self.reactions}


@dataclass
class SimResult:
    t: np.ndarray
    y: np.ndarray                    # shape (n_species, n_timepoints)
    species: list[str]
    success: bool
    message: str
    steady_state: dict[str, float] = field(default_factory=dict)
    reached_steady_state: bool = False
    stopped: bool = False            # set when a live run was cut short

    def series(self, name: str) -> np.ndarray:
        return self.y[self.species.index(name)]

    def as_rows(self) -> list[list]:
        return [[f"{self.t[i]:.6g}"] + [f"{self.y[j][i]:.6g}" for j in range(len(self.species))]
                for i in range(len(self.t))]


def simulate_ode(model: OdeModel, t_end: float = 100.0, n_points: int = 400,
                 method: str = "LSODA", rtol: float = 1e-6, atol: float = 1e-9,
                 overrides: dict[str, float] | None = None) -> SimResult:
    """Integrate the model. `overrides` temporarily replaces parameter values,
    which is how dose-response and knock-down scans are run."""
    model.compile()
    saved = dict(model.parameters)
    if overrides:
        model.parameters.update(overrides)
    try:
        names = list(model.species)
        y0 = np.array([model.species[n] for n in names], float)
        t_eval = np.linspace(0, t_end, max(10, n_points))
        sol = solve_ivp(model.derivatives, (0.0, t_end), y0, method=method,
                        t_eval=t_eval, rtol=rtol, atol=atol)
        res = SimResult(sol.t, sol.y, names, bool(sol.success),
                        sol.message or ("ok" if sol.success else "failed"))
        if sol.success and sol.y.shape[1] > 10:
            tail = sol.y[:, -max(5, sol.y.shape[1] // 20):]
            spread = np.ptp(tail, axis=1)
            scale = np.maximum(np.abs(tail).mean(axis=1), 1e-12)
            res.reached_steady_state = bool(np.all(spread / scale < 1e-3))
            res.steady_state = {n: float(sol.y[i, -1]) for i, n in enumerate(names)}
        return res
    finally:
        model.parameters = saved


def simulate_ode_live(model: OdeModel, t_end: float = 100.0, n_points: int = 400,
                      method: str = "LSODA", rtol: float = 1e-6, atol: float = 1e-9,
                      overrides: dict[str, float] | None = None,
                      chunks: int = 24, on_chunk=None, should_stop=None,
                      exact_final: bool = True) -> SimResult:
    """The same integration, handed back in pieces so it can be watched.

    The interval is integrated in segments, each starting from the state the
    previous segment ended at, and `on_chunk` is called after every segment
    with everything computed so far. A run can be stopped part way, in which
    case what was computed up to that point is returned and `stopped` is set.

    Restarting the solver at each boundary rebuilds its step history there, so
    the streamed curve is not identical to one unbroken call. On a model that
    oscillates the phase drifts enough to see. So the segments are the preview
    only: when the run completes, `exact_final` re-integrates the whole
    interval in one call and returns that, which is exactly what simulate_ode
    would have given. What is kept is never the approximation that was watched.
    """
    model.compile()
    saved = dict(model.parameters)
    if overrides:
        model.parameters.update(overrides)
    try:
        names = list(model.species)
        state = np.array([model.species[n] for n in names], float)
        total_points = max(10, int(n_points))
        segments = max(1, min(int(chunks), total_points // 2))
        edges = np.linspace(0.0, float(t_end), segments + 1)
        times, values = [np.array([0.0])], [state.reshape(-1, 1)]
        per_segment = max(2, total_points // segments)
        success, message, stopped = True, "ok", False
        for index in range(segments):
            if should_stop and should_stop():
                stopped = True
                break
            start, stop = float(edges[index]), float(edges[index + 1])
            t_eval = np.linspace(start, stop, per_segment)[1:]
            sol = solve_ivp(model.derivatives, (start, stop), state,
                            method=method, t_eval=t_eval, rtol=rtol, atol=atol)
            if not sol.success:
                success = False
                message = sol.message or "failed"
                break
            if sol.t.size:
                times.append(sol.t)
                values.append(sol.y)
                state = sol.y[:, -1]
            if on_chunk:
                on_chunk({"fraction": (index + 1) / segments,
                          "t": np.concatenate(times),
                          "y": np.concatenate(values, axis=1),
                          "species": names})
        if success and not stopped and exact_final:
            # The preview is thrown away and the real curve computed once.
            model.parameters = saved
            if overrides:
                model.parameters.update(overrides)
            exact = simulate_ode(model, t_end=t_end, n_points=n_points,
                                 method=method, rtol=rtol, atol=atol)
            exact.stopped = False
            return exact
        res = SimResult(np.concatenate(times), np.concatenate(values, axis=1),
                        names, success, message)
        res.stopped = stopped
        if success and not stopped and res.y.shape[1] > 10:
            tail = res.y[:, -max(5, res.y.shape[1] // 20):]
            spread = np.ptp(tail, axis=1)
            scale = np.maximum(np.abs(tail).mean(axis=1), 1e-12)
            res.reached_steady_state = bool(np.all(spread / scale < 1e-3))
            res.steady_state = {n: float(res.y[i, -1]) for i, n in enumerate(names)}
        return res
    finally:
        model.parameters = saved


def dose_response(model: OdeModel, parameter: str, values: list[float],
                  readout: str, t_end: float = 200.0) -> tuple[list[float], list[float]]:
    """Vary one parameter, record the final value of one species."""
    if parameter not in model.parameters:
        raise ValueError(f"'{parameter}' is not a parameter of this model.")
    if readout not in model.species:
        raise ValueError(f"'{readout}' is not a species of this model.")
    xs, ys = [], []
    for v in values:
        r = simulate_ode(model, t_end, 200, overrides={parameter: float(v)})
        if r.success:
            xs.append(float(v))
            ys.append(float(r.series(readout)[-1]))
    return xs, ys


def parameter_sensitivity(model: OdeModel, readout: str, t_end: float = 200.0,
                          delta: float = 0.1) -> list[dict]:
    """Local sensitivity: fractional change in the readout per fractional change
    in each parameter, evaluated at the end of the simulation."""
    base = simulate_ode(model, t_end, 200)
    if not base.success:
        raise ValueError("The baseline simulation failed, so sensitivity cannot be computed.")
    b = float(base.series(readout)[-1])
    out = []
    for p, v in model.parameters.items():
        if v == 0:
            continue
        up = simulate_ode(model, t_end, 200, overrides={p: v * (1 + delta)})
        if not up.success:
            continue
        u = float(up.series(readout)[-1])
        if abs(b) < 1e-12:
            continue
        out.append({"parameter": p, "value": v, "sensitivity": ((u - b) / b) / delta,
                    "readout_base": b, "readout_perturbed": u})
    out.sort(key=lambda d: abs(d["sensitivity"]), reverse=True)
    return out


# ------------------------------------------------------------- text model format
def parse_model_text(text: str, name: str = "model") -> OdeModel:
    """Read a plain-text model.

    Sections are introduced by a line '# species', '# parameters', '# reactions'.
      species:    name = initial_value
      parameters: name = value
      reactions:  label: A + B -> C ; rate_law
                  (use '->' for irreversible; reversible is written as two lines)
    Lines starting with // or a bare # comment are ignored.
    """
    model = OdeModel(name=name)
    section = None
    for raw in (text or "").splitlines():
        line = raw.split("//")[0].strip()
        if not line:
            continue
        low = line.lower().lstrip("#").strip()
        if line.startswith("#") and low in ("species", "parameters", "params", "reactions",
                                            "notes"):
            section = "parameters" if low == "params" else low
            continue
        if line.startswith("#"):
            continue
        if section in ("species", "parameters"):
            if "=" not in line:
                raise ValueError(f"Expected 'name = value' in the {section} section: '{line}'")
            k, v = line.split("=", 1)
            k = k.strip()
            if not k.isidentifier():
                raise ValueError(f"'{k}' is not a valid name.")
            try:
                val = float(v.strip())
            except ValueError:
                raise ValueError(f"'{v.strip()}' is not a number (in {section}: {k}).")
            (model.species if section == "species" else model.parameters)[k] = val
        elif section == "reactions":
            model.reactions.append(_parse_reaction(line, len(model.reactions) + 1))
        elif section == "notes":
            model.notes += line + "\n"
    if not model.species:
        raise ValueError("The model has no species. Add a '# species' section.")
    if not model.reactions:
        raise ValueError("The model has no reactions. Add a '# reactions' section.")
    return model


_ARROW = re.compile(r"->|=>|-->")


def _parse_reaction(line: str, n: int) -> Reaction:
    label = f"v{n}"
    if ":" in line and _ARROW.search(line.split(":", 1)[1] or ""):
        label, line = line.split(":", 1)
        label = label.strip() or f"v{n}"
        line = line.strip()
    if ";" not in line:
        raise ValueError(f"Reaction '{line}' needs a rate law after ';'.")
    eq, rate = line.split(";", 1)
    if not _ARROW.search(eq):
        raise ValueError(f"Reaction '{eq.strip()}' needs an arrow '->'.")
    left, right = _ARROW.split(eq, 1)
    stoich: dict[str, float] = {}
    for side, sign in ((left, -1.0), (right, +1.0)):
        for term in side.split("+"):
            term = term.strip()
            if not term or term in ("0", "∅", "none", "None"):
                continue
            m = re.match(r"^([0-9]*\.?[0-9]*)\s*\*?\s*([A-Za-z_]\w*)$", term)
            if not m:
                raise ValueError(f"Could not read '{term}' in reaction '{label}'.")
            coeff = float(m.group(1)) if m.group(1) else 1.0
            stoich[m.group(2)] = stoich.get(m.group(2), 0.0) + sign * coeff
    stoich = {k: v for k, v in stoich.items() if v != 0}
    if not stoich:
        raise ValueError(f"Reaction '{label}' changes nothing.")
    return Reaction(label, rate.strip(), stoich)


def model_to_text(m: OdeModel) -> str:
    out = ["# species"]
    out += [f"{k} = {v:g}" for k, v in m.species.items()]
    out += ["", "# parameters"]
    out += [f"{k} = {v:g}" for k, v in m.parameters.items()]
    out += ["", "# reactions"]
    for r in m.reactions:
        left = " + ".join(f"{abs(c):g} {s}" if abs(c) != 1 else s
                          for s, c in r.stoichiometry.items() if c < 0) or "0"
        right = " + ".join(f"{c:g} {s}" if c != 1 else s
                           for s, c in r.stoichiometry.items() if c > 0) or "0"
        out.append(f"{r.name}: {left} -> {right} ; {r.rate_law}")
    return "\n".join(out) + "\n"


# ===================================================================== SBML
def load_sbml(path: str) -> OdeModel:
    """Import an SBML model (levels 2 and 3, the common subset).

    Supported: species with initial amounts or concentrations, global parameters,
    reactions with kinetic laws and local parameters, and stoichiometry.
    Not supported: events, rules (assignment/rate/algebraic), function definitions,
    and multiple non-unit compartments. The caller is told what was skipped.
    """
    import libsbml
    doc = libsbml.readSBMLFromFile(path)
    if doc.getNumErrors() > 0:
        sev = [doc.getError(i) for i in range(doc.getNumErrors())]
        fatal = [e.getMessage() for e in sev if e.getSeverity() >= libsbml.LIBSBML_SEV_ERROR]
        if fatal:
            raise ValueError("SBML could not be read:\n" + "\n".join(fatal[:3]))
    sb = doc.getModel()
    if sb is None:
        raise ValueError("No model found in that SBML file.")
    m = OdeModel(name=sb.getId() or sb.getName() or "sbml_model")
    skipped = []

    for i in range(sb.getNumSpecies()):
        s = sb.getSpecies(i)
        sid = s.getId()
        if s.getConstant() or s.getBoundaryCondition():
            val = (s.getInitialConcentration() if s.isSetInitialConcentration()
                   else s.getInitialAmount() if s.isSetInitialAmount() else 0.0)
            m.parameters[sid] = float(val if val == val else 0.0)
            continue
        val = (s.getInitialConcentration() if s.isSetInitialConcentration()
               else s.getInitialAmount() if s.isSetInitialAmount() else 0.0)
        m.species[sid] = float(val if val == val else 0.0)

    for i in range(sb.getNumParameters()):
        p = sb.getParameter(i)
        m.parameters[p.getId()] = float(p.getValue()) if p.isSetValue() else 0.0
    for i in range(sb.getNumCompartments()):
        c = sb.getCompartment(i)
        m.parameters.setdefault(c.getId(), float(c.getSize()) if c.isSetSize() else 1.0)

    if sb.getNumRules():
        skipped.append(f"{sb.getNumRules()} rule(s)")
    if sb.getNumEvents():
        skipped.append(f"{sb.getNumEvents()} event(s)")
    if sb.getNumFunctionDefinitions():
        skipped.append(f"{sb.getNumFunctionDefinitions()} function definition(s)")

    for i in range(sb.getNumReactions()):
        r = sb.getReaction(i)
        rid = r.getId() or f"v{i + 1}"
        kl = r.getKineticLaw()
        if kl is None or not kl.isSetMath():
            skipped.append(f"reaction {rid} (no kinetic law)")
            continue
        formula = libsbml.formulaToL3String(kl.getMath())
        for j in range(kl.getNumLocalParameters() or kl.getNumParameters()):
            lp = (kl.getLocalParameter(j) if kl.getNumLocalParameters()
                  else kl.getParameter(j))
            m.parameters[f"{rid}_{lp.getId()}"] = float(lp.getValue())
            formula = re.sub(rf"\b{re.escape(lp.getId())}\b", f"{rid}_{lp.getId()}", formula)
        stoich: dict[str, float] = {}
        for j in range(r.getNumReactants()):
            sr = r.getReactant(j)
            if sr.getSpecies() in m.species:
                stoich[sr.getSpecies()] = stoich.get(sr.getSpecies(), 0.0) - _stoich(sr)
        for j in range(r.getNumProducts()):
            sr = r.getProduct(j)
            if sr.getSpecies() in m.species:
                stoich[sr.getSpecies()] = stoich.get(sr.getSpecies(), 0.0) + _stoich(sr)
        stoich = {k: v for k, v in stoich.items() if v != 0}
        if not stoich:
            continue
        m.reactions.append(Reaction(rid, formula, stoich))

    if not m.reactions:
        raise ValueError("No usable reactions with kinetic laws were found in that SBML file.")
    m.notes = ("Imported from SBML. Skipped: " + ", ".join(skipped) if skipped
               else "Imported from SBML.")
    return m


def _stoich(sr) -> float:
    return float(sr.getStoichiometry()) if sr.isSetStoichiometry() else 1.0


# ================================================================== Boolean
@dataclass
class BooleanModel:
    name: str = "boolean"
    nodes: list[str] = field(default_factory=list)
    rules: dict[str, str] = field(default_factory=dict)        # node -> expression
    initial: dict[str, bool] = field(default_factory=dict)
    _codes: dict = field(default_factory=dict)

    def compile(self):
        allowed = set(self.nodes)
        self._codes = {}
        for n, expr in self.rules.items():
            self._codes[n] = compile_expression(_boolify(expr), allowed)
        return self


def _boolify(expr: str) -> str:
    """Accept &&, ||, !, AND, OR, NOT as well as Python's and/or/not."""
    e = f" {expr} "
    e = e.replace("&&", " and ").replace("||", " or ").replace("!", " not ")
    e = re.sub(r"\bAND\b", "and", e)
    e = re.sub(r"\bOR\b", "or", e)
    e = re.sub(r"\bNOT\b", "not", e)
    return e.strip()


def parse_boolean_text(text: str, name: str = "boolean") -> BooleanModel:
    """Lines of 'Node = expression'. An optional '# initial' section sets the
    starting state with 'Node = 0' or 'Node = 1'."""
    m = BooleanModel(name=name)
    section = "rules"
    for raw in (text or "").splitlines():
        line = raw.split("//")[0].strip()
        if not line:
            continue
        low = line.lower().lstrip("#").strip()
        if line.startswith("#") and low in ("rules", "initial", "notes"):
            section = low
            continue
        if line.startswith("#") or section == "notes":
            continue
        if "=" not in line:
            raise ValueError(f"Expected 'Node = expression': '{line}'")
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if not k.isidentifier():
            raise ValueError(f"'{k}' is not a valid node name.")
        if section == "initial":
            m.initial[k] = v.strip() not in ("0", "false", "False", "off", "")
        else:
            m.rules[k] = v
            if k not in m.nodes:
                m.nodes.append(k)
    # nodes that only appear on the right-hand side are inputs: they hold their value
    for expr in list(m.rules.values()):
        for tok in re.findall(r"[A-Za-z_]\w*", _boolify(expr)):
            if tok in ("and", "or", "not", "True", "False"):
                continue
            if tok not in m.nodes:
                m.nodes.append(tok)
                m.rules[tok] = tok          # input node: stays as it is
    if not m.nodes:
        raise ValueError("No nodes found.")
    for n in m.nodes:
        m.initial.setdefault(n, False)
    return m


def simulate_boolean(model: BooleanModel, steps: int = 20, mode: str = "synchronous",
                     seed: int = 0) -> dict:
    """Run a Boolean network and detect the attractor it falls into."""
    model.compile()
    rng = np.random.default_rng(seed)
    state = {n: bool(model.initial.get(n, False)) for n in model.nodes}
    traj = [dict(state)]
    seen = {_key(state): 0}
    attractor, attractor_type = None, "none found"
    for step in range(1, steps + 1):
        if mode == "synchronous":
            new = {}
            for n in model.nodes:
                new[n] = bool(eval_compiled(model._codes[n], dict(state)))
            state = new
        else:
            n = model.nodes[rng.integers(len(model.nodes))]
            state = dict(state)
            state[n] = bool(eval_compiled(model._codes[n], dict(state)))
        traj.append(dict(state))
        k = _key(state)
        if k in seen and mode == "synchronous":
            start = seen[k]
            cycle = traj[start:step]
            attractor = cycle
            attractor_type = ("steady state (fixed point)" if len(cycle) == 1
                              else f"cycle of length {len(cycle)}")
            break
        seen[k] = step
    return {"nodes": model.nodes, "trajectory": traj, "attractor": attractor,
            "attractor_type": attractor_type, "steps_run": len(traj) - 1, "mode": mode}


def _key(state: dict) -> tuple:
    return tuple(sorted(state.items()))


def boolean_matrix(result: dict) -> np.ndarray:
    nodes = result["nodes"]
    return np.array([[1 if s[n] else 0 for s in result["trajectory"]] for n in nodes])


# =================================================================== presets
PRESETS: dict[str, dict] = {
    # Moved here from the Research Hub's "Virtual cell" tab, which ran this
    # same three-species model behind a fixed form. As a preset it is
    # editable, runs through the same solver as every other model, and can be
    # taken to the calibration tab — none of which it could do there.
    "Illustrative stimulus to cytokine mRNA (uncalibrated)": {
        "kind": "ode",
        "text": """# species
NFkB_cytoplasm = 0
NFkB_nucleus = 0
cytokine_mRNA = 0

# parameters
stimulus = 1.0
k_activate = 0.8
k_translocate = 0.35
k_export = 0.12
k_transcribe = 0.45
k_decay = 0.18

# reactions
activate: -> NFkB_cytoplasm ; k_activate * stimulus
enter_nucleus: NFkB_cytoplasm -> NFkB_nucleus ; k_translocate * NFkB_cytoplasm
leave_nucleus: NFkB_nucleus -> NFkB_cytoplasm ; k_export * NFkB_nucleus
transcribe: -> cytokine_mRNA ; k_transcribe * NFkB_nucleus
decay: cytokine_mRNA -> ; k_decay * cytokine_mRNA

# notes
A stimulus drives a factor into the nucleus, which drives transcription.
The parameters are arbitrary model units and are NOT fitted to any cell
line or any measurement: this is a teaching scenario, so nothing it
produces is a prediction about a real cell. Fit it against your own
time course on the calibration tab before reading anything into it.
""",
    },
    "Enzyme kinetics (Michaelis-Menten)": {"kind": "ode", "text": """# species
S = 10
P = 0

# parameters
Vmax = 1.0
Km = 2.0

# reactions
v1: S -> P ; Vmax * S / (Km + S)

# notes
Classic irreversible Michaelis-Menten. Watch substrate fall and product rise.
Raise Km and the reaction slows at the same substrate level.
"""},

    "Gene expression with degradation": {"kind": "ode", "text": """# species
mRNA = 0
Protein = 0

# parameters
k_transcription = 1.0
k_translation = 0.5
d_mRNA = 0.2
d_protein = 0.05

# reactions
transcription: 0 -> mRNA ; k_transcription
translation: 0 -> Protein ; k_translation * mRNA
mRNA_decay: mRNA -> 0 ; d_mRNA * mRNA
protein_decay: Protein -> 0 ; d_protein * Protein

# notes
The standard two-stage model. Steady state protein = k_tx*k_tl/(d_mRNA*d_protein).
With these values that is 1*0.5/(0.2*0.05) = 50.
"""},

    "Negative feedback oscillator (p53-MDM2 style)": {"kind": "ode", "text": """# species
p53 = 1
MDM2_mRNA = 0
MDM2 = 0

# parameters
k_p53_prod = 2.0
k_p53_deg = 4.0
K_deg = 0.1
k_mRNA_prod = 1.0
K_act = 1.0
n = 4
k_mRNA_deg = 0.8
k_MDM2_prod = 1.0
k_MDM2_deg = 0.8
basal = 0.05

# reactions
p53_production: 0 -> p53 ; k_p53_prod
p53_degradation: p53 -> 0 ; basal*p53 + k_p53_deg * MDM2 * p53 / (K_deg + p53)
mRNA_transcription: 0 -> MDM2_mRNA ; k_mRNA_prod * (p53**n) / (K_act**n + p53**n)
mRNA_decay: MDM2_mRNA -> 0 ; k_mRNA_deg * MDM2_mRNA
MDM2_translation: 0 -> MDM2 ; k_MDM2_prod * MDM2_mRNA
MDM2_degradation: MDM2 -> 0 ; k_MDM2_deg * MDM2

# notes
p53 switches on MDM2 transcription; MDM2 protein then degrades p53. The mRNA step
adds the time delay that makes the feedback oscillate rather than simply settle.
Run to t = 300 to see sustained oscillation.
Lower the Hill coefficient n towards 1, or raise k_mRNA_deg, and it damps out.
This is a teaching caricature of the real p53 pulsing system, not a validated model.
"""},

    "Two-step signalling cascade": {"kind": "ode", "text": """# species
R = 1
R_active = 0
K_inactive = 1
K_active = 0
TF_inactive = 1
TF_active = 0

# parameters
ligand = 1.0
k_on = 1.0
k_off = 0.3
k_kinase = 2.0
k_phosphatase = 0.5
k_tf = 2.0
k_tf_off = 0.4

# reactions
receptor_on: R -> R_active ; k_on * ligand * R
receptor_off: R_active -> R ; k_off * R_active
kinase_on: K_inactive -> K_active ; k_kinase * R_active * K_inactive
kinase_off: K_active -> K_inactive ; k_phosphatase * K_active
tf_on: TF_inactive -> TF_active ; k_tf * K_active * TF_inactive
tf_off: TF_active -> TF_inactive ; k_tf_off * TF_active

# notes
Ligand -> receptor -> kinase -> transcription factor. Set 'ligand' to 0 to see
the cascade switch off. Use the dose-response tab to scan ligand.
"""},

    "MAPK/ERK receptor signalling cascade": {"kind": "ode", "text": """# species
R = 1
R_active = 0
RAS_GTP = 0
RAF_active = 0
MEK_P = 0
ERK_P = 0

# parameters
ligand = 1.0
k_receptor_on = 1.2
k_receptor_off = 0.4
k_ras_on = 1.0
k_ras_off = 0.25
k_raf_on = 1.0
k_raf_off = 0.2
k_mek_on = 1.2
k_mek_off = 0.25
k_erk_on = 1.4
k_erk_off = 0.3

# reactions
receptor_activation: R -> R_active ; k_receptor_on * ligand * R
receptor_deactivation: R_active -> R ; k_receptor_off * R_active
ras_activation: 0 -> RAS_GTP ; k_ras_on * R_active
ras_deactivation: RAS_GTP -> 0 ; k_ras_off * RAS_GTP
raf_activation: 0 -> RAF_active ; k_raf_on * RAS_GTP
raf_deactivation: RAF_active -> 0 ; k_raf_off * RAF_active
mek_phosphorylation: 0 -> MEK_P ; k_mek_on * RAF_active
mek_dephosphorylation: MEK_P -> 0 ; k_mek_off * MEK_P
erk_phosphorylation: 0 -> ERK_P ; k_erk_on * MEK_P
erk_dephosphorylation: ERK_P -> 0 ; k_erk_off * ERK_P

# notes
Teaching model of a simplified receptor-to-RAS-RAF-MEK-ERK cascade.
Species represent active or phosphorylated pools. It omits conservation,
feedback, scaffolds, compartmentalisation and detailed phosphatase kinetics.
Parameters are illustrative, not fitted to a cell line or a published dataset.
Set ligand = 0 to remove the receptor input; block a named reaction to explore
a model intervention. Do not interpret simulated concentrations as measured data.
"""},

    "Competitive enzyme inhibition": {"kind": "ode", "text": """# species
S = 10
P = 0

# parameters
Vmax = 1.0
Km = 2.0
I = 0
Ki = 1.0

# reactions
v1: S -> P ; Vmax * S / (Km * (1 + I / Ki) + S)

# notes
A competitive inhibitor raises the apparent Km but leaves Vmax alone.
Scan I in the dose-response tab to see the shift.
"""},

    "Boolean: apoptosis decision": {"kind": "boolean", "text": """# rules
p53 = DNA_damage and not MDM2
MDM2 = p53 and not DNA_damage
BAX = p53 and not BCL2
BCL2 = Survival_signal and not p53
Caspase = BAX and not IAP
IAP = Survival_signal
Apoptosis = Caspase

# initial
DNA_damage = 1
Survival_signal = 0
p53 = 0
MDM2 = 0
BAX = 0
BCL2 = 0
Caspase = 0
IAP = 0
Apoptosis = 0

# notes
A small logical model of the apoptosis decision. Flip Survival_signal to 1 and
DNA_damage to 0 and the network settles in the opposite attractor.
"""},

    "Boolean: lac operon": {"kind": "boolean", "text": """# rules
Lactose = Lactose
Glucose = Glucose
cAMP = not Glucose
CAP = cAMP
Repressor = not Lactose
lacZ = CAP and not Repressor

# initial
Lactose = 1
Glucose = 0

# notes
The textbook switch: the operon is on only when lactose is present and glucose
is absent. Set Glucose = 1 and lacZ goes off (catabolite repression).
"""},
}


# ------------------------------------------------------- perturbation scenarios
def simulate_perturbation(model: OdeModel, parameter_overrides: dict[str, float] | None = None,
                          initial_overrides: dict[str, float] | None = None,
                          blocked_reactions: list[str] | None = None,
                          t_end: float = 200.0, n_points: int = 400,
                          method: str = "LSODA") -> SimResult:
    """Simulate a copied model under explicit user-defined perturbations.

    Parameter overrides represent user-defined stimulation/inhibition inputs.
    Initial overrides alter starting species concentrations. Blocking a reaction
    sets its flux to zero and can approximate a deleted/disabled reaction step.
    These are model interventions, not biological gene-editing predictions.
    """
    import copy
    m = copy.deepcopy(model)
    parameter_overrides = parameter_overrides or {}
    initial_overrides = initial_overrides or {}
    blocked_reactions = blocked_reactions or []
    unknown_p = set(parameter_overrides) - set(m.parameters)
    unknown_s = set(initial_overrides) - set(m.species)
    known_r = {r.name for r in m.reactions}
    unknown_r = set(blocked_reactions) - known_r
    if unknown_p:
        raise ValueError("Unknown parameter(s): " + ", ".join(sorted(unknown_p)))
    if unknown_s:
        raise ValueError("Unknown species: " + ", ".join(sorted(unknown_s)))
    if unknown_r:
        raise ValueError("Unknown reaction(s): " + ", ".join(sorted(unknown_r)))
    if any(not np.isfinite(float(v)) for v in parameter_overrides.values()):
        raise ValueError("Parameter overrides must be finite numbers.")
    if any(not np.isfinite(float(v)) or float(v) < 0 for v in initial_overrides.values()):
        raise ValueError("Initial species values must be finite and non-negative.")
    for key, value in parameter_overrides.items():
        m.parameters[key] = float(value)
    for key, value in initial_overrides.items():
        m.species[key] = float(value)
    for i, reaction in enumerate(m.reactions):
        if reaction.name in blocked_reactions:
            reaction.rate_law = "0"
    return simulate_ode(m, t_end=t_end, n_points=n_points, method=method)


def compare_perturbation(model: OdeModel, readout: str,
                         parameter_overrides: dict[str, float] | None = None,
                         initial_overrides: dict[str, float] | None = None,
                         blocked_reactions: list[str] | None = None,
                         t_end: float = 200.0, n_points: int = 400,
                         method: str = "LSODA") -> dict:
    """Run baseline and perturbed trajectories and report final fold change."""
    if readout not in model.species:
        raise ValueError(f"Unknown readout species '{readout}'.")
    base = simulate_ode(model, t_end=t_end, n_points=n_points, method=method)
    pert = simulate_perturbation(model, parameter_overrides, initial_overrides,
                                 blocked_reactions, t_end, n_points, method)
    if not base.success or not pert.success:
        raise ValueError("Baseline or perturbed integration failed.")
    b = float(base.series(readout)[-1])
    p = float(pert.series(readout)[-1])
    fold = (p / b) if abs(b) > 1e-15 else float("nan")
    return {"baseline": base, "perturbed": pert, "readout": readout,
            "baseline_final": b, "perturbed_final": p, "fold_change": fold,
            "parameter_overrides": dict(parameter_overrides or {}),
            "initial_overrides": dict(initial_overrides or {}),
            "blocked_reactions": list(blocked_reactions or []),
            "interpretation": "Model-dependent scenario comparison; not a measured biological response."}


# ================================================= Experimental data & calibration
def load_timecourse_csv(path: str) -> dict:
    """Load measured time-course data from wide or long CSV.

    Wide: time, ERK_P, MEK_P
    Long: time, species, value [, replicate]
    Repeated measurements are retained and fitted as individual observations.
    """
    import csv
    from collections import defaultdict
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("The CSV needs a header row.")
        fields = [x.strip() for x in reader.fieldnames]
        rows = list(reader)
    if not rows:
        raise ValueError("The CSV contains no data rows.")
    lower = {x.lower(): x for x in fields}
    time_col = lower.get("time") or lower.get("t")
    if not time_col:
        raise ValueError("Add a 'time' column.")
    long_species = lower.get("species")
    long_value = lower.get("value") or lower.get("measurement") or lower.get("observed")
    observations = []
    if long_species and long_value:
        for i, row in enumerate(rows, 2):
            try:
                t, y = float(row[time_col]), float(row[long_value])
            except (TypeError, ValueError):
                raise ValueError(f"Row {i}: time and value must be numeric.")
            sp = (row.get(long_species) or "").strip()
            if not sp or not np.isfinite(t) or not np.isfinite(y) or t < 0:
                raise ValueError(f"Row {i}: invalid species, time, or value.")
            observations.append({"time": t, "species": sp, "value": y,
                                 "replicate": (row.get(lower.get("replicate","")) or "").strip()})
    else:
        value_cols = [x for x in fields if x != time_col and x.lower() not in ("replicate","sample","condition")]
        if not value_cols:
            raise ValueError("Wide format needs at least one measured species column.")
        for i, row in enumerate(rows, 2):
            try:
                t = float(row[time_col])
            except (TypeError, ValueError):
                raise ValueError(f"Row {i}: time must be numeric.")
            if not np.isfinite(t) or t < 0:
                raise ValueError(f"Row {i}: time must be finite and nonnegative.")
            for sp in value_cols:
                raw = row.get(sp, "")
                if raw is None or not str(raw).strip():
                    continue
                try: y = float(raw)
                except ValueError: raise ValueError(f"Row {i}: '{sp}' must be numeric.")
                if not np.isfinite(y):
                    raise ValueError(f"Row {i}: '{sp}' must be finite.")
                observations.append({"time": t, "species": sp, "value": y,
                                     "replicate": (row.get(lower.get("replicate","")) or "").strip()})
    if not observations:
        raise ValueError("No numeric observations were found.")
    species = sorted({x["species"] for x in observations})
    return {"observations": observations, "species": species,
            "n_observations": len(observations), "format": "long" if long_species and long_value else "wide"}


def fit_ode_to_timecourse(model: OdeModel, dataset: dict, parameters: list[str],
                          bounds: dict[str, tuple[float, float]] | None = None,
                          method: str = "LSODA", max_nfev: int = 300) -> dict:
    """Fit selected kinetic parameters to measured time-course observations.

    Least-squares is performed on raw observed values. Replicate rows are
    retained as independent residuals; this does not model replicate-level
    random effects or measurement error.
    """
    from scipy.optimize import least_squares
    import copy
    if not parameters:
        raise ValueError("Select at least one model parameter to fit.")
    if len(set(parameters)) != len(parameters):
        raise ValueError("Fitting parameter names must be unique.")
    unknown = set(parameters) - set(model.parameters)
    if unknown:
        raise ValueError("Unknown model parameter(s): " + ", ".join(sorted(unknown)))
    obs = dataset.get("observations", [])
    if not obs:
        raise ValueError("No experimental observations are loaded.")
    unknown_species = {x["species"] for x in obs} - set(model.species)
    if unknown_species:
        raise ValueError("Experimental species are not in the model: " +
                         ", ".join(sorted(unknown_species)))
    times = np.array([float(x["time"]) for x in obs], dtype=float)
    values = np.array([float(x["value"]) for x in obs], dtype=float)
    if np.any(~np.isfinite(times)) or np.any(times < 0) or np.any(~np.isfinite(values)):
        raise ValueError("Observations contain invalid time or value entries.")
    t_unique = np.unique(times)
    if len(t_unique) < 2:
        raise ValueError("At least two distinct time points are required.")
    if t_unique[0] < 0:
        raise ValueError("Time cannot be negative.")
    species_order = list(model.species)
    species_idx = {s:i for i,s in enumerate(species_order)}
    obs_idx = np.array([species_idx[x["species"]] for x in obs], dtype=int)
    template = copy.deepcopy(model)
    template.compile()
    x0 = np.array([float(model.parameters[p]) for p in parameters])
    bnds = bounds or {}
    lo, hi = [], []
    for p, start in zip(parameters, x0):
        default_bounds = ((0.0, max(10.0, abs(start)*10.0 + 1.0)) if start >= 0
                          else (min(-10.0, start*10.0 - 1.0), 0.0))
        a, b = bnds.get(p, default_bounds)
        if not np.isfinite(a) or not np.isfinite(b) or a >= b or not a <= start <= b:
            raise ValueError(f"Invalid bounds for {p}; require lower < initial value < upper.")
        lo.append(a); hi.append(b)
    tmax = float(np.max(times))
    eval_times = np.unique(np.concatenate(([0.0], t_unique)))
    eval_times.sort()
    positions = np.searchsorted(eval_times, times)
    def predict(theta):
        m = copy.deepcopy(template)
        m.parameters.update(dict(zip(parameters, map(float, theta))))
        sol = solve_ivp(m.derivatives, (0.0, max(tmax, 1e-12)),
                        np.array(list(m.species.values()), dtype=float),
                        method=method, t_eval=eval_times, rtol=1e-6, atol=1e-9)
        if not sol.success or sol.y.shape[1] != len(eval_times):
            raise RuntimeError("ODE integration failed during fitting: " + str(sol.message))
        return sol.y[obs_idx, positions]
    def residual(theta):
        try:
            pred = predict(theta)
            if np.any(~np.isfinite(pred)): return np.full(len(values), 1e100)
            return pred - values
        except Exception:
            return np.full(len(values), 1e100)
    result = least_squares(residual, x0, bounds=(np.array(lo),np.array(hi)),
                           max_nfev=int(max_nfev), method="trf")
    fitted = predict(result.x)
    resid = fitted - values
    rmse = float(np.sqrt(np.mean(resid**2)))
    mae = float(np.mean(np.abs(resid)))
    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((values - np.mean(values))**2))
    r2 = float(1.0 - ss_res/ss_tot) if ss_tot > 0 else float("nan")
    params = dict(zip(parameters, map(float, result.x)))
    fitted_model = copy.deepcopy(model)
    fitted_model.parameters.update(params)
    predictions = []
    for i, item in enumerate(obs):
        predictions.append({**item, "predicted": float(fitted[i]),
                            "residual": float(resid[i])})
    return {"success": bool(result.success), "message": str(result.message),
            "parameters": params, "initial_parameters": dict(zip(parameters,map(float,x0))),
            "rmse": rmse, "mae": mae, "r_squared": r2,
            "n_observations": len(obs), "n_timepoints": len(t_unique),
            "predictions": predictions, "model": fitted_model,
            "cost": float(result.cost), "nfev": int(result.nfev),
            "bounds": {p: (float(lo[i]), float(hi[i])) for i,p in enumerate(parameters)},
            "interpretation": ("Parameter estimates are conditional on this model structure, "
                "initial conditions, units, bounds and dataset. Similar parameter combinations "
                "may fit equally well; identifiability and uncertainty have not been established.")}


# ================================================== model validation diagnostics
def validate_ode_timecourse(model: OdeModel, dataset: dict,
                            method: str = "LSODA") -> dict:
    """Evaluate a fixed model on a separate dataset without refitting parameters."""
    import copy
    obs = dataset.get("observations", [])
    if not obs:
        raise ValueError("Validation dataset has no observations.")
    unknown = {x["species"] for x in obs} - set(model.species)
    if unknown:
        raise ValueError("Validation species are not in the model: " + ", ".join(sorted(unknown)))
    times = np.array([float(x["time"]) for x in obs], dtype=float)
    values = np.array([float(x["value"]) for x in obs], dtype=float)
    if np.any(~np.isfinite(times)) or np.any(times < 0) or np.any(~np.isfinite(values)):
        raise ValueError("Validation observations contain invalid values.")
    eval_times = np.unique(np.concatenate(([0.0], times)))
    eval_times.sort()
    positions = np.searchsorted(eval_times, times)
    species = list(model.species)
    idx = {s:i for i,s in enumerate(species)}
    m = copy.deepcopy(model)
    m.compile()
    sol = solve_ivp(m.derivatives, (0.0, max(float(times.max()), 1e-12)),
                    np.array(list(m.species.values()), float), method=method,
                    t_eval=eval_times, rtol=1e-6, atol=1e-9)
    if not sol.success or sol.y.shape[1] != len(eval_times):
        raise RuntimeError("Validation simulation failed: " + str(sol.message))
    pred = np.array([sol.y[idx[x["species"]], positions[i]] for i,x in enumerate(obs)])
    residual = pred-values
    ss_tot=float(np.sum((values-values.mean())**2))
    ss_res=float(np.sum(residual**2))
    return {"n_observations":len(obs), "rmse":float(np.sqrt(np.mean(residual**2))),
            "mae":float(np.mean(np.abs(residual))),
            "r_squared":float(1-ss_res/ss_tot) if ss_tot>0 else float("nan"),
            "predictions":[{**x,"predicted":float(pred[i]),"residual":float(residual[i])}
                           for i,x in enumerate(obs)],
            "interpretation":"Independent validation evaluates the fitted parameter set without refitting. "
            "It is informative only when this dataset was not used to select the model or tune parameters."}


def calibration_diagnostics(model: OdeModel, dataset: dict, fit_result: dict,
                            parameters: list[str], method: str = "LSODA",
                            bootstrap_reps: int = 0, seed: int = 17,
                            max_nfev: int = 150) -> dict:
    """Compute residual diagnostics, local parameter sensitivity and optional residual bootstrap.

    Bootstrap resamples individual residuals. It is an approximate iid residual
    bootstrap and does not account for time correlation or replicate hierarchy.
    """
    from scipy.optimize import least_squares
    import copy
    preds=fit_result["predictions"]
    residual=np.array([x["residual"] for x in preds],float)
    observed=np.array([x["value"] for x in preds],float)
    fitted=np.array([x["predicted"] for x in preds],float)
    n=len(residual)
    dof=max(1,n-len(parameters))
    sd=float(np.sqrt(np.sum((residual-residual.mean())**2)/dof))
    diagnostics={"residual_mean":float(residual.mean()),
                 "residual_sd":sd,
                 "residual_min":float(residual.min()),
                 "residual_max":float(residual.max()),
                 "residual_rmse":float(np.sqrt(np.mean(residual**2))),
                 "residuals":residual.tolist(),
                 "observed":observed.tolist(),"fitted":fitted.tolist(),
                 "parameter_sensitivity":[],
                 "bootstrap_replicates_requested":int(bootstrap_reps),
                 "bootstrap_replicates_successful":0,
                 "confidence_intervals":{},
                 "bootstrap_warning":"Residual bootstrap assumes exchangeable residuals; temporal correlation and replicate structure are not modelled."}
    base_params=fit_result["parameters"]
    # Local normalized finite-difference sensitivity of fitted residual predictions.
    for p in parameters:
        v=float(base_params[p])
        step=max(abs(v)*1e-4,1e-6)
        lo=v-step; hi=v+step
        mlo=copy.deepcopy(fit_result["model"]); mhi=copy.deepcopy(fit_result["model"])
        mlo.parameters[p]=lo; mhi.parameters[p]=hi
        def prediction(m):
            return validate_ode_timecourse(m,dataset,method)["predictions"]
        try:
            a=np.array([x["predicted"] for x in prediction(mlo)])
            b=np.array([x["predicted"] for x in prediction(mhi)])
            deriv=(b-a)/(2*step)
            scale=max(abs(v),1e-12)
            yscale=max(float(np.sqrt(np.mean(observed**2))),1e-12)
            norm=float(np.sqrt(np.mean((deriv*scale/yscale)**2)))
        except Exception:
            norm=float("nan")
        diagnostics["parameter_sensitivity"].append({"parameter":p,"fitted_value":v,
                                                       "normalized_prediction_sensitivity":norm})
    if bootstrap_reps:
        if bootstrap_reps < 20 or bootstrap_reps > 2000:
            raise ValueError("Bootstrap replicates must be between 20 and 2000.")
        # reconstruct observation arrays
        obs=dataset["observations"]
        times=np.array([float(x["time"]) for x in obs])
        yobs=np.array([float(x["value"]) for x in obs])
        species=list(model.species); sidx={s:i for i,s in enumerate(species)}
        obs_idx=np.array([sidx[x["species"]] for x in obs])
        eval_times=np.unique(np.concatenate(([0.0],times))); eval_times.sort()
        pos=np.searchsorted(eval_times,times)
        template=copy.deepcopy(model); template.compile()
        x0=np.array([base_params[p] for p in parameters])
        # Reuse bounds inferred from the fitted optimizer's feasible neighborhood.
        fit_bounds=fit_result.get("bounds", {})
        lower=np.array([fit_bounds.get(p, (max(0.0,x*0.01), max(10.0,abs(x)*10+1)))[0]
                        if x >= 0 else fit_bounds.get(p,(x*10-1,0.0))[0]
                        for p,x in zip(parameters,x0)], dtype=float)
        upper=np.array([fit_bounds.get(p, (max(0.0,x*0.01), max(10.0,abs(x)*10+1)))[1]
                        if x >= 0 else fit_bounds.get(p,(x*10-1,0.0))[1]
                        for p,x in zip(parameters,x0)], dtype=float)
        rng=np.random.default_rng(seed)
        estimates=[]
        for _ in range(int(bootstrap_reps)):
            synthetic=fitted+rng.choice(residual,size=n,replace=True)
            def pred_theta(theta):
                mm=copy.deepcopy(template); mm.parameters.update(dict(zip(parameters,theta)))
                sol=solve_ivp(mm.derivatives,(0.0,max(float(times.max()),1e-12)),
                              np.array(list(mm.species.values()),float),method=method,
                              t_eval=eval_times,rtol=1e-6,atol=1e-9)
                if not sol.success or sol.y.shape[1]!=len(eval_times):
                    raise RuntimeError("bootstrap ODE integration failed")
                return sol.y[obs_idx,pos]
            try:
                opt=least_squares(lambda th: pred_theta(th)-synthetic,x0,
                                  bounds=(lower,upper),max_nfev=int(max_nfev))
                if opt.success and np.all(np.isfinite(opt.x)):
                    estimates.append(opt.x)
            except Exception:
                continue
        diagnostics["bootstrap_replicates_successful"]=len(estimates)
        if len(estimates)>=max(10,int(bootstrap_reps)*0.5):
            arr=np.asarray(estimates)
            for j,p in enumerate(parameters):
                diagnostics["confidence_intervals"][p]=[
                    float(np.percentile(arr[:,j],2.5)),float(np.percentile(arr[:,j],97.5))]
        else:
            diagnostics["bootstrap_warning"] += " Too few bootstrap fits converged for percentile intervals."
    return diagnostics
