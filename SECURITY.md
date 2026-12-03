# Security Policy

## Supported versions

Security fixes land on the latest release of the `remy` package on this repository.

## Reporting a vulnerability

**Do not open a public issue for security-sensitive reports.**

Prefer [GitHub private vulnerability reporting](https://github.com/developerdotfun/remysdk/security/advisories/new) on this repository, or contact the maintainers with:

- description and impact
- reproduction steps / PoC
- affected version / commit

We aim to acknowledge within a few business days.

## Scope notes

- Remy is **local-first**. Treat `~/.remy/` and env keys as sensitive.
- Live Robinhood credentials never belong in git, issues, or CI logs.
- Paper trading is default; live tools appear only when keys are configured.
- Do not file reports that require attacking third-party broker infrastructure.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
