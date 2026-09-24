import json
from collections import defaultdict

with open('scratch/path_references.json', 'r', encoding='utf-8') as f:
    refs = json.load(f)

by_pattern = defaultdict(list)
for r in refs:
    by_pattern[r['pattern']].append(r['file'])

for p, files in sorted(by_pattern.items()):
    print(f"=== Pattern '{p}': {len(files)} files ===")
    for fn in files[:10]:
        print(f"  {fn}")
    if len(files) > 10:
        print(f"  ... and {len(files)-10} more")
