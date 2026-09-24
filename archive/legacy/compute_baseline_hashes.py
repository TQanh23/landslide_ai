import os
import hashlib
import json

def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def main():
    targets = [
        'results/m5',
        'results/m8',
        'results/m9',
        'trained_models',
        'manifests',
        'config',
        'reports',
        'prepared_data'
    ]
    
    hashes = {}
    for t in targets:
        if os.path.isfile(t):
            hashes[t.replace('\\', '/')] = get_sha256(t)
        elif os.path.isdir(t):
            for r, ds, fs in os.walk(t):
                for f in fs:
                    p = os.path.join(r, f)
                    rel = p.replace('\\', '/')
                    hashes[rel] = get_sha256(p)
                    
    with open('scratch/baseline_hashes.json', 'w', encoding='utf-8') as f:
        json.dump(hashes, f, indent=2)
        
    print(f"Computed baseline hashes for {len(hashes)} files.")
    
    # Specifically check M5
    m5_path = 'results/m5/temporally_valid_dataset.parquet'
    print(f"M5 hash: {hashes.get(m5_path)}")
    expected_m5 = "9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711"
    assert hashes.get(m5_path) == expected_m5, f"M5 Hash mismatch! {hashes.get(m5_path)} != {expected_m5}"
    print("M5 hash assertion: PASSED")

if __name__ == '__main__':
    main()
