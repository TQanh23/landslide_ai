import os
import glob

print("=== SATELITE_DATA ===")
for f in os.listdir('satelite_data'):
    p = os.path.join('satelite_data', f)
    print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")

print("\n=== IMAGE_DATA ===")
for f in os.listdir('image_data'):
    p = os.path.join('image_data', f)
    print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")

print("\n=== VIDEO_DATA ===")
for f in os.listdir('video_data')[:10]:
    p = os.path.join('video_data', f)
    print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")

print("\n=== DATA SUBDIRS ===")
for f in os.listdir('data'):
    p = os.path.join('data', f)
    print(f"{'DIR ' if os.path.isdir(p) else 'FILE'} {p}")
