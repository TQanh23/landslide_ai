import os
import re
import json

patterns = [
    r'results/m[0-9]+',
    r'results\\m[0-9]+',
    r'reports/m[0-9]+',
    r'reports\\m[0-9]+',
    r'LSA_ensemble',
    r'trained_models',
    r'shap_outputs',
    r'wsn_data',
    r'HN_data',
    r'sapa_data',
    r'satelite_data',
    r'image_data',
    r'video_data',
    r'prepared_data',
    r'manifests',
    r'config/'
]

compiled = [re.compile(p) for p in patterns]

matches = []

skip_dirs = {'.git', '.venv', 'scratch', 'image_data', 'video_data', 'data', 'satelite_data/data'}

for root, dirs, files in os.walk('.'):
    # filter dirs
    rel_root = os.path.relpath(root, '.').replace('\\', '/')
    if any(s in rel_root.split('/') for s in ['.git', '.venv', 'scratch', 'image_data', 'video_data']) or 'satelite_data/data' in rel_root:
        continue
    for f in files:
        if f.endswith(('.py', '.yaml', '.yml', '.md', '.txt')):
            path = os.path.join(root, f)
            try:
                with open(path, 'r', encoding='utf-8', errors='ignore') as fp:
                    content = fp.read()
                    for c in compiled:
                        found = c.findall(content)
                        if found:
                            matches.append({
                                'file': path.replace('\\', '/'),
                                'pattern': c.pattern,
                                'count': len(found),
                                'sample': found[:3]
                            })
            except Exception as e:
                pass

with open('scratch/path_references.json', 'w', encoding='utf-8') as out:
    json.dump(matches, out, indent=2)

print(f"Fast audit completed. Found {len(matches)} reference instances.")
