#!/usr/bin/env python3
"""Put the viewer and the exported characters together in _site/.

    python3 tools/build_site.py           # build only (what GitHub Actions runs)
    python3 tools/build_site.py --serve   # build, then open http://localhost:8000
"""
import functools, hashlib, http.server, json, os, re, shutil, sys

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

# Browsers and GitHub keep old copies of files for a while. A version in each address, made from the content, makes
# them fetch every changed file. It goes on our own modules here; those pass it on to their styles and the characters.
digest = hashlib.sha256()
for folder, dirs, files in os.walk(SITE):
    dirs.sort()
    for name in sorted(files):
        with open(os.path.join(folder, name), 'rb') as f:
            digest.update(f.read())
version = digest.hexdigest()[:10]
import_of_ours = re.compile(r"(from |import\()'(\.\.?/[^'?]+\.js)'")
for folder in ('', 'shell', 'inspector', 'textures'):
    for name in os.listdir(os.path.join(SITE, folder)):
        if name.endswith('.js'):
            path = os.path.join(SITE, folder, name)
            with open(path) as f:
                text = f.read()
            with open(path, 'w') as f:
                f.write(import_of_ours.sub(r"\1'\2?v=%s'" % version, text))
for page, names in {'index.html': ['page.js'], 'embed.html': []}.items():
    path = os.path.join(SITE, page)
    with open(path) as f:
        text = f.read()
    for name in [*names, './vendor/three/addons/loaders/FBXLoader.js']:  # the loader carries a change of ours
        assert '"%s"' % name in text, name
        text = text.replace('"%s"' % name, '"%s?v=%s"' % (name, version))
    with open(path, 'w') as f:
        f.write(import_of_ours.sub(r"\1'\2?v=%s'" % version, text))

print('built %s with %d character(s)' % (os.path.relpath(SITE), len(rows)))

if '--serve' in sys.argv:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
    print('open http://localhost:8000')
    http.server.ThreadingHTTPServer(('127.0.0.1', 8000), handler).serve_forever()
