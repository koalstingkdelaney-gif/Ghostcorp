# Source access matrix — 2026-12-05

| Source | What | Authorized route / limits | Implementation status |
|---|---|---|---|
| Arena website | Comparisons, rankings | Human access; [terms](https://help.arena.ai/articles/5629909088-terms-of-use) prohibit automated query/scraping; permission required for exceptions. | No adapter. |
| Arena API | Inference, key-accessible model list, not a leaderboard feed | [Official API](https://platform.arena.ai/docs/api), key and funding/terms; spending approval required. | Not connected. |
| Arena released datasets | Partial preference data | [Policy](https://arena.ai/blog/policy); review dataset-specific license, access and privacy. | Not imported. |
| Hugging Face Hub | Model metadata and repositories | [Official Hub API](https://huggingface.co/docs/hub/api), rate limits and repository-specific terms. | Not connected; sandbox network restricts direct Hugging Face access. |
| GitHub | Repository metadata | GitHub API and repository license; quotas/permissions. | Research only; no catalog adapter. |
| Ollama | Local inventory/inference | Official local API; explicit configuration, machine resources and model licenses required. | Owner-gated local inventory adapter and existing gateway; adapter tested with mocks/local fake only, no real daemon or inference verification. |
| Independent provider APIs | Inference | Official contracts/keys, approval, limits, privacy and cost checks. | None connected by registry. |

Do not assume that public access implies permission for automated collection, commercial use, model download, or free execution. The GitHub community snapshot mentioned in the mandate is third-party, not an official feed; independently confirm provenance, rights and permission before use.
