# Feature Specification: Multi-Channel Text & Voice Gateway Layer

**Feature Branch**: `feature/multichannel-gateway-layer`

**Created**: 2026-09-08

**Status**: Draft

**Input**: User description: "Multi-channel gateway infrastructure for tini-agent supporting CLI, Voice wake-word detection, Telegram, WhatsApp, and Discord with strict text-in/text-out isolation"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Command-Line Interface Gateway (Priority: P1)

As a developer or local user, I want an interactive CLI gateway (`tini/gateway/cli.py`) so that I can chat with tini-agent directly from my terminal with rich streaming output and local control.

**Why this priority**: CLI is the primary local-first interface for testing and instant user interaction.

**Independent Test**: Can be tested by launching `make run`, sending input text via stdout/stdin, and verifying response output streaming.

**Acceptance Scenarios**:

1. **Given** a running CLI session, **When** the user types a prompt, **Then** text is forwarded to the agent loop and responses are rendered in real time.
2. **Given** special CLI flags (e.g. `--debug` or `--model`), **When** supplied on launch, **Then** runtime session configuration updates accordingly.

---

### User Story 2 - Voice Gateway with Wake-Word Detection (Priority: P2)

As a hands-free user, I want a voice gateway (`tini/gateway/voice.py`) that listens for a wake word ("Hey Tini"), transcribes audio to text, invokes the agent loop, and speaks the response via Text-to-Speech (TTS).

**Why this priority**: Enables hands-free ambient assistant operation in smart home or office settings.

**Independent Test**: Can be tested by feeding a test audio clip containing the wake word, verifying wake-word detection trigger, speech-to-text conversion, agent turn execution, and audio synthesis output.

**Acceptance Scenarios**:

1. **Given** active ambient audio monitoring, **When** the wake word is spoken, **Then** the gateway activates recording, converts voice to text, and sends text to the runtime loop.
2. **Given** text output from the runtime loop, **When** returned to the voice gateway, **Then** TTS synthesizes audio and streams playback to the speaker.

---

### User Story 3 - Messaging Bot Gateways (Telegram / WhatsApp / Discord) (Priority: P3)

As a remote user, I want to interact with tini-agent through messaging platforms (Telegram, WhatsApp, Discord) so that I can access my assistant while away from my computer.

**Why this priority**: Extends accessibility across mobile platforms behind optional extras (`[telegram]`, `[discord]`).

**Independent Test**: Can be tested using simulated webhook or bot API events, verifying message translation to runtime loop and response delivery back to chat channels.

**Acceptance Scenarios**:

1. **Given** an incoming message on Telegram/WhatsApp/Discord, **When** received by the gateway handler, **Then** user ID and message text are formatted and forwarded to the agent runtime.
2. **Given** a response from the agent runtime, **When** received by the gateway handler, **Then** the message is dispatched to the originating chat session.

---

### Edge Cases

- What happens when network connection to messaging platform APIs drops? (Gateway MUST automatically attempt reconnects with backoff while keeping local CLI/voice gateways operational).
- How does voice gateway handle continuous background noise without false wake-word triggers? (Voice gateway MUST enforce noise thresholds and sensitivity configurations).
- What happens if audio input hardware (microphone) is unavailable? (Voice gateway MUST report a clear error message and exit cleanly without crashing other components).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Gateways MUST act strictly as text translators (Text In → Runtime Loop → Text Out).
- **FR-002**: System MUST provide a standard CLI gateway (`cli.py`) with streaming output support.
- **FR-003**: System MUST provide a voice gateway (`voice.py`) with local wake-word detection, STT, and TTS.
- **FR-004**: System MUST support optional messaging gateways (`telegram.py`, `whatsapp.py`, `discord.py`) behind optional dependency extras.
- **FR-005**: Gateways MUST NOT contain business logic or model decision logic; all execution MUST be delegated to the core loop.
- **FR-006**: System MUST manage gateway execution lifecycle via `supervisor.py` and `runner.py`.

### Key Entities

- **Gateway Payload**: Normalized text message payload (sender_id, channel_type, message_text, timestamp).
- **Voice Session**: Active audio capture session (state: IDLE, LISTENING, PROCESSING, SPEAKING).
- **Bot Config**: Credentials and settings for platform bots (token, allowed_users_list, webhook_url).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Gateway message translation overhead (Text In → Loop payload) is under 5ms.
- **SC-002**: Voice wake-word detection accuracy exceeds 95% in standard room environments.
- **SC-003**: Voice end-to-end latency (Speech End → TTS Audio Start) completes in under 1.5 seconds.
- **SC-004**: Messaging gateways handle network disconnects with automatic recovery within 30 seconds.

## Assumptions

- Voice gateway requires system audio input/output devices and optional dependencies (`[voice]`).
- Bot gateways require valid API tokens (`TELEGRAM_BOT_TOKEN`, etc.) configured in `.env`.
