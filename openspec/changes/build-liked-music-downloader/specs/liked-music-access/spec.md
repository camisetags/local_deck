## ADDED Requirements

### Requirement: Chrome session authentication
The system SHALL access the private liked-music library by reading the current Chrome session without copying passwords, cookies, or tokens into the project.

#### Scenario: Recent profile is authenticated
- **WHEN** the most recently used Chrome profile has a valid YouTube Music session
- **THEN** the system loads the private liked-music library without asking for credentials

#### Scenario: Recent profile is not authenticated
- **WHEN** the most recently used profile cannot access the library
- **THEN** the system offers other detected Chrome profiles and instructions to sign in again

### Requirement: Complete liked-music listing
The system SHALL retrieve all available items from “Músicas que gostei” and expose their stable IDs and available display metadata.

#### Scenario: Library contains multiple result pages
- **WHEN** the provider paginates the liked-music library
- **THEN** the system follows the continuation data until all available items are represented

### Requirement: Actionable provider failures
The system SHALL distinguish expired sessions, unavailable items, provider authentication changes, and general network failures.

#### Scenario: Provider requires additional authentication
- **WHEN** the extractor reports that the current session or token is insufficient
- **THEN** the page explains the authentication category and recommends a supported corrective action
