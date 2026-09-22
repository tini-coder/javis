# Data Model: Signal Discover Form Simplification

No new entities or storage fields are introduced.

## Existing Signal Run Request

- `mode`: existing `research` or `discover` mode.
- `query`: existing research query value.
- `category`: category input, defaulting through the existing submission logic.
- `sources`: selected source values from the current source control.
- `region`: fixed request value `vietnam`; no longer user-editable in the form.
- `recency_window`: existing `30d` value.

## State Change

The UI removes only the editable region control. The request payload remains compatible with the existing Signal Intelligence API.
