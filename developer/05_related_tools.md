# 05 · Related tools: AiiDA, REANA and Snakemake

> **Key idea.** Workflow and provenance platforms already exist. **AiiDA** records the full provenance graph of
> simulations in computational materials science, and **REANA** (CERN) runs containerised analysis workflows on
> shared clusters for reproducible particle physics. aCtive borrows their ideas (provenance, containers, declared
> inputs and outputs) but not their infrastructure: its users are a small group working on laptops and MSU HPCC, with
> a language model as the interface, and it must work with no server and no administrator. **Snakemake** needs no
> server and is the closest fit; it is the natural tool for *multi-step pipelines*, which aCtive does not have yet.
> The choice is revisited when a tool becomes worth what it costs.

## AiiDA

[AiiDA](https://aiida.net/) ("Automated Interactive Infrastructure and DAtabase for Computational Science") is a
Python workflow management system with automatic provenance tracking: *"every input, calculation, and output is
tracked automatically"* as nodes of a graph. Its [ecosystem](https://aiida.net/ecosystem/) includes 100+ plugins for
simulation codes (Quantum ESPRESSO, VASP, CP2K, …), schedulers and transports, AiiDAlab (Jupyter applications),
Materials Cloud (sharing provenance graphs) and `aiida-shell` (wrapping any executable). It submits to SLURM, PBS,
SGE and LSF over SSH. A full installation runs a database, a message broker and a daemon (lighter set-ups exist in
recent versions).

## REANA

[REANA](https://reana.io/) is CERN's *"reproducible research data analysis platform"*, which runs *"containerised
data analysis pipelines on remote compute clouds"* ([docs](https://docs.reana.io/)). An analysis is described in a
`reana.yaml` (inputs, workflow, outputs) in CWL, Serial, Yadage or Snakemake; each step runs in a container image. It
runs on Kubernetes with Kubernetes, HTCondor or Slurm backends, and users submit with `reana-client` to an instance
such as `reana.cern.ch`, with an access token.

## Snakemake

[Snakemake](https://snakemake.readthedocs.io/) is a Python workflow manager. A `Snakefile` lists **rules**, each with
its input files, output files and command; Snakemake builds the dependency graph from the file names and runs only
what is missing or out of date. It installs with conda or pip and needs no server; a rule can run in its own conda
environment or container (Apptainer), and the same workflow runs on a laptop or submits its jobs to SLURM through an
executor plugin. REANA accepts Snakemake workflows directly.

Unlike AiiDA and REANA, Snakemake costs almost nothing to install, so the infrastructure argument below does not
apply. aCtive does not use it **now** because:

- **Most requests are one step.** A plot, one ePump update, one L2 run: there is no graph to manage, and a `Snakefile`
  would only wrap a single command.
- **The model adapts each run to the request.** The model writes one short configuration file per request, and the
  user reads and edits it. A fixed rule file fits repeated, well-defined chains better than one-off questions.
- **HPCC is reached from the laptop.** aCtive runs ePump on HPCC through one SSH connection from the user's
  computer. With Snakemake's SLURM executor, the workflow itself would run on HPCC, with Snakemake installed there.

It becomes the right tool for **defined multi-step pipelines that are run again and again**, where "rerun only what
changed" pays off. Examples:

- the same analysis for every variant of a fit (CT25NNLO, CT25pd, CT25FlatP, …): ePump update → L2 → figures, one
  branch per variant;
- L2 sensitivity of many sets, flavors and Q values, followed by summary tables and figures;
- the K-factor recipe of `src/experimentsDB/KineticCuts/` (planned as `recipes/kfactor/`).

The plan, if a pipeline like these appears: keep the drivers as they are and let each Snakemake rule call an
`active-*` command through `active-memory exec`, so every step is still recorded in the memory and the work log. The
pipelines would live in their own folder (`recipes/`), with their own skill, and the model would fill in their
configuration instead of writing the rules each time. Snakemake would be an optional dependency of that skill only.

## What aCtive takes from them

| Idea | In AiiDA / REANA | In aCtive |
| --- | --- | --- |
| Provenance of every result | Provenance graph (AiiDA) | Run records with inputs, outputs and SHA-256; work log |
| Declared inputs and outputs | `reana.yaml` | The configuration file of each run (`plot.json`, `analysis.in`), kept in the work log |
| Fixed software environment | Container per step (REANA) | ePump's Apptainer image, recorded by SHA-256; conda environment |
| Do not repeat work | Caching (AiiDA) | `find-same` before an ePump analysis |
| Share results | Materials Cloud, REANA instances | `share` / `export` of chosen records (first step) |

## Why aCtive does not use them now

1. **Infrastructure.** AiiDA's full set-up needs a database, a message broker and a daemon per user; REANA needs a
   Kubernetes instance run by a site and accounts on it. aCtive must install with a git clone and a conda environment
   on a laptop, and run on MSU HPCC through plain SSH and SLURM, without asking anybody to run a service.
2. **The interface is a language model.** aCtive's users ask in plain language and the model writes a short input
   file. A workflow engine would add a second layer of definitions (WorkChains, `reana.yaml`) that the model and the
   user would both have to maintain, for workflows that are mostly one step (one plot, one ePump run).
3. **Domain.** AiiDA's plugins and data types are for materials science codes; there are none for LHAPDF, `.pds`
   tables or ePump, so all would have to be written. REANA is closer to HEP but is designed for large pipelines on
   CERN-like clusters.
4. **Records people can read.** aCtive's memory is plain JSON and folders that travel with the project. Anyone can
   read a work log without installing anything, which matters for advisors and collaborators.
5. **Size of the problem.** The current analyses fit a provenance record per run. A graph database pays off with long
   chains of dependent calculations, which aCtive does not run yet.

## When to reconsider

- **Long chains of dependent runs** (a fit → ePump updates → L2 → figures, repeated for many variants): AiiDA's
  provenance graph, or `aiida-shell` around ePump's container, becomes worth it.
- **Publication-grade reproducibility** of a full analysis, or a group REANA instance: export an aCtive project as a
  `reana.yaml`, since the run records already hold the inputs, commands and container images.
- **A shared knowledge base** of many users: the exported records could be loaded into either system.

The design keeps this open: every record already has what an export needs (inputs with checksums, the command, the
image and its SHA-256, the outputs).
