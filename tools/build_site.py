#!/usr/bin/env python3
"""Put the viewer and the exported characters together in _site/.

    python3 tools/build_site.py           # build only (what GitHub Actions runs)
    python3 tools/build_site.py --serve   # build, then open http://localhost:8000
"""
import functools, hashlib, http.server, json, os, re, shutil, sys

LOADER = 'vendor/three/addons/loaders/FBXLoader.js'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, '_site')
CHARS = os.path.join(ROOT, 'characters')

shutil.rmtree(SITE, ignore_errors=True)
shutil.copytree(os.path.join(ROOT, 'viewer'), SITE)
os.makedirs(os.path.join(SITE, 'characters'))
with open(os.path.join(CHARS, 'catalog.json')) as f:
    rows = json.load(f)
names = [r['Name'] for r in rows]
if len(set(names)) != len(names):
    sys.exit('catalog.json: every character needs its own Name, also across folders')
for row in rows:
    # The whole export folder goes along, so textures next to the FBX are included.
    folder = os.path.dirname(row['Fbx'])
    shutil.copytree(os.path.join(CHARS, folder), os.path.join(SITE, 'characters', folder), dirs_exist_ok=True)
    # A version of its own, so a change to the viewer or to another character does not make people download it again.
    with open(os.path.join(CHARS, row['Fbx']), 'rb') as f:
        row['Version'] = hashlib.sha256(f.read()).hexdigest()[:10]
with open(os.path.join(SITE, 'characters', 'catalog.json'), 'w') as f:
    json.dump(rows, f)

# Browsers and GitHub keep old copies of files for a while. A version in each address, made from the content, makes
# them fetch every changed file. It goes on our own modules here; those pass it on to their styles and the list of characters.
digest = hashlib.sha256()
for folder, dirs, files in os.walk(SITE):
    dirs.sort()
    if folder == os.path.join(SITE, 'characters'):
        dirs.clear()  # those have their own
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


def scripts(start):
    """Every script that is needed at once, by following the imports from start. Addresses as the browser asks for them."""
    three, found, todo = 'vendor/three/build/three.module.min.js', [], list(start)
    while todo:
        path = todo.pop(0)
        if path in found:
            continue
        found.append(path)
        with open(os.path.join(SITE, path.split('?')[0])) as f:
            for name in re.findall(r'''^(?:import|export)\b[^'"]*?from\s*["']([^"']+)["']''' if '.min.' not in path else r'''from\s*["']([^"']+)["']''', f.read(), re.M):
                todo.append(three if name == 'three' else name.replace('three/addons/', 'vendor/three/addons/') if name.startswith('three/') else
                            os.path.normpath(os.path.join(os.path.dirname(path), name)))
    return found


# Named up front, so a browser gets them all at the same time and not one after the other.
early = ['<link rel="modulepreload" href="%s">' % s for s in scripts(['page.js?v=' + version, LOADER + '?v=' + version, 'vendor/three/addons/loaders/TGALoader.js'])]
early += ['<link rel="preload" as="style" href="%s?v=%s">' % (s, version) for s in ('shell/shell.css', 'inspector/inspector.css', 'textures/textures.css')]
early += ['<link rel="preload" as="fetch" crossorigin href="characters/catalog.json?v=%s">' % version]
for page, names in {'index.html': ['page.js'], 'embed.html': []}.items():
    path = os.path.join(SITE, page)
    with open(path) as f:
        text = f.read()
    for name in [*names, './' + LOADER]:  # the loader carries a change of ours
        assert '"%s"' % name in text, name
        text = text.replace('"%s"' % name, '"%s?v=%s"' % (name, version))
    if page == 'index.html':
        text = text.replace('</head>', '\n'.join(early) + '\n</head>')
    with open(path, 'w') as f:
        f.write(import_of_ours.sub(r"\1'\2?v=%s'" % version, text))

print('built %s with %d character(s)' % (os.path.relpath(SITE), len(rows)))

if '--serve' in sys.argv:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
    print('open http://localhost:8000')
    http.server.ThreadingHTTPServer(('127.0.0.1', 8000), handler).serve_forever()
