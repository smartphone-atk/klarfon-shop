"""Create infra/.env from the example with random local secrets. Never overwrites."""

import secrets
from pathlib import Path

here = Path(__file__).resolve().parent
target = here / ".env"
if target.exists():
    print("infra/.env exists, leaving it as is")
    raise SystemExit(0)

db_secret = secrets.token_urlsafe(24)
generated = {"POSTGRES_PASSWORD": db_secret, "SECRET_KEY": secrets.token_urlsafe(50)}

lines = []
for line in (here / ".env.example").read_text().splitlines():
    key, sep, value = line.partition("=")
    if sep and key in generated and not value:
        line = f"{key}={generated[key]}"
    lines.append(line.replace("CHANGE_ME", db_secret))

target.write_text("\n".join(lines) + "\n")
target.chmod(0o600)
print("Created infra/.env with random local secrets. Add Stripe test keys there.")
