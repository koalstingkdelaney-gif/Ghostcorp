# Revenue pipeline dry run (offline simulation)

**Status: IMPLEMENTED · TESTED LOCALLY (16 tests in `tests/test_revenue_pipeline_dryrun.py`) · OFFLINE ONLY · SENDS NOTHING**

`scripts/revenue_pipeline_dryrun.py` runs the whole agency revenue loop
end to end, over a throwaway SQLite database, for a simulated number of
business days. It uses the real modules, so it shows how they behave
together before anything is connected to a mailbox, Supabase or a payment
provider.

## What it is not

- **It sends nothing.** There is no email provider in it. `mark_sent` records
  a *simulated* send with a fake provider id (`dryrun-sent-NNNNNN`). The Gmail
  draft payload (`gmail_bridge.draft_payload_for_touch`) is built to prove the
  draft would pass the send guard, then thrown away. It is never submitted.
- **It uses no network.** A socket guard blocks `connect`, `connect_ex`,
  `create_connection` and `getaddrinfo` for the whole run. The report shows
  how many connections were attempted, which should always be 0.
- **It never touches the live database.** It refuses to start (exit code 2) if
  any `SUPABASE_*` variable is set, or if `DATABASE_URL`, `POSTGRES_URL*`,
  `PGHOST`, `PGPASSWORD` or `PGDATABASE` is set to anything other than an
  `sqlite…` URL. The database is a new file in a temporary directory, which is
  deleted afterwards.
- **"Approval" is fake.** Drafts are approved by the pseudo-owner
  `dryrun-owner` so the loop can run unattended. Real touches are approved
  only by the real owner, by name, in the approval queue.
- **Every business is fictional.** Leads are named like
  `Meadow Roofing (sample #001)` and use reserved documentation domains only:
  subdomains of `example.com` and `example.org`, or names under `.test`.
  The sample sender address is
  `PO Box 0000, Sample City, IN 00000 (SAMPLE ADDRESS - DRY RUN ONLY)`.
  (The build brief proposed `PO Box 0000, Example City, IN 00000`. The
  sequencer's placeholder guard refuses any footer address containing
  "example", which is correct, so the dry run uses an address that passes
  the guard but is still clearly marked as a sample. A test pins both facts.
  The real owner's postal address is still needed before any live sending.)

## The simulated day

For each business day (Saturdays and Sundays are skipped):

1. **Inbox, 09:00.** Simulated replies arrive as Gmail `users.messages.get`
   (format `full`) messages, with base64url parts, quoted original text and
   realistic headers (`X-Failed-Recipients` on bounces, `Auto-Submitted` on
   auto-replies). Yesterday's messages are fed in again, as an overlapping
   search window would return them, plus an occasional unrelated newsletter.
   `gmail_bridge.triage_inbox_batch` matches them to leads by thread, skips
   repeats and unmatched mail, then for each match:
   `reply_triage.apply_triage` (suppresses opt-outs and bounces, writes the
   audit log) and `SqliteRevenueStore.record_reply` (stops the sequence).
   An `interested` reply opens a deal (`upsert_deal`, stage `replied`) and a
   booking-reply draft (`deal_pipeline.booking_reply`; never sent).
2. **Deals, 09:30.** Scheduled deal steps run through
   `deal_pipeline.advance`, mirrored to the store with `set_deal_stage`:
   demo booked, then proposal (`proposal_for_deal`), then won or lost. A won
   deal gets `deal_pipeline.invoice_draft` and `create_invoice_draft`. The
   invoice stays a draft with no checkout link and charges nothing.
3. **Outreach, 10:00.** `outreach_sequencer.plan_due_touches` plans the day's
   drafts (cap 25, at most one per domain per day, follow-ups first, footer
   required). Each draft is saved (`save_draft`), queued in the
   `ApprovalQueue`, approved there by `dryrun-owner` against the reviewed
   content hash, checked with `assert_sendable`, approved in the revenue
   store, and recorded as sent (simulated). A seeded random draw then decides
   whether and when that recipient replies.
4. **End of day, 18:00.** `revenue_metrics.daily_rollup` counts the day,
   `upsert_metrics_day` stores it, and `health_flags` runs on the day and on
   the running total. If the running total asks for `pause_sending`, the day
   is listed under "days where sending would pause". With `--honor-pause`,
   no touches go out the next day.

Auto-replies stop the sequence (the sequencer is conservative) but are not
counted as replies in the metrics. Bounces and opt-outs are counted in their
own columns. An opt-out also counts as a (non-positive) reply.

## Reply rates

Per simulated send, before `--reply-rate-scale`:

| Outcome | Rate | Note |
|---|---|---|
| bounce | 2% | first touches only (a bad address bounces once) |
| opt-out ("stop") | 0.5% | |
| auto-reply | 3% | |
| interested | 1% | becomes a deal |
| not now | 1% | |

Deal conversion defaults (constructor arguments of `DryRunConfig`):
interested to demo 60%, demo to proposal 75%, proposal to won 40%.
These are assumptions for the simulation, not forecasts.

## Usage

```
python scripts/revenue_pipeline_dryrun.py                # 15 business days, seed 7, 200 leads
python scripts/revenue_pipeline_dryrun.py --json         # full report, incl. per-day rollups
python scripts/revenue_pipeline_dryrun.py --days 30 --leads 300 --reply-rate-scale 3
```

| Flag | Default | Meaning |
|---|---|---|
| `--days` | 15 | business days to simulate (3 weeks) |
| `--seed` | 7 | RNG seed; the same seed gives identical output |
| `--leads` | 200 | number of fictional leads |
| `--reply-rate-scale` | 1.0 | multiplies every reply rate |
| `--daily-cap` | 25 | sends per day; values above 25 are refused |
| `--start` | 2027-01-04 | first simulated day |
| `--honor-pause` | off | skip the next day's sends after a `pause_sending` flag (the day's own flags or the trailing 7-day window, as in the app; the simulation has no resume step) |
| `--json` | off | print the full JSON report |

From Python: `run_simulation(DryRunConfig(...), db_dir=path, environ={})`
returns the report and keeps the database at `path/dryrun.db` for inspection.

## Sample output (defaults)

```
=== Revenue pipeline DRY RUN (DRY RUN - simulated, nothing was sent) ===
Period: 2027-01-04 .. 2027-01-25 (15 business days), seed 7, 200 fictional leads, reply-rate scale 1.0

Sends (simulated): 375  by touch {'1': 180, '2': 124, '3': 71}  max/day 25 (cap 25)
Drafts planned 375, approved by dryrun-owner 375, passed assert_sendable 375
Sequences: {'active': 94, 'completed': 71, 'stopped': 15}
Replies by label: {'auto_reply': 11, 'bounce': 1, 'interested': 1, 'not_now': 4, 'stop': 1}
Inbox: 36 seen, 1 unmatched, 17 already processed
Suppressions: {'hard_bounce': 1, 'opt_out': 1}
Deals by stage: {'replied': 1}
Demos 0, proposals 0, wins 0, invoice drafts 0 ($0)
MRR: $0/month {}; weighted open pipeline $44.8
Health flags fired (days): {'bounce_rate_high': 1, 'opt_out_rate_high': 1, 'reply_rate_sample_too_small': 15}
Final flags: reply_rate_at_or_above_benchmark (info)
Days where sending would pause: 1

SAFETY: real emails sent = 0; Gmail API calls = 0; network connections attempted = 0 (network used: False); Gmail draft payloads built but never submitted = 375; database = temporary SQLite file.
```

What this shows: at 25 sends a day and a 1% interested rate, three weeks
produce about one interested reply, and it arrives too late for a demo inside
the window. One opt-out on a 25-send day trips that day's opt-out flag, and so
counts as a day where sending would pause, exactly as the app's pause check
would (the day's own flags OR the trailing 7-day window; the 7-day totals stay
under the thresholds here). A longer, hotter run
(`--days 30 --leads 300 --reply-rate-scale 3`) carries deals through to won
deals and invoice drafts, and also trips the cumulative opt-out and bounce
flags, which would pause sending.

## Invariants the tests check

- No lead gets more than 3 sent touches, and touch numbers run 1, 2, 3 in order.
- No touch is recorded as sent after that lead's first reply of any kind
  (stop, bounce, auto-reply, interested, not now). Every stopped or bounced
  address ends up suppressed.
- The daily cap holds (7 in one test; 25 by default; above 25 is refused).
- Every sent touch has `footer_present`, `approved_by = dryrun-owner`, an
  approval time, the opt-out line and the sample postal address. Every queue
  row is approved by `dryrun-owner`.
- Lead addresses use reserved documentation domains only.
- The same seed gives byte-identical JSON; another seed gives a different one.
- Scaling reply rates up fires `opt_out_rate_high` (daily and cumulative) and
  pause days. Scale 0 fires neither. `--honor-pause` sends nothing on paused days.
- With 100% conversion, won deals equal invoice drafts, every invoice is a
  draft with no checkout link, and metric revenue equals the invoice total.
- The script refuses `SUPABASE_*` and non-sqlite database URLs, the CLI exits 2,
  and the socket guard blocks connections and restores `socket` afterwards.
