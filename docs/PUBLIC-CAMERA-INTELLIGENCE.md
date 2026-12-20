# Public Camera Intelligence

## Status

**Implemented in code, not yet deployed or populated.** The backend now has a
provenance-aware ALPR catalogue and bounded geographic read API. It does not
yet perform scheduled nationwide imports, provide a user-facing map, or request
background location permission.

## Data source

The initial national source is the public DeFlock/OpenStreetMap GeoJSON
published by FlockHopper:

- Dataset page: https://dontgetflocked.com/data
- Current download: https://data.dontgetflocked.com/cameras.geojson.gz
- Required attribution: "Camera locations: DeFlock volunteers and OpenStreetMap
  contributors (ODbL), via FlockHopper (dontgetflocked.com)."

The publisher says the feed is refreshed daily and contains community-mapped
ALPR points. Its December 18, 2026 page reported 148,948 mapped cameras. This
is a count of mapped records, not a verified count of active cameras. The
publisher explicitly says the map is incomplete. Keep Flock-manufacturer
records distinct from ALPR records with unknown or other manufacturers.

The data is under the Open Database License (ODbL). Any public map, export,
or adapted database must retain attribution and comply with ODbL share-alike
requirements. Review the license before redistributing a combined database.

## API

- `GET /api/v1/cameras`: owner-authenticated, read-only catalogue; public distribution is disabled pending review.
- `GET /api/v1/cameras?south=...&west=...&north=...&east=...`: bounding-box
  query for viewport-based map loading.
- `POST /api/v1/cameras/import`: owner-authenticated batch upsert; maximum
  500 records per request.

Each record preserves source ID, source name and URL, coordinates, camera type,
manufacturer, operator, direction, confidence, source edit date and import time.
The source edit date is not a field-verification date. Re-importing the same
source ID updates that record rather than duplicating it. Imports are audited.

## Confidence and safety rules

- `official_record` is an owner-supplied claim that the source is an official record; it is not independently checked and does not prove the camera is still operating.
- `community_confirmed` is an owner-supplied claim that a community contributor reported seeing it; it is not independently checked and does not prove the device is powered on or connected.
- `reported` and `unverified` remain visibly uncertain.
- Never infer a camera is absent because no point appears on the map.
- Do not expose private camera feeds, plate reads, vehicle identities, or
  access credentials.
- The catalogue stores public camera-location data only. It does not store
  visitor GPS, route history, license plates, images, or background location
  traces.

## Remaining work

1. Add a scheduled, checksum-recorded importer for the published GeoJSON feed.
2. Map source tags into normalized Flock / other ALPR / unknown categories.
3. Add data snapshot metadata, import counts, rejected-record reports and
   freshness monitoring.
4. Add a map page to the existing site using viewport-based API requests.
5. Add foreground-only device location with explicit permission, a clear
   on/off control, and no persistence of the user's location by default.
6. Add offline map caching with a visible dataset timestamp.
7. Test the UI and permission flow on the user's Meta Quest 3 and phone.

No deployment or live location capability is claimed until those steps are
implemented, configured and verified.
