"""One-time script to inject log_audit calls into API endpoints.

Run from backend/ directory:
    python scripts/add_audit_descriptions.py

Then delete this file. Do not commit it.
"""
import sys
from pathlib import Path

# Each entry: (file_path, anchor_string, code_to_insert_after)
PATCHES = [
    # --- auth.py: login success ---
    (
        "app/api/v1/auth.py",
        "    log_audit(\n        db,\n        action=AuditAction.LOGIN,",
        '        description=f"User {user.full_name} logged in",\n',
    ),
    # --- auth.py: login failed ---
    (
        "app/api/v1/auth.py",
        "        log_audit(\n            db,\n            action=AuditAction.LOGIN_FAILED,",
        '            description=f"Failed login attempt for {identifier}",\n',
    ),
]


def patch_file(path: str, anchor: str, insertion: str) -> bool:
    p = Path(path)
    if not p.exists():
        print(f"✗ {path} — not found")
        return False

    text = p.read_text(encoding="utf-8")
    if insertion.strip() in text:
        print(f"⏭  {path} — already patched")
        return True

    if anchor not in text:
        print(f"⚠  {path} — anchor not found: {anchor[:60]}...")
        return False

    new_text = text.replace(anchor, anchor + "\n" + insertion.rstrip("\n"), 1)
    p.write_text(new_text, encoding="utf-8")
    print(f"✓ {path} — patched")
    return True


def main():
    success = 0
    for path, anchor, insertion in PATCHES:
        if patch_file(path, anchor, insertion):
            success += 1
    print(f"\n{success}/{len(PATCHES)} patched")
    sys.exit(0 if success == len(PATCHES) else 1)


if __name__ == "__main__":
    main()