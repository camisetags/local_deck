## ADDED Requirements

### Requirement: Local-only application
The system SHALL serve the application exclusively on a loopback address and SHALL open its page in the user's browser when started.

#### Scenario: Application starts
- **WHEN** the user starts the application
- **THEN** the page opens at a `127.0.0.1` address that is not reachable through the LAN interface

### Requirement: Prerequisite status
The system SHALL display the status of Chrome access, YouTube Music authentication, Node.js 22+, FFmpeg, and the selected destination before enabling downloads.

#### Scenario: Missing prerequisite
- **WHEN** a required dependency or session is unavailable
- **THEN** the page identifies the missing prerequisite and presents a corrective action

#### Scenario: JavaScript challenge runtime is outdated
- **WHEN** Node.js is missing or older than version 22
- **THEN** the page keeps download actions disabled and instructs the user to install Node.js 22 or newer

### Requirement: Library controls
The system SHALL present loaded songs with search, selection, downloaded state, and separate manual and incremental actions.

#### Scenario: Library is ready
- **WHEN** liked songs finish loading
- **THEN** the user can search, select songs, download the selection, or request an incremental synchronization

### Requirement: Catalog-first LocalDeck layout
The system SHALL present the song catalog as the primary content and SHALL group source, destination, counts, output quality, and download actions in a functional Transfer Deck.

#### Scenario: Wide viewport
- **WHEN** the page has enough width for the desktop layout
- **THEN** the Transfer Deck appears as a vertical control rail beside the catalog and the active queue appears at the catalog edge

#### Scenario: Narrow viewport
- **WHEN** the page is displayed on a narrow viewport
- **THEN** the Transfer Deck becomes a compact horizontal rail and songs become a list without hiding title, artist, or download state

### Requirement: LocalDeck visual system
The system SHALL derive interface colors and typography from the approved LocalDeck tokens and SHALL load its fonts locally without a runtime font service.

#### Scenario: Interface loads without external font access
- **WHEN** external font services are unavailable
- **THEN** the page loads Bricolage Grotesque, Instrument Sans, and IBM Plex Mono from application-owned assets

### Requirement: Accessible interaction
The system SHALL provide visible keyboard focus, logical tab order, body-text contrast of at least 4.5:1, non-color state labels, and interaction targets of at least 24 by 24 CSS pixels.

#### Scenario: Keyboard-only operation
- **WHEN** the user navigates the page without a pointer
- **THEN** every library and download action is reachable and its focused state is visible

### Requirement: Restrained motion
The system SHALL limit continuous motion to transfer progress and SHALL honor the user's reduced-motion preference.

#### Scenario: Reduced motion is enabled
- **WHEN** the operating system requests reduced motion
- **THEN** playhead and progress states update without animated transitions

### Requirement: Consistent Portuguese copy
The system SHALL use plain Portuguese action names consistently across controls, progress, completion, empty states, and errors.

#### Scenario: Action completes
- **WHEN** an action named “Baixar selecionadas” reaches a terminal state
- **THEN** the resulting status describes the same download action without implementation jargon
