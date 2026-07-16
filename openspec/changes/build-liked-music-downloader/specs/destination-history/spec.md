## ADDED Requirements

### Requirement: Native destination selection
The system SHALL let the user authorize a destination through the native macOS folder picker and SHALL reject destinations that do not exist or are not writable.

#### Scenario: Writable folder is chosen
- **WHEN** the user chooses an existing writable folder
- **THEN** the system makes that folder the active destination without accepting a client-supplied path

### Requirement: Destination-specific history
The system SHALL store successful stable IDs in hidden application data inside the active destination.

#### Scenario: Item completes successfully
- **WHEN** an MP3 is converted and placed in the destination
- **THEN** its stable ID is atomically added to that destination's history

#### Scenario: Item fails
- **WHEN** an item fails before final placement
- **THEN** its stable ID is not added to successful history

### Requirement: Safe non-destructive filenames
The system SHALL create sanitized `Artista - Título.mp3` names and SHALL NOT overwrite existing files.

#### Scenario: Preferred filename already exists
- **WHEN** a different item resolves to an existing filename
- **THEN** the new filename receives a stable short ID suffix and the existing file remains unchanged
