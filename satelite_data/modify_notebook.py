import nbformat
import sys

notebook_path = "d:/landslide_ai/satelite_data/generate_lsa_spatial_dataset.ipynb"

# Load notebook
with open(notebook_path, 'r', encoding='utf-8') as f:
    nb = nbformat.read(f, as_version=4)

# Find the cell that extracts the data and replace it
extraction_code_found = False
for cell in nb.cells:
    if cell.cell_type == 'code':
        if 'url = final_fc.getDownloadURL(' in cell.source or 'Extracting data to local dataframe' in cell.source:
            cell.source = """print("Extracting data in chunks to avoid memory limits...")

import time

# We'll convert final_fc to a list to process in chunks.
# To prevent EE memory limit during conversion, it's sometimes necessary 
# to chunk the sampling process itself, but chunking the feature collection extraction often works.
chunk_size = 500
final_fc_size = final_fc.size().getInfo()
print(f"Total features to extract: {final_fc_size}")

fc_list = final_fc.toList(final_fc_size)
dfs = []
selectors = ['lon', 'lat'] + composite.bandNames().getInfo() + ['landslide_presence']

for i in range(0, final_fc_size, chunk_size):
    end_idx = min(i + chunk_size, final_fc_size)
    print(f"Processing chunk {i} to {end_idx}...")
    chunk_fc = ee.FeatureCollection(fc_list.slice(i, end_idx))
    
    url = chunk_fc.getDownloadURL(
        filetype='csv',
        selectors=selectors,
        filename=f'lsa_dataset_chunk_{i}'
    )
    df_chunk = pd.read_csv(url)
    dfs.append(df_chunk)
    
    # Sleep to prevent rapid API requests
    time.sleep(2)

df_final = pd.concat(dfs, ignore_index=True)

# Create lat and lon columns if not present
if 'system:index' in df_final.columns:
    pass"""
            extraction_code_found = True
            break

if extraction_code_found:
    with open(notebook_path, 'w', encoding='utf-8') as f:
        nbformat.write(nb, f)
    print("Notebook updated successfully with chunking logic.")
else:
    print("Could not find the target cell to replace.")
