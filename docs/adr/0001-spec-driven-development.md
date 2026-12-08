# ADR 0001: Spec-Driven Development

- **Status**: Accepted
- **Date**: 2026-12-06

## Context
The `iamfish` static recompilation project targets multiple platforms (Linux desktop validation, Android, and Nintendo Switch) and involves complex binary lifting, runtime shims, and platform-specific constraints.

## Decision
We adopt **Spec-Driven Development** across the entire repository:
1. Every significant feature, lifter pass, runtime subsystem, or architectural change must be specified in `docs/specs/` or recorded as an ADR in `docs/adr/` **before** implementation begins.
2. Implementation plans and verification criteria are derived directly from the approved specification.
3. Code changes that alter architecture must keep `docs/README.md` and `docs/sot/architecture.md` synchronized.

## Consequences
- Clear alignment and reviewability before writing C/Python code.
- Traceable decisions across desktop, Android, and Switch targets.
