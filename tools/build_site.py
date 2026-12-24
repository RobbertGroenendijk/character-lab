#!/usr/bin/env python3
"""Put the viewer and the exported characters together in _site/.

    python3 tools/build_site.py           # build only (what GitHub Actions runs)
    python3 tools/build_site.py --serve   # build, then open http://localhost:8000
"""
import functools, http.server, json, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, '_site')
CHARS = os.path.join(ROOT, 'characters')

shutil.rmtree(SITE, ignore_errors=True)
shutil.copytree(os.path.join(ROOT, 'viewer'), SITE)
os.makedirs(os.path.join(SITE, 'characters'))
shutil.copy(os.path.join(CHARS, 'catalog.json'), os.path.join(SITE, 'characters'))
with open(os.path.join(CHARS, 'catalog.json')) as f:
    rows = json.load(f)
for row in rows:
    # The whole export folder goes along, so textures next to the FBX are included.
    folder = os.path.dirname(row['Fbx'])
    shutil.copytree(os.path.join(CHARS, folder), os.path.join(SITE, 'characters', folder), dirs_exist_ok=True)
print('built %s with %d character(s)' % (os.path.relpath(SITE), len(rows)))

if '--serve' in sys.argv:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
    print('open http://localhost:8000')
    http.server.ThreadingHTTPServer(('127.0.0.1', 8000), handler).serve_forever()
