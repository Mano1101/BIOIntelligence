# Audit: hosted docking through NVIDIA NIM

Section 8 of CLAUDE.md: audit before new code.

## What was asked

MM downloaded 28 NVIDIA BioNeMo repositories and asked which could help this
application.

## What those repositories actually are

Measured by reading every LICENSE and README in the archive, without running
any of it:

- **25 of 28 need a CUDA GPU and downloaded model weights.** MM has no NVIDIA
  GPU, so none of them can run on his machine.
- **9 carry NVIDIA's non-commercial licence**: "only may be used or intended
  for use non-commercially... research or evaluation purposes only". MM says
  this application is for his own use, so that is not a bar for him, but it
  would be the moment he distributed it, and it is recorded here.
- **`cuik-molmaker`** (Apache 2.0) runs on CPU and is pip-installable, but it
  featurizes molecules for graph neural networks. This application trains
  none, so it has nothing to do yet.
- **`bionemo-agent-toolkit`** (Apache 2.0) is not GPU code at all. It
  documents NVIDIA's **hosted** NIM endpoints, which run on NVIDIA's machines
  and need only an API key.

That last one is the only thing in the archive this application can use now.

## What it gives that is genuinely missing here

CLAUDE.md section 10 lists "Docking validation and benchmarking" and
"Ligand-bound MD actually run (currently readiness-checked only)" as
outstanding. The Docking page can stage a pose and analyse interaction
chemistry, and it can check whether AutoDock Vina is on the PATH, but on a
machine without Vina installed it cannot dock anything at all.

DiffDock over NIM docks without a local engine or a GPU.

## What the API requires, read from the toolkit rather than assumed

- `POST https://health.api.nvidia.com/v1/biology/mit/diffdock`
- `Authorization: Bearer <NGC API key>`
- Body: `protein` (PDB, **ATOM records only** -- headers, water and HETATM
  must be stripped), `ligand`, `ligand_file_type` (`"txt"` for SMILES, not
  `"smiles"`; or `"sdf"`, `"mol2"`), and optional `num_poses` (<=100),
  `time_divisions` (<=20), `steps` (<=18), `save_trajectory`.
- Response: `status`, `details`, `ligand_positions` (ranked SDF strings,
  `[0]` best) and `position_confidence`, parallel to it.

## Assumptions checked rather than accepted

- *"The hosted and local endpoints are the same path."* They are not. Hosted
  is `/v1/biology/mit/diffdock`; local Docker is
  `/molecular-docking/diffdock/generate` with no `/v1/`. Only the hosted
  route is implemented here, because the local one needs Docker and a GPU.
- *"`ligand_file_type` takes `smiles`."* It does not. SMILES is `"txt"`, and
  the toolkit calls this out as a known mistake.
- *"A confidence score is comparable between runs."* The toolkit says scores
  "rank better within a response". Nothing here presents one as an absolute
  measure of binding.

## Where it goes

Not a new page. `NAV_ITEMS` has not grown for the last two features and a test
asserts it. Docking already owns this subject and already has an engine tab
for AutoDock Vina; DiffDock becomes a second engine beside it. Adding a tab
shifts tab titles, which are matched by position, so the page is re-exported
(CLAUDE.md section 7).

## Rules this must keep

The BiOmni integration (section 9a) established the shape, and this follows it:

- all traffic through `core_resources`, so the exact-host allowlist, HTTPS,
  timeouts, backoff and `Retry-After` apply; no second HTTP client;
- the key is read from the environment or passed by the caller, never written
  to disk and never compiled in;
- nothing is cached: a docking result belongs to the user's own run;
- the result is labelled as an external service's, with the endpoint named;
- offline mode must not reach for it at all.

## What this does not do

It does not make this application a docking validator. A pose from DiffDock
is a prediction; `limitations` on the result says so, and the existing
interaction-chemistry tab remains the only thing here that measures anything
about a pose.
