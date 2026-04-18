# Repo: my-auth-service
Synced: 2026-04-14
SHA: a3f9c21
Archetype: LLMOps
Visibility: private

## Summary
Token validation middleware for an API gateway. Handles OAuth2 PKCE flow,
JWT verification, and per-route scope enforcement.

## Languages
- TypeScript (primary)
- Shell (CI scripts)

## Frameworks and Libraries
- jose (JWT signing and verification)
- express (HTTP layer)
- zod (schema validation)
- vitest (testing)

## Protocols
- OAuth2 PKCE
- REST
- JWT (RS256)

## Architecture
- Entry point: src/auth/middleware.ts
- Core components: PKCEHandler, TokenValidator, ScopeGuard
- PKCEHandler calls TokenValidator before passing to ScopeGuard
- ScopeGuard reads from a route manifest at startup

## Technical Evolution (since last sync)
- Replaced jsonwebtoken with jose for stricter RFC 9068 compliance
- Added per-route scope enforcement via ScopeGuard (previously all-or-nothing)
- Removed implicit grant flow support entirely

## Dependencies on Other Systems
- Reads public JWKS from identity provider at startup
- Called by: api-gateway (upstream)
- Calls: none (self-contained)