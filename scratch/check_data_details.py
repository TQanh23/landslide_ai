import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

print("=== DATA SUBDIRS ===")
for item in os.listdir('data'):
    p = os.path.join('data', item)
    print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")
    if os.path.isdir(p):
        for sub in os.listdir(p)[:5]:
            print(f"    {sub}")

print("\n=== SATELITE_DATA/DATA ===")
if os.path.exists('satelite_data/data'):
    for item in os.listdir('satelite_data/data'):
        p = os.path.join('satelite_data/data', item)
        print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")
