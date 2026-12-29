"""Generate once privately. Keep the value with the database backups."""
import json
import secrets
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.peers import services

names = [s.upper()+suffix for s in services for suffix in ("_PASSWORD", "_API_PASSWORD")]
print(json.dumps({k: secrets.token_hex(32) for k in names+["JWT_SECRET"]}, separators=(",", ":")))
