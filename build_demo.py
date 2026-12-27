"""Produce the self-contained browser demo from the shared dashboard."""
from pathlib import Path

root = Path(__file__).resolve().parent
template = (root / "index.html").read_text()
script = (root / "offline.js").read_text() + "\n" + (root / "app.js").read_text()
assert "</script" not in script.lower()
policy = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
template = template.replace('<meta charset="utf-8">', '<meta charset="utf-8">'
                            f'<meta http-equiv="Content-Security-Policy" content="{policy}">')
template = template.replace('<script src="app.js"></script>', '<script>'+script+'</script>')
template = template.replace('SSH AI Mirror · Operations', 'SSH AI Mirror · Offline demo')
(root / "docs" / "index.html").write_text(template)
