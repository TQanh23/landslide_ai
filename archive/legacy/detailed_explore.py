import os
import glob
import json

def explore():
    print("=== CONFIG ===")
    for f in glob.glob('config/**', recursive=True):
        if os.path.isfile(f):
            print(f)
            
    print("\n=== MANIFESTS ===")
    for f in glob.glob('manifests/**', recursive=True):
        if os.path.isfile(f):
            print(f)

    print("\n=== REPORTS ===")
    for f in glob.glob('reports/**', recursive=True):
        if os.path.isfile(f):
            print(f)

    print("\n=== RESULTS SUBDIRS ===")
    res_subdirs = sorted([d for d in os.listdir('results') if os.path.isdir(os.path.join('results', d))])
    print(res_subdirs)

    print("\n=== TRAINED MODELS ===")
    for f in glob.glob('trained_models/**', recursive=True):
        if os.path.isfile(f):
            print(f)

    print("\n=== PREPARED DATA ===")
    for f in glob.glob('prepared_data/**', recursive=True):
        if os.path.isfile(f):
            print(f)

    print("\n=== LSA_ENSEMBLE ===")
    for f in os.listdir('LSA_ensemble'):
        p = os.path.join('LSA_ensemble', f)
        print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")

    print("\n=== SAPA_DATA ===")
    for f in os.listdir('sapa_data'):
        p = os.path.join('sapa_data', f)
        print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")

    print("\n=== WSN_DATA ===")
    for f in os.listdir('wsn_data'):
        p = os.path.join('wsn_data', f)
        print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")

    print("\n=== HN_DATA ===")
    for f in os.listdir('HN_data'):
        p = os.path.join('HN_data', f)
        print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")

if __name__ == '__main__':
    explore()
