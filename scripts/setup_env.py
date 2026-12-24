"""Krijon .env me sekrete të rastësishme. Nuk e prek një .env ekzistues."""
import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent.parent
target = root / ".env"
if target.exists():
    print(".env ekziston tashmë; nuk u ndryshua.")
else:
    lines = []
    for line in (root / ".env.example").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and line.endswith("="):
            line += secrets.token_urlsafe(9 if line.startswith("DEMO") else 36)
        if not line.startswith("#"):
            lines.append(line)
    with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("U krijua .env. Fjalëkalimet e llogarive demo janë te DEMO_PASSWORD_... në atë skedar.")
