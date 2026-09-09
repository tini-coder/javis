# Project Constitution

## Phase Isolation & Approval Workflow
1. **Strict Gate Keeping:** The AI agent must strictly adhere to sequential steps:
   `Spec Creation -> Technical Plan -> Task Breakdown -> Implementation`.
2. **Explicit User Approval Required:** Under NO circumstances should the agent begin writing code or implementing files right after generating the Spec or Plan.
3. **Execution Stop:** After completing Phase 2 (Technical Plan & Tasks) or generating a Spec/Plan, the agent MUST STOP and wait for explicit user confirmation (e.g., "APPROVED" or "PROCEED") before moving to Phase 3 (Implementation).
