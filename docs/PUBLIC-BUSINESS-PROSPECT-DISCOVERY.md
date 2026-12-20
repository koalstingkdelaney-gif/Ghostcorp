# Public business prospect discovery

## Implementation

The owner-gated `POST /api/discovery/openstreetmap` endpoint can request one
small OpenStreetMap Overpass extract for an exact city and US state. It reads
business names, category tags, published business phone numbers, published
website/contact URLs, OSM object IDs, and the OSM database timestamp. It does
not crawl linked websites, harvest additional contact details, submit forms,
or contact businesses.

The default limit is 50 records and the hard limit is 50. Each worker permits
one query every 15 minutes. The fixed provider endpoint is
https://overpass.private.coffee/api/interpreter. The adapter sends an
identifying User-Agent, uses HTTPS without redirects, has a 25-second timeout,
and caps response size at 2 MiB. Provider availability, terms and fair-use
limits can change. Do not increase cadence or batch size without reviewing
the current provider terms.

## Data and consent

Prospects may be stored without email. The CRM keeps a nullable email, public
phone, contact URL, preferred public channel, source URL, collection time,
OSM object provenance, and a stable deduplication key. Missing details remain
missing; no placeholder email is generated. Publicly listed contact details
are not marketing consent. Every imported OSM prospect begins with
`contact_permission=not_recorded`; outbound communication remains disabled.
Explicit opt-outs are persisted in email and prospect suppression tables.

## Licensing and attribution

OpenStreetMap data is made available under the Open Database License (ODbL)
1.0. The endpoint response includes the required attribution string:
`© OpenStreetMap contributors, ODbL 1.0`. Any UI or export that displays this
data must keep attribution visible and include a link to
https://www.openstreetmap.org/copyright. Public database redistribution must
also comply with ODbL share-alike requirements where applicable.

## Verification and limitations

Tests use mocked HTTP responses. They verify query bounds, owner authorization,
URL validation, response limits, source provenance, opt-out suppression,
deduplication, and legacy SQLite migration. Passing tests do not establish
that the live provider is currently available or that any prospect has been
independently qualified.

This endpoint is manually invoked by an owner. It is not a scheduled 24/7
discovery worker, does not generate leads outside the requested city, does
not send outreach, and does not prove customers or revenue. The current API
still requires production host configuration and a persistent database
before CRM records survive real deployments.
