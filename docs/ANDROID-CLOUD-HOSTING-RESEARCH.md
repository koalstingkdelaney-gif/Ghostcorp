# Android Cloud Hosting Research: Free-First Evidence Register

Research snapshot: 2026-12-29. This is a provider-screening record, not an endorsement or proof that a free account has been activated.

## Requirement

Find a browser-accessible Android environment that uses actual hosted compute, can run GhostCorp/Spectre APK builds, and has a genuinely free allowance. Distinguish:
1. Physical Android device: real handset hardware in a remote lab.
2. Hosted Android emulator: Android guest running on a cloud VM/container with allocated CPU/RAM; useful for app development, but not a physical phone.
3. Local emulator: consumes the user's own device/PC compute and does not meet the cloud-hosting requirement.

For each candidate record hardware class, hosted compute evidence, browser control, APK upload/install, persistence, ADB/automation, free allowance, card requirement, idle/retention behavior, terms, privacy, API availability and last verification date.

## Search method

Use ordinary public search operators to locate product documentation and terms:
- site:vendor.example Android emulator browser free tier
- site:vendor.example "real device" Android browser testing free
- site:vendor.example Android device farm pricing
- site:github.com Android emulator Codespaces KVM
- intitle:Android emulator cloud browser APK upload
- inurl:pricing Android real device testing free
- filetype:pdf Android device farm pricing terms

Search official product docs, pricing, terms, FAQ and engineering repositories. Cross-check vendor claims against technical evidence. Do not search for exposed API keys, passwords, session cookies, private dashboards, vulnerable hosts or other secrets. Do not automate signups or consume trial minutes without owner approval.

## Candidate evidence

### Emuly in GitHub Codespaces
URL: https://github.com/codewarnab/emuly
- Class: hosted Android emulator, not physical phone.
- Public project claims it creates an Android emulator inside the user's GitHub Codespace; browser control plus ADB/scrcpy; KVM hardware acceleration; paused/idle state retention; MIT license.
- Claimed free resource basis: consumes the user's own Codespaces hours. GitHub's current official personal-account allowance is 120 core-hours and 15 GB-month storage on Free, or 180 core-hours and 20 GB-month on Pro. These are core-hours, not wall-clock hours; a 4-core Codespace consumes four core-hours per active hour. Emuly's own README separately estimates about 30 wall-clock hours/month on Free and 45 on Pro, which is consistent with a 4-core configuration but depends on the chosen machine type and storage use. Organization accounts do not receive the personal-account free Codespaces quota.
- Why it matters: clearest candidate found tying Android execution to an identifiable hosted compute allocation rather than a short device-farm trial.
- Risks/limits: emulator, not physical handset; KVM availability and nested virtualization must be verified in the actual Codespace. It consumes the user's GitHub allowance and may have storage/retention constraints. GitHub documents that Codespaces are isolated VMs and that forwarded ports can be public if explicitly configured; keep control ports private. Review install scripts, requested OAuth scopes, container privileges, exposed ports and network bindings before authorizing. Emuly's self-host guide states its self-host API is unauthenticated and must remain loopback-only or be placed behind an authenticated private access layer; do not expose that mode directly to the internet.
- Status: DISCOVERED; NOT INSTALLED; NOT SECURITY REVIEWED; NOT VERIFIED IN GHOSTCORP.
- Evidence: project README and self-host guide, retrieved 2026-12-29; GitHub official [included usage table](https://docs.github.com/en/billing/reference/product-usage-included), [Codespaces billing](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces), and [Codespaces security](https://docs.github.com/en/codespaces/reference/security-in-github-codespaces).

### TestMu AI real-device cloud
URL: https://www.testmuai.com/real-device-cloud/
- Class: physical Android/iOS device farm, according to vendor product page.
- Public page claims five live real-device sessions per free account per month, each up to two minutes, no credit card; intended for QA/exploratory testing.
- Useful for short compatibility checks, not persistent hosting.
- Status: DISCOVERED; FREE QA ALLOWANCE CLAIMED; NOT ACCOUNT-VERIFIED.

### Bugasura Device Farm
URL: https://bugasura.io/platform/device-farm/
- Class: physical devices in a remote lab, according to vendor page.
- Public page claims free live testing, browser access, no local installation and APK/AAB upload for Android.
- Verify session duration, concurrency, account limits, availability, data retention, device model and current free-plan terms before depending on it. Free access is not proof of a permanently reserved phone.
- Status: DISCOVERED; FREE CLAIM PUBLISHED; LIMITS REQUIRE ACCOUNT/TERMS VERIFICATION.

### Google Firebase Test Lab
URL: https://firebase.google.com/docs/test-lab
- Class: cloud-hosted physical and virtual device testing; not a persistent remote phone.
- Candidate only. Current free quotas, billing account requirements, device-minute quotas and project restrictions must be checked in official pricing before use.
- Status: RESEARCH CANDIDATE; CURRENT FREE QUOTA NOT VERIFIED IN THIS REVIEW.

### AWS Device Farm
URL: https://aws.amazon.com/device-farm/pricing/
- Class: physical-device testing.
- Official pricing page currently describes a one-time 1,000 device-minute free trial, then pay-as-you-go charges. Trial capacity, not a permanently free device host.
- Status: NOT A PERMANENT FREE HOST; TRIAL ONLY.

### Railway Android Cloud template
URL: https://railway.com/deploy/android-cloud
- Class: hosted Android 15 emulator with browser console and persistent volume.
- Public template documentation describes APK install/upload and persistent storage.
- Railway compute is billed under Railway plan/usage terms; no evidence found that the Android workload itself is permanently free. Do not deploy until cost and billing behavior are checked.
- Status: TECHNICALLY RELEVANT; FREE HOSTING NOT ESTABLISHED.

### Gologin Cloud Android
URL: https://support.gologin.com/en/articles/18182820-what-is-cloud-android
- Class: vendor describes real Android 15/16 devices.
- Public support page describes one five-minute total trial session for qualifying Google signups; paid plan access otherwise.
- Status: REAL-DEVICE TRIAL; NOT A FREE HOST.

### DeviceFarm.io
URL: https://devicefarm.io/android-cloud-phone
- Class: vendor claims physical Android hardware.
- Public page describes five minutes on one phone without a card, then paid minute-based and subscription pricing.
- Status: REAL-DEVICE TRIAL; NOT A FREE HOST.

## Current decision

1. Evaluate Emuly first as the free-first hosted compute candidate, because the compute allowance is tied to an identifiable Codespaces account quota. Do not describe it as a physical phone.
2. Use TestMu AI or Bugasura only for short real-device compatibility checks, subject to current terms and account verification.
3. Do not deploy the Railway template until the cost estimate is confirmed.
4. Do not treat short trial minutes as a 24/7 node or business runtime.
5. No account signup, OAuth grant, Codespace creation, deployment, billing enablement or trial consumption is authorized by this research document.

## Integration path for GhostCorp

- Add an android_worker capability manifest with class HOSTED_EMULATOR or PHYSICAL_DEVICE_FARM; never collapse the two.
- Use a short-lived isolated worker per task. No shared personal Google account or owner credentials in the worker.
- Build APKs in CI; store signed artifacts in private artifact storage and verify checksums before install.
- Keep device control owner-visible. Owner performs Google sign-in/MFA directly; Jarvis receives only an approved task handle and redacted action results.
- Restrict ADB and device-control endpoints to an authenticated private tunnel. Never expose an unauthenticated ADB port or debugging bridge to the public internet.
- Apply per-run CPU, memory, duration, storage, network and concurrency limits. Stop idle workers and delete ephemeral data according to retention policy.
- Emit Nexus evidence: provider, device class, Android version, worker image/version, APK hash, test suite/version, start/end timestamps, outcome, logs/artifact references and cost/quota consumed.
- Begin with APK install, launch, health check, screenshot evidence and uninstall/cleanup. Do not use the device farm for account farming, engagement manipulation, verification evasion or unauthorized access.

## Open verification tasks

- Inspect Emuly source and install scripts, dependencies, OAuth scope, port exposure, Docker capabilities, KVM assumptions, storage and retention.
- Verify current GitHub Codespaces included hours and storage allowance from official GitHub documentation.
- Verify TestMu and Bugasura current terms, free limits, supported Android models and APK-upload requirements.
- Run a controlled proof of concept only after owner approval: create one Codespace, boot one emulator, install a test APK, run a small smoke suite, record compute consumption and stop/delete the environment.


## Expanded discoveries: additional Android runtime classes

### Spawndroid
URL: https://spawndroid.io/pricing/
- Class: hosted Android container on ARM64 server hardware; neither a physical handset nor a conventional virtual-device emulator.
- Current public Hobby plan: $0/month, no card, one parallel runner, 60 device-minutes/month; API/CI allowance capped at 30 minutes, 15-minute session cap, three-minute idle stop, 2 GB build storage and seven-day build history.
- Supports APK upload, browser interaction and hosted Appium 3 endpoint. Unused minutes do not roll over; new sessions stop when the allowance is exhausted.
- Best use: low-volume automated APK smoke tests on native ARM64 Android userspace.
- Status: DISCOVERED; FREE PLAN AND LIMITS PUBLISHED; NOT ACCOUNT-VERIFIED OR TESTED.
- Evidence: vendor pricing page, retrieved 2026-12-29.

### Ephemeral Phone
URL: https://ephemeralphone.org/
- Class: self-hosted remote Android runtime using a replaceable browser client; reference deployment uses Cuttlefish and WebRTC.
- Control plane issues short-lived access tickets; runtime agent stays beside the Android runtime; ADB/runtime ports remain private.
- The default mock runtime can exercise the API and audit path without actually launching Android. A real runtime requires compatible owner-controlled compute.
- Best use: architectural reference for a future GhostCorp remote Android control plane and browser handoff.
- Status: DISCOVERED; SELF-HOSTED PROJECT; NO GHOSTCORP HOST OR RUNTIME CONNECTED.
- Evidence: official project site and architecture summary, retrieved 2026-12-29.

### Self-hosted physical Android device farms
Two projects show a route to real physical hardware without buying a commercial device-cloud subscription, provided someone already owns and contributes Android phones:
- https://github.com/kimyeongseong/qa-device-farm — FastAPI + ws-scrcpy; USB-connected real devices, browser dashboard, device leases, CLI/CI and mocked tests. MIT license notice is published. This is a host-your-own lab, not free hosted hardware.
- https://github.com/rdh073/phone-remote — browser fleet console using scrcpy streams over a private Tailscale/Headscale network; avoids public ADB exposure.
- Best use: community/volunteer node model later, with explicit device owner consent, per-device enrollment, visible sessions, leases, revocation and audit.
- Status: DISCOVERED; NOT INSTALLED OR SECURITY REVIEWED; NO PHYSICAL DEVICES ENROLLED.

### Phonebox
URL: https://github.com/pfurpass/phonebox
- Class: self-hosted multi-tenant Android emulator cloud using Docker Android containers, KVM, noVNC browser streaming, APK upload, user quotas and device lifecycle workers.
- Requires Linux host with KVM/nested virtualization, Docker/Podman and a public hostname/TLS for production. It does not supply free host compute.
- Security review point: backend mounts the Docker socket, which is effectively host-root access. The project documents a socket-proxy hardening overlay; this is still a privileged control plane and requires careful isolation.
- Best use: reference implementation for a future self-hosted emulator pool, not a free hosted resource.
- Status: DISCOVERED; SOURCE/ARCHITECTURE REVIEW NEEDED; NOT INTEGRATED.

### Google Android Emulator Container Scripts
URL: https://github.com/google/android-emulator-container-scripts
- Class: containerized Android emulator on a Linux host.
- Requires Docker, ADB and KVM. Nested virtualization is required on cloud VMs; performance can be reduced.
- Google publishes prebuilt images in Artifact Registry. The image being publicly available does not mean compute is free.
- Best use: upstream technical foundation for controlled emulator workers when a suitable host is available.
- Status: DISCOVERED; UPSTREAM EXPERIMENTAL TOOLING; NOT DEPLOYED.

### Device-farm vendor comparison notes
- Bugasura currently advertises browser-controlled real phones, APK/AAB upload, screenshots, logs, and shared free labs. Its public page shows labs in Bengaluru and describes plugging in a user's own office/private-cloud lab. Free access and device inventory are vendor claims; confirm account limits, data handling, supported models and session quotas before depending on it.
- TestMu AI's public page specifies five free sessions per month, each up to two minutes. Useful for brief physical-device checks only.
- DeviceFarm.io's public page specifies a five-minute free trial, then paid per-minute access and plans. It is not a free always-on node.
- AWS Device Farm currently describes a one-time 1,000 device-minute trial and then $0.17/device-minute pay-as-you-go. Not a permanent free host.

## Updated architecture decision

Keep four distinct capability classes:
1. PHYSICAL_DEVICE_FARM: actual handset hardware owned by a vendor or an explicitly enrolled community node.
2. HOSTED_ANDROID_CONTAINER: Android userspace on ARM64 server hardware, such as Spawndroid.
3. HOSTED_ANDROID_EMULATOR: virtual Android device on a cloud VM/Codespace, such as Emuly, Phonebox or Google container scripts.
4. OWNER_HOSTED_REMOTE_ANDROID: Android runtime on an owner-controlled host, streamed to a browser using short-lived access, as demonstrated architecturally by Ephemeral Phone.

Do not infer Google Play certification, Play Integrity eligibility, hardware-backed keystore, SIM/phone-number support, camera/sensor fidelity or cellular radio behavior from an Android version label. Verify each capability on the exact device class and device model. Do not use device farms for account farming, location/proxy evasion, engagement manipulation or verification circumvention.

## Google-style public research query set

Use these as search-engine queries against public documentation and repositories, not as searches for exposed secrets or private control panels:

Physical device farms:
- site:*.com "real Android devices" "browser" "APK upload" free
- site:*.com "device farm" Android "free tier" pricing
- site:github.com "self-hosted Android device farm" browser scrcpy
- site:github.com Android USB device farm FastAPI ws-scrcpy
- intitle:Android device farm real devices browser remote access

Hosted emulators:
- site:github.com Android emulator Codespaces KVM browser ADB
- site:github.com "docker-android" noVNC KVM multi tenant
- site:github.com "Android emulator" "Firecracker" cloud browser
- site:cloud.google.com Android emulator container KVM nested virtualization
- inurl:pricing "Android emulator" cloud hosted APK

ARM64 Android containers:
- site:*.io Android container ARM64 hosted Appium free minutes
- site:github.com ReDroid ARM64 Android container cloud
- site:*.io "Android as a container" ARM64 pricing

Remote handset/control plane:
- site:github.com Cuttlefish WebRTC Android remote browser
- site:github.com scrcpy Tailscale Android device farm browser
- site:github.com Android remote phone short-lived session ticket WebRTC
- intitle:"remote Android" self-hosted WebRTC browser

Workflow and compute:
- site:docs.temporal.io durable execution event history retries worker
- site:github.com Hatchet durable tasks self hosted rate limits concurrency
- site:github.com Firecracker microVM sandbox multi tenant resource limits
- site:github.com gVisor sandbox service API quotas identity
- site:docs.github.com Codespaces included usage compute hours storage
- site:github.com Android emulator KVM free Codespaces

Search result validation: open the official docs and source repository; record date, license, current maintenance, hardware class, exact quota, cost after quota, account/card requirement, API/auth design, network exposure, data retention and whether a test was actually executed. A search result or README alone never earns VERIFIED status.
