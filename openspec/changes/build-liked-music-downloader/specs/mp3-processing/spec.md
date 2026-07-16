## ADDED Requirements

### Requirement: MP3 320 kbps output
The system SHALL obtain the best available source audio and transcode each successful item to MP3 using a constant 320 kbps target bitrate.

#### Scenario: Audio conversion succeeds
- **WHEN** the source audio is available and FFmpeg completes processing
- **THEN** the destination contains a playable MP3 whose encoded bitrate target is 320 kbps

### Requirement: Available metadata and cover
The system SHALL embed title, artist, album, and cover art when provided by the source, with title and uploader fallbacks when richer metadata is missing.

#### Scenario: Full metadata exists
- **WHEN** title, artist, album, and artwork are available
- **THEN** all four values are embedded in the resulting MP3

#### Scenario: Optional metadata is absent
- **WHEN** album or artwork is unavailable
- **THEN** the MP3 is still completed with the available title and artist fallback

### Requirement: Incomplete output handling
The system SHALL use temporary output during processing and SHALL NOT record an item as successful until conversion and final placement complete.

#### Scenario: Conversion is interrupted
- **WHEN** download or conversion stops before completion
- **THEN** no final MP3 is reported as complete and the item remains eligible for retry
