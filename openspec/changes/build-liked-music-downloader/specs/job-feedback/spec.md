## ADDED Requirements

### Requirement: Per-item progress
The system SHALL display queued, active, completed, skipped, failed, and canceled states for each item, plus aggregate progress.

#### Scenario: Queue is processing
- **WHEN** an item reports download or conversion progress
- **THEN** the page updates the active item and aggregate status without requiring a reload

### Requirement: Failure isolation and retry
The system SHALL continue after an individual item fails and SHALL allow retrying only failed items.

#### Scenario: One item fails in a multi-item queue
- **WHEN** processing one item returns an error
- **THEN** that item is marked failed and the next queued item starts

#### Scenario: User retries failures
- **WHEN** the user activates retry after a completed queue
- **THEN** only failed items are placed in the new queue

### Requirement: Safe cancellation
The system SHALL stop pending work after cancellation while preserving successfully completed files and history.

#### Scenario: User cancels active processing
- **WHEN** the user activates “Cancelar”
- **THEN** pending items become canceled, the active item is interrupted safely, and completed items remain intact

### Requirement: Completion summary
The system SHALL summarize successful, skipped, failed, and canceled counts when processing ends.

#### Scenario: Queue reaches a terminal state
- **WHEN** every queued item is completed, skipped, failed, or canceled
- **THEN** the page presents totals and makes retry available when failures exist
