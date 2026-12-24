# Security

BIOINTELLIGENCE runs on a researcher's own machine, on their own data. The
threats that matter are therefore mostly about files and programs it is
pointed at, not about a server under attack.

## What the application does with your data

- Projects, sequences, analyses and provenance live in a SQLite database in
  the project folder you choose. Nothing is uploaded.
- Reference data downloads go to the data folder you choose at install time,
  with a manifest beside the files recording what is installed.
- Network access happens only when a feature needs it — a database lookup, a
  literature search, a structure download — and the module says which service
  it is calling. There is no telemetry and no background reporting.

## How untrusted input is handled

Every file you open is untrusted input, including one from a public database.

- **Paths.** File paths are resolved and checked before use; archive members
  are checked before extraction so an entry cannot write outside the folder
  it is extracted into.
- **Subprocesses.** External tools are run with an explicit argument list,
  never by building a shell command string. Nothing a file contains can
  become a shell argument.
- **Parsers.** Structure, sequence, variant and image parsers validate before
  they compute, and report what they rejected rather than guessing. A record
  that does not parse is reported, not silently skipped.
- **No unsafe deserialisation.** The application does not unpickle files it
  did not write.
- **Crash containment.** Two libraries in this stack can abort the process
  rather than raise: Open Babel imported before RDKit, and PLIP imported
  after certain other libraries. Both are contained — the import order is
  fixed deliberately, and PLIP is run in a separate process so a crash in it
  cannot take the application down.

## Credentials

The application asks for an API key only where a service requires one. Keys
are stored in the local configuration, not in project files, and are never
written into exported reports or analysis records. If you share a project
folder, it carries no credentials.

## Network and offline use

Every edition can run offline for the work its data pack covers. Where a
feature needs the network it says so before it reaches for it, and it
reports a failure as a failure rather than substituting a default. Rate
limits and terms of service of public databases are respected; where a
service asks for an identifying user agent, the application sends one
carrying its version.

## Reporting a problem

If you find a security problem, write to the maintainer directly rather than
opening a public issue, and include what you did, what happened, and what you
expected. A problem that lets a crafted input file write outside its folder,
run a command, or exfiltrate data is the kind this project most wants to hear
about.

## What this is not

This application is not a biosecurity screen, not a clinical system, and not
audited software. It handles research data on a workstation. Do not use it
where a regulated system is required.
