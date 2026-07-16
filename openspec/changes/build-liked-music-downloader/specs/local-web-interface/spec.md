## ADDED Requirements

### Requirement: Local-only application
The system SHALL serve the application exclusively on a loopback address and SHALL open its page in the user's browser when started.

#### Scenario: Application starts
- **WHEN** the user starts the application
- **THEN** the page opens at a `127.0.0.1` address that is not reachable through the LAN interface

### Requirement: Prerequisite status
The system SHALL display the status of Chrome access, YouTube Music authentication, FFmpeg, and the selected destination before enabling downloads.

#### Scenario: Missing prerequisite
- **WHEN** a required dependency or session is unavailable
- **THEN** the page identifies the missing prerequisite and presents a corrective action

### Requirement: Library controls
The system SHALL present loaded songs with search, selection, downloaded state, and separate manual and incremental actions.

#### Scenario: Library is ready
- **WHEN** liked songs finish loading
- **THEN** the user can search, select songs, download the selection, or request an incremental synchronization
