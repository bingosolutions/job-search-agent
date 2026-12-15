# Owning the people-finder: GitHub and open-source deep dive (14 Dec 2026)

## Monid itself
- github.com/monid-ai/monid (MIT, TypeScript) is a connector layer: one folder per paid vendor (`connectors/ploid/provider.ts` → api.ploid.com, `connectors/apollo/provider.ts` → api.apollo.io, PDL, Hunter, ContactOut). The people data lives at those vendors. No people-search logic to own.
- github.com/monid-ai/cli: no license; a client for Monid's hosted API.

## Finding the hiring team (no LinkedIn login)
- Search-engine queries `site:linkedin.com/in "<Company>" <title words>` return result titles shaped "Name - Title - Company", "Name - Title at Company" or "Name - Company". Tested with Claude's own web search: works, and includes some wrong-company hits that need filtering.
- Search sources: Claude's web search (already used by the routine, no key); Brave Search API (about 1,000 free queries a month, card required); TinyFish (free hobby tier, `site:` unconfirmed); ddgs (MIT, scrapes engines, fragile: not for unattended runs); SearXNG (AGPL, self-host); Google JSON API (closed to new users, ends 1 Jan 2027: reject).
- CrossLinked (GPL-3.0, unmaintained): same dork idea; take the idea, not the code. linkedin2username logs into LinkedIn: unacceptable. theHarvester: wrong tool.
- ATS posting JSON (Lever, Ashby) gives the team or department name, never the recruiter's name. Good for building the manager query.
- LinkedIn User Agreement 8.2 bans scraping and automated contact or messaging; hiQ v. LinkedIn settled with hiQ liable for breach of contract. A search result listing a LinkedIn URL is not scraping LinkedIn.

## Verifying the address
- No open-source tool checks a mailbox without outbound port 25. Home networks block it.
- reacherhq/check-if-email-exists: MIT since #1640 (Oct 2026; LICENSE.md confirmed), Rust, Docker HTTP backend, catch-all detection. Best SMTP prober, run as a service on a port-25 host.
- AfterShip/email-verifier (MIT, Go): a readable reference for the catch-all and SOCKS5 logic.
- mailscout (MIT, Python, dormant): permutations, SMTP and catch-all. Port ideas only.
- Port-25 hosts: Hetzner unblocks on request after a month and a paid invoice; DigitalOcean and Vultr block; OVH reportedly open (unconfirmed). About $4–8 a month. RCPT probing risks blocklisting; Gmail rejects unknown users, while Microsoft 365 and gateways often accept all. A bonus signal, not a gate.
- Safe domain-level signals with no port 25: MX provider, Microsoft 365 tenant via `login.microsoftonline.com/<domain>/.well-known/openid-configuration`, disposable and role lists, Gravatar (positive only), the user's own bounce history.
- Do NOT use: Microsoft 365 GetCredentialType per-user checks, OneDrive probes, the Gmail gxlu trick, or anything touching login or password-reset flows.
