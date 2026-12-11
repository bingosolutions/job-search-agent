"""Check a guessed work email before sending outreach.

Usage:
  python3 tools/email_check.py "First Last" domain.com [--format first.last] [--evidence N] [--share 0.62]
                               [--person-source-date YYYY-MM-DD]

  1. MX check: the domain must have a mail server (no MX means never send).
  2. Lists candidate addresses, the format you have evidence for first.
  3. Verdict: SEND only if the domain has MX, the format has 2+ independent public sources (or 1 source plus an
     email-format site showing 55%+), and a source from the last 365 days shows the person at the company.
     First-name-only addresses bounce often, so they need 85%+ on an email-format site. Otherwise HOLD and use
     the company's published recruiting inbox.
  Many home networks block port 25, so this does not check the mailbox itself. Search for bounces about 10 minutes
  after sending.
"""
import argparse, datetime, subprocess, sys, unicodedata

FORMATS = ["first.last", "first", "flast", "firstlast", "first_last", "f.last", "firstl", "last.first", "last"]


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in s if c.isalnum() or c in " -'").replace("'", "").replace("-", "")


def build(first, last, fmt):
    f, l = first, last
    return {"first.last": f"{f}.{l}", "first": f, "flast": f"{f[0]}{l}", "firstlast": f"{f}{l}",
            "first_last": f"{f}_{l}", "f.last": f"{f[0]}.{l}", "firstl": f"{f}{l[0]}",
            "last.first": f"{l}.{f}", "last": l}[fmt]


def mx(domain):
    try:
        out = subprocess.run(["dig", "+short", "MX", domain], capture_output=True, text=True, timeout=15).stdout.split()
        return [h.rstrip(".") for h in out[1::2] if h.rstrip(".")]  # "0 ." is a null MX: no mail accepted
    except Exception:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name"); ap.add_argument("domain")
    ap.add_argument("--format", default=None, help="format with public evidence, e.g. first.last")
    ap.add_argument("--evidence", type=int, default=0, help="number of independent sources for that format")
    ap.add_argument("--person-source-date", default=None, help="date of the newest source showing the person at the company")
    ap.add_argument("--share", type=float, default=0, help="share of the format per an email-format site, e.g. 0.62")
    a = ap.parse_args()
    parts = norm(a.name).split()
    if len(parts) < 2:
        sys.exit("need first and last name")
    first, last = parts[0], parts[-1]
    hosts = mx(a.domain)
    order = ([a.format] if a.format in FORMATS else []) + [f for f in FORMATS if f != a.format]
    print(f"MX for {a.domain}: {', '.join(hosts) if hosts else 'NONE'}")
    print("Candidates (best first):")
    for f in order[:5]:
        print(f"  {build(first, last, f)}@{a.domain}   [{f}]")
    fresh = False
    if a.person_source_date:
        age = (datetime.date.today() - datetime.date.fromisoformat(a.person_source_date)).days
        fresh = age <= 365
        print(f"Person source age: {age} days ({'fresh' if fresh else 'STALE'})")
    strong = a.evidence >= 2 or (a.evidence >= 1 and a.share >= 0.55)
    if a.format == "first" and a.share < 0.85:
        strong = False
    ok = bool(hosts) and a.format in FORMATS and strong and fresh
    reasons = []
    if not hosts: reasons.append("no MX")
    if a.format not in FORMATS: reasons.append("no evidenced format")
    elif not strong: reasons.append(f"weak format evidence ({a.evidence} source(s), share {a.share:.0%})")
    if not fresh: reasons.append("person not confirmed by a source from the last 365 days")
    print("VERDICT:", "SEND " + f"{build(first, last, order[0])}@{a.domain}" if ok else "HOLD (" + "; ".join(reasons) + "), so use the published recruiting inbox")


if __name__ == "__main__":
    main()
