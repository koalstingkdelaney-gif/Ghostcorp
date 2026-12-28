# Global GitHub discovery dataset

This is the human-readable companion to `GITHUB-GLOBAL-DATASET-CATALOGUE.json`.

## What this is

A structured, growing catalogue of public GitHub repositories owned by **any GitHub user or organization**, discovered through global repository searches. It is not limited to GhostCorp's own repositories.

The first discovery pass includes cross-domain open dataset indexes, geospatial sources, social-impact data, neuroscience/psychophysiology catalogs, public-health research references, government open-data ETL software, humanities corpora, network-science datasets, and research-data portal software.

## What this is not

It is not an export of all GitHub. GitHub's search is query-based, rate-limited, and capped per query. Search results cannot prove that every relevant repository was found. It is also not permission to copy every dataset linked from a repository.

## Dataset policy

- Keep a source registry with repository URL, owner/repository, category, description, license evidence, last-updated date, discovery query, review status, and provenance.
- Treat repository license and underlying dataset license as separate things.
- Store metadata and source links first. Download/mirror data only after dataset-level license, privacy, consent, provenance, and commercial-use review.
- Quarantine code and archives. Never execute a discovered repository as part of discovery.
- Preserve attribution, notices, version identifiers, hashes, source URLs, and retrieval dates.
- Prefer official, maintained, machine-readable source APIs for actual data ingestion where available.
- Keep sensitive health, neural, location, and personal data out of public business datasets unless a lawful, ethical, explicitly approved research basis exists. No private-person dossiers, covert tracking, or sensitive-trait inference.
- Mark every record as candidate, approved, rejected, stale, or integrated. Candidate is not an endorsement.

## Initial source set

See the JSON file for nine records and individual review notes. The highest topical match for the recent religion/spirituality physiology workstream is EEGDash, but its individual datasets have separate access, consent, and reuse terms.

## Next ingestion stages

1. Expand global discovery across each subject taxonomy with multiple query families and paginated results.
2. Inspect repository metadata, README, license files, dataset cards, data dictionaries, and source links.
3. Resolve each dataset's license and terms independently.
4. Select a small, lawful, high-value sample for ingestion.
5. Build reproducible importers with checksums, schema validation, provenance, and rollback.
6. Keep raw source data, normalized records, and derived analysis separately versioned.
7. Add scheduled refresh only for sources with documented access and stable rate limits.

## Current verification boundary

This is an initial metadata catalogue committed to a feature branch. No full dataset payloads were downloaded, no external repositories were cloned or executed, no source data was copied into GhostCorp, and no live ingestion pipeline was implemented or deployed.
