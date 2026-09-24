import json

with open('scratch/inventory_summary.json', encoding='utf-8') as f:
    inv = json.load(f)

for k, v in inv.items():
    if k == 'root_files':
        print(f"{k}: {len(v)} files")
        for fn, sz in v:
            print(f"  {fn} ({sz} bytes)")
    else:
        print(f"{k}: {v['total_files']} files, {v['total_dirs']} subdirs")
