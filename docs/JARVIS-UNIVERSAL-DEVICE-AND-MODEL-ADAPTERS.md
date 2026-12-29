# Jarvis Universal Device and Model Adapter Architecture

**Status:** target architecture and staged implementation contract. No device has been enrolled, no assistant has been replaced, and no new provider has been connected by this document.

## Objective

Make Jarvis the single owner-governed intelligence and orchestration layer that can serve GhostCorp clients and integrate with third-party assistants, smart devices, computers, vehicles and model providers.

"Replace the brain" means replacing or augmenting the assistant experience only where the device owner, operating system, hardware and provider expose a supported integration surface. It does not mean bypassing secure boot, defeating access controls, extracting vendor firmware, impersonating a user, or modifying safety-critical device controllers.

Jarvis remains the policy, memory, identity, workflow and tool authority. Device adapters are replaceable edge clients. Model adapters are replaceable inference transports. Neither is allowed to bypass the GhostCorp control plane.

## Unified architecture

```text
Microphones / speakers / screens / buttons / sensors
       |              |                 |
       +------ Device Experience Adapters --------+
       | Android VoiceInteractionService           |
       | iOS/macOS App Intents + Shortcuts         |
       | Alexa+ MCP Add-on / Skills                |
       | Desktop companion / browser extension     |
       | Home Assistant / Matter / MQTT            |
       | Car companion / approved OEM interfaces  |
       +-------------------+-----------------------+
                           |
                 Device Identity + Consent
                           |
                 Jarvis Edge Gateway
             session, pairing, device policy
                           |
                 Capability / Tool Gateway
           typed schemas, scopes, quotas, approvals
                           |
             GhostCorp Control + Workflow Plane
          owner auth, durable jobs, audit, Nexus
                           |
                 Jarvis Intelligence Router
             task, privacy, quality, latency, cost
                 /          |             \
          Local models   Provider APIs   Remote nodes
          Ollama/etc.   OpenAI/Anthropic  opt-in only
                 \          |             /
                   Memory + Evidence Plane
              owner/business/research namespaces
                           |
                 Governed Result Delivery
            voice, screen, notification, action
```

The diagram is logical. Existing components must be mapped to it before new services or databases are introduced.

## Core separation: device, model, capability

### Device adapter

A device adapter translates a platform-specific event or command into a versioned Jarvis request. It declares:
- device class, platform, OS version and adapter version
- pairing identity, owner/tenant and consent state
- available inputs/outputs and supported capability IDs
- local versus remote execution mode
- permission scopes, wake-word state and microphone indicator behavior
- network requirements, offline behavior, battery/CPU limits and update channel
- revocation, reset and uninstall behavior

It does not receive unrestricted access to owner data or arbitrary tools.

### Model adapter

A model adapter implements a provider-neutral request/response contract:
- provider and exact model identifier/revision
- supported modalities, context and structured-output features
- privacy/data handling classification and allowed data classes
- region, endpoint, quota, pricing and timeout metadata
- tool-call schema translation and strict response validation
- retries, rate-limit handling, cancellation and request correlation
- provider health and provenance metadata

Model selection is policy-driven. Local-only mode must fail closed rather than silently sending prompts to a cloud provider. Provider credentials remain in the server-side secret store or an approved device keystore; never in prompts, app bundles, source control or logs.

### Capability adapter

A capability adapter exposes a narrow action such as reading a calendar, setting a timer, controlling an approved light, or creating a draft. It has a typed input/output schema, data classification, permission scope, quota, risk level, evidence requirement and approval rule.

A model can propose a tool call. The policy gateway validates and authorizes it. The model never grants itself permission.

## Device compatibility matrix

| Target | Supported path | What Jarvis can control | What it cannot claim |
|---|---|---|---|
| Amazon Echo / Alexa+ | Alexa+ MCP add-on, Alexa Skills and supported smart-home APIs | Expose Jarvis tools and data to Alexa+; control supported devices through authorized APIs | Replacing Alexa's cloud reasoning or reflashing arbitrary Echo firmware |
| Existing Alexa devices | Official Alexa skills/add-ons where supported | Add a Jarvis skill/add-on experience and route selected requests to Jarvis | Universal takeover of every legacy Echo model |
| iPhone / iPad / Mac / Vision Pro | App Intents, Shortcuts, widgets, app actions and supported system APIs | Make Jarvis actions discoverable to Siri/Apple system experiences; launch Jarvis workflows | Replacing Siri as the operating-system assistant or bypassing Apple's platform restrictions |
| Android phones/tablets | User-selected VoiceInteractionService, assistant role, app shortcuts, intents and approved accessibility APIs | Provide Jarvis as the selected assistant where OEM/OS permits; handle voice sessions and supported actions | Guaranteed hotword access or identical behavior on every OEM build |
| ChatGPT | Custom MCP server or application/API integration | Expose Jarvis tools, data and workflows to ChatGPT with explicit scopes/approvals | Replacing the underlying ChatGPT model inside OpenAI's hosted product |
| Claude | Remote MCP connector or application/API integration | Expose Jarvis tools and data to Claude under its connector permissions | Replacing Anthropic's hosted model or bypassing connector limitations |
| Desktop / laptop | Native companion, local service, hotkey, OS intents and browser integration | Make Jarvis the default user-selected desktop assistant experience where supported | Unrestricted OS control without user-granted permissions |
| Smart-home devices | Home Assistant, Matter, MQTT and vendor-supported cloud/local APIs | Unified device state and approved commands through a policy gateway | Universal compatibility or direct access to every proprietary radio/protocol |
| TVs, watches, speakers and appliances | Vendor SDKs, platform APIs, companion apps and supported local protocols | Add Jarvis actions and experiences on supported models | Replacing closed firmware without vendor-supported unlock/replacement paths |
| Cars | Official OEM APIs, Android Auto/CarPlay app surfaces, Bluetooth and approved infotainment interfaces | Voice companion, trip context and non-safety-critical approved actions | Replacing ECU/ADAS/braking/steering systems or issuing unsafe vehicle-control commands |
| Robots and other AI appliances | Vendor SDK, ROS 2, documented local API or owner-installed software | Route approved tasks to Jarvis and monitor declared capabilities | Taking control of safety-rated motion or bypassing safety interlocks |

Compatibility is a per-model claim, not a brand-wide assumption. Every adapter needs a tested device/OS/version record.

## Protocol strategy

Prefer documented standards and stable vendor interfaces:
- MCP for model-to-tool and assistant-to-capability connections.
- HTTPS REST and WebSocket for authenticated service/device communication.
- OAuth 2.0/OIDC for provider authorization where supported.
- Android intents and VoiceInteractionService for Android system integration.
- Apple App Intents and Shortcuts for Apple system integration.
- Alexa+ MCP add-ons and supported Alexa APIs for Alexa experiences.
- Matter, MQTT and Home Assistant integrations for supported smart-home devices.
- Bluetooth LE only for explicitly paired, documented device functions.
- ROS 2 and vendor SDKs for compatible robots, with safety constraints enforced at the robot controller.

Do not build a proprietary protocol for capabilities already covered by a maintained standard. Protocol adapters must be independently testable and versioned.

## Device enrollment and lifecycle

Device states:
DISCOVERED -> OWNER_PAIRING_REQUIRED -> PAIRED_LIMITED -> APPROVED -> ACTIVE -> DEGRADED / PAUSED -> REVOKED / REMOVED.

Enrollment requirements:
1. User initiates pairing on the device or owner console.
2. Device proves possession of a short-lived pairing challenge.
3. Owner approves the device identity and requested capability scopes.
4. Device receives a revocable, short-lived credential with minimum scopes.
5. Device reports a signed/versioned capability manifest and health heartbeat.
6. Owner can inspect permissions, activity, data categories and last-seen time.
7. Revocation immediately blocks new requests and rotates/revokes credentials; local cached data is cleared where feasible.

Never silently enroll nearby devices, enumerate private networks without authorization, capture nearby traffic, or turn a device into a relay without explicit owner consent.

## Voice and privacy contract

- Wake-word detection is opt-in, visible and configurable; no hidden always-on recording.
- Prefer on-device wake-word detection where available; transmit audio only after the user activates a session or grants the relevant permission.
- Show clear microphone/session state and provide a hardware/software mute control where available.
- Do not retain raw audio by default. If transcription or audio retention is enabled, disclose purpose, retention and deletion controls.
- Separate voice identity from authorization. A voice match alone is not sufficient for payments, account changes, unlocking doors, or other high-impact actions.
- Require confirmation or an out-of-band owner approval for consequential actions.
- Provide an immediate stop/cancel phrase and session timeout.
- Treat ambient speech, media playback and other people's voices as untrusted input.

## Safety and security boundaries

- No firmware extraction, secure-boot bypass, credential extraction, hidden microphone activation or access-control circumvention.
- No arbitrary shell, raw ADB, browser debugging port, unrestricted accessibility service or open LAN control endpoint exposed to a device adapter.
- No device adapter can read another device's secrets or cross tenant boundaries.
- Smart locks, alarms, cameras, garage doors and vehicle interfaces require explicit capability-specific policies and stronger confirmation.
- Safety-critical vehicle and robot control remains under certified OEM/controller safety systems. Jarvis may provide advisory information or approved non-safety-critical commands only.
- Treat screenshots, speech, web pages, device telemetry and tool outputs as untrusted data; defend against prompt injection and spoofed device events.
- Enforce signed updates, rollback, dependency provenance, resource quotas, egress restrictions and an owner-visible audit trail.
- Emergency pause can disable a device class, provider, adapter version or individual installation.

## Model-provider interoperability

Jarvis should support interchangeable adapters, not a brittle list of model names:
1. Local runtimes: Ollama and compatible OpenAI-style local endpoints; llama.cpp and other local runtimes only after capability and license review.
2. Hosted model APIs: OpenAI-compatible APIs, Anthropic Messages/tool-use, and other official APIs behind provider-specific adapters.
3. Model Context Protocol: connect models to Jarvis tools; MCP is a tool protocol, not a guarantee that the connected host will use Jarvis as its underlying brain.
4. Model catalog: exact provider/model/revision, license, modalities, context, hardware, privacy, price/quota and evaluation status.
5. Router: task classification, privacy policy, quality benchmark, latency budget, availability, cost ceiling and explicit fallback policy.
6. Evaluator: schema validity, task success, tool safety, refusal correctness, latency, cost and regression checks.

Do not describe ChatGPT or Claude's hosted assistant as replaceable from inside their own products. They can connect to Jarvis, while a GhostCorp-owned app can use their APIs as optional model backends.

## Shared device and service registry

Reuse the existing GhostCorp System Hub and service/capability registries where possible. Extend them only through reviewed migrations. A device record should reference:
- stable installation ID and owner/tenant
- platform/model/OS and adapter version
- approved capability IDs and scope grants
- consent timestamp and policy version
- credential reference, never credential value
- status, heartbeat, last successful request and revocation timestamp
- update channel and minimum supported backend/API version
- evidence links for compatibility tests

The registry stores metadata and authorization state. It is not a remote-control tunnel or device filesystem browser.

## Delivery sequence

### Phase A — Contract and inventory
Map existing System Hub, model gateway, AI catalog, capability registry, owner auth, approval queue, audit and workflow components. Produce a code-to-contract matrix. No duplicate device registry or model router.

Acceptance: every target interface has a capability class, protocol, permissions, owner consent, threat model, test strategy and implementation status.

### Phase B — Universal request envelope
Define versioned device request, capability manifest, response, error, correlation and audit schemas. Add strict validation and mock adapters. Keep all external writes disabled.

Acceptance: schema compatibility, malformed input, replay, expiry, tenant isolation, oversized payload, invalid scope and redacted logging tests.

### Phase C — Jarvis MCP gateway
Expose a small read-only set of GhostCorp capabilities through an authenticated MCP server. Add scoped tools and approval-required annotations/metadata for write operations. Do not expose owner-private tools by default.

Acceptance: OpenAI/Anthropic MCP client compatibility tests, auth expiry, prompt-injection handling, tool allowlist, approval gate, rate limits and audit trace.

### Phase D — Android assistant client
Build a native Android companion with an opt-in, user-selectable VoiceInteractionService where device/OEM support permits. Start with push-to-talk, session UI, local permission disclosure and read-only Jarvis queries. Add wake-word only after power, privacy and OEM behavior tests.

Acceptance: assistant selection, lock-screen behavior, foreground/background lifecycle, microphone indicators, cancellation, battery use, offline behavior, permission revocation and tested device matrix.

### Phase E — Apple and Alexa integrations
Implement App Intents/Shortcuts and an Alexa+ MCP add-on/skill. The user experience should clearly state that Siri/Alexa remain the platform assistants while Jarvis provides the connected capability or delegated workflow.

Acceptance: vendor sandbox/certification requirements, invocation, auth, account linking, permission denial, timeout, rate limits and user-visible error behavior.

### Phase F — Home, desktop and vehicle companions
Prioritize Home Assistant/Matter/MQTT, desktop hotkey/voice companion and approved car infotainment interfaces. Do not implement vehicle safety control or proprietary firmware replacement.

Acceptance: per-device consent, least privilege, physical stop/mute, safe offline behavior, audit and rollback.

### Phase G — Fleet operations
Add compatibility test matrix, signed update channel, staged rollout, canary cohorts, health reporting, revocation, rollback and support lifecycle. Only enrolled devices participate.

Acceptance: failed update rollback, revoked-device denial, backend/API version skew, compromised credential response, fleet pause and recovery drills.

## First practical implementation order

1. Reconcile and reuse System Hub, AI registry, model gateway, approval queue and workflow infrastructure.
2. Define the universal request envelope and device capability manifest.
3. Build the authenticated, read-only MCP gateway as the first cross-assistant integration surface.
4. Build Android push-to-talk and selected-assistant prototype on a supported test device.
5. Add Apple App Intents and Alexa+ add-on adapters.
6. Add Home Assistant and desktop companions.
7. Expand to additional device classes only when a specific model and supported API are verified.

The first end-to-end demonstration should be: a user speaks to Jarvis on an enrolled Android device, Jarvis routes a read-only request through the model gateway, retrieves approved GhostCorp context, records provenance, and returns a spoken answer. No account writes, smart-lock commands, payments or production deployment are included.

## External documentation and evidence

These are integration references, not evidence that a GhostCorp integration exists:
- Amazon Alexa+ MCP Toolkit: https://developer.amazon.com/docs/alexaplus/add-ons/mcp-toolkit-overview
- Amazon Alexa+ add-on design guide: https://developer.amazon.com/docs/alexaplus/add-ons/mcp-addon-design-guide-overview
- Amazon Alexa Voice Service device-maker status: https://developer.amazon.com/en-US/alexa/alexa-voice-service
- Apple App Intents: https://developer.apple.com/documentation/appintents
- Apple Siri custom actions: https://developer.apple.com/documentation/AppIntents/bringing-custom-actions-and-content-to-siri
- Android VoiceInteractionService: https://developer.android.com/reference/android/service/voice/VoiceInteractionService
- OpenAI MCP server integration: https://developers.openai.com/api/docs/guides/tools-connectors-mcp
- Anthropic tool use: https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview
- Anthropic remote MCP connectors: https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp

## Current status

- Architecture contract: DOCUMENTED in this file.
- Existing GhostCorp System Hub and model catalog: PARTIALLY IMPLEMENTED; see current repository status and source.
- Universal device request envelope: NOT IMPLEMENTED.
- Universal MCP gateway: NOT IMPLEMENTED.
- Android VoiceInteractionService client: NOT IMPLEMENTED.
- Apple App Intents integration: NOT IMPLEMENTED.
- Alexa+ MCP add-on: NOT IMPLEMENTED.
- ChatGPT/Claude connected tools: no GhostCorp-native production connection verified.
- Physical device fleet: no new device enrolled or tested.
- Production deployment: NOT VERIFIED.
