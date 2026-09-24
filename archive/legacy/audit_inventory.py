import os
import json
import hashlib

def get_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def inventory():
    root = '.'
    dirs_to_check = [
        'config', 'manifests', 'reports', 'results', 'data', 'trained_models',
        'LSA_ensemble', 'shap_outputs', 'wsn_data', 'HN_data', 'sapa_data',
        'satelite_data', 'image_data', 'video_data', 'prepared_data', 'scratch'
    ]
    summary = {}
    for d in sorted(dirs_to_check):
        if not os.path.exists(d):
            continue
        files_list = []
        dirs_list = []
        for r, ds, fs in os.walk(d):
            for f in fs:
                rel = os.path.relpath(os.path.join(r, f), '.')
                try:
                    sz = os.path.getsize(rel)
                except:
                    sz = -1
                files_list.append((rel, sz))
            for s in ds:
                dirs_list.append(os.path.relpath(os.path.join(r, s), '.'))
        summary[d] = {
            'total_files': len(files_list),
            'total_dirs': len(dirs_list),
            'subdirs': dirs_list[:15],
            'sample_files': files_list[:15]
        }
    
    # Also root files
    root_files = [f for f in os.listdir('.') if os.path.isfile(f)]
    summary['root_files'] = [(f, os.path.getsize(f)) for f in sorted(root_files)]
    
    with open('scratch/inventory_summary.json', 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2)
    print("Inventory saved to scratch/inventory_summary.json")

if __name__ == '__main__':
    inventory()
