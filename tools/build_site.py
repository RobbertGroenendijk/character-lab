#!/usr/bin/env python3
"""Put the viewer and the exported characters together in _site/.

    python3 tools/build_site.py           # build only (what GitHub Actions runs)
    python3 tools/build_site.py --serve   # build, then open http://localhost:8000
"""
import functools, hashlib, http.server, json, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, '_site')
CHARS = os.path.join(ROOT, 'characters')

shutil.rmtree(SITE, ignore_errors=True)
shutil.copytree(os.path.join(ROOT, 'viewer'), SITE)
os.makedirs(os.path.join(SITE, 'characters'))
shutil.copy(os.path.join(CHARS, 'catalog.json'), os.path.join(SITE, 'characters'))
with open(os.path.join(CHARS, 'catalog.json')) as f:
    rows = json.load(f)
names = [r['Name'] for r in rows]
if len(set(names)) != len(names):
    sys.exit('catalog.json: every character needs its own Name, also across folders')
for row in rows:
    # The whole export folder goes along, so textures next to the FBX are included.
    folder = os.path.dirname(row['Fbx'])
    shutil.copytree(os.path.join(CHARS, folder), os.path.join(SITE, 'characters', folder), dirs_exist_ok=True)

# Browsers and GitHub keep old copies of files for a while. A version in each address, made from
# the content, makes them fetch every changed file. viewer.js passes its own on to the characters.
digest = hashlib.sha256()
for folder, dirs, files in os.walk(SITE):
    dirs.sort()
    for name in sorted(files):
        with open(os.path.join(folder, name), 'rb') as f:
            digest.update(f.read())
version = digest.hexdigest()[:10]
page = os.path.join(SITE, 'index.html')
with open(page) as f:
    html = f.read()
for name in ('style.css', 'viewer.js', './vendor/three/addons/loaders/FBXLoader.js'):  # the loader carries a change of ours
    assert '"%s"' % name in html, name
    html = html.replace('"%s"' % name, '"%s?v=%s"' % (name, version))
with open(page, 'w') as f:
    f.write(html)

print('built %s with %d character(s)' % (os.path.relpath(SITE), len(rows)))

if '--serve' in sys.argv:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
    print('open http://localhost:8000')
    http.server.ThreadingHTTPServer(('127.0.0.1', 8000), handler).serve_forever()
