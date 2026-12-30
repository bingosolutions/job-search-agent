# ADR-0001: Upstream engine plus a rendered morning routine

Accepted, 2026-12-11.

## Decision

The repo starts from the MIT-licensed [job-search-agent](https://github.com/Rlizeify/job-search-agent) engine: a Python CLI (`jsa`), a schema-validated profile per user, and skills generated from templates. Bingo adds an unattended morning routine that acts, not only prepares. It is rendered from the profile by `jsa schedule render morning-routine`, so every user gets the same routine with their own paths, contacts and limits.

```
/job-search-setup → profile.yaml → jsa skill install → /job-search (live)
                                 → jsa schedule render morning-routine → scheduled task (unattended)
```

## Rules

1. **Acting needs a standing approval in the profile.** The routine submits, emails or messages only for actions listed in `permissions.standing_approvals`, which the user grants during onboarding. Without one, that step drafts and lists the work under "Needs you".
2. **Hard stops never change.** No captchas, no account creation, no passwords, no arbitration agreements (except the terms of a platform the user approved by name in the profile), no fees, no invented facts. Stop LinkedIn at the first limit or security check; stop email for the day at a 10% bounce rate.
3. **Current employers are off limits.** Never contacted, never a reference, never mentioned where the profile says so; "may we contact your current employer" is No.
4. **No personal data in the repo.** Profiles, trackers, drafts and logs live under `~/.job-search-agent/`. Code and docs use placeholders.
5. **Credit upstream.** Keep `LICENSE` and its copyright line.
