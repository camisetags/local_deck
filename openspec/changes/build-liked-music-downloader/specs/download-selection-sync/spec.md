## ADDED Requirements

### Requirement: Manual selection is the default
The system SHALL download only explicitly selected songs unless the user explicitly chooses incremental synchronization.

#### Scenario: User downloads a selection
- **WHEN** the user selects songs and activates “Baixar selecionadas”
- **THEN** only selected songs not already completed for that destination enter the queue

### Requirement: Explicit incremental synchronization
The system SHALL compute incremental candidates as currently liked stable IDs that are absent from the selected destination's successful history.

#### Scenario: User requests synchronization
- **WHEN** the user activates “Sincronizar novas”
- **THEN** the system shows the candidate count and waits for confirmation before queueing them

#### Scenario: Destination is already synchronized
- **WHEN** every currently liked ID exists in successful history
- **THEN** the system reports that there are no new songs and starts no download

### Requirement: Synchronization never deletes files
The system SHALL NOT delete or modify a completed MP3 because its source item is no longer liked.

#### Scenario: Previously downloaded song is unliked
- **WHEN** synchronization runs after a completed song has been unliked
- **THEN** its MP3 and history entry remain unchanged
