import json

file_path = r"d:\landslide_ai\satelite_data\generate_lsa_spatial_dataset (1).ipynb"
with open(file_path, "r", encoding="utf-8") as f:
    nb = json.load(f)

for i, cell in enumerate(nb["cells"]):
    # Match the cells by checking source content
    
    if cell["cell_type"] == "markdown" and "Prepare the negative-sampling region" in "".join(cell["source"]):
        nb["cells"][i]["source"] = [
            "## Prepare the negative-sampling region\n",
            "Buffers positive points by 1km to avoid sampling negatives too close to known landslides. Then, we use `randomPoints` to cheaply generate negative geometries, just like how we handle the positive points."
        ]
        
    elif cell["cell_type"] == "code" and "pos_buffer = pos_fc_yenbai.geometry().buffer(1000)" in "".join(cell["source"]):
        nb["cells"][i]["source"] = [
            "print(\"Preparing negative sampling geometries...\")\n",
            "# Buffer positive points by 1km to avoid sampling negatives too close to known landslides\n",
            "pos_buffer = pos_fc_yenbai.geometry().buffer(1000)\n",
            "neg_roi = yenbai.difference(pos_buffer)\n",
            "\n",
            "def set_negative(feat):\n",
            "    return feat.set('landslide_presence', 0)\n",
            "\n",
            "# Generate random negative points within the valid region\n",
            "neg_fc = ee.FeatureCollection.randomPoints(\n",
            "    region=neg_roi, \n",
            "    points=num_negative_samples, \n",
            "    seed=42\n",
            ").map(set_negative)\n",
            "\n",
            "print(f\"Generated {neg_fc.size().getInfo()} negative geometries.\")"
        ]
        # Also clean up outputs/execution_count since we modified the code
        nb["cells"][i]["outputs"] = []
        nb["cells"][i]["execution_count"] = None
        
    elif cell["cell_type"] == "markdown" and "Extract data in spatial tiles" in "".join(cell["source"]):
        nb["cells"][i]["source"] = [
            "## Extract data\n",
            "Download positive and negative samples using `sampleRegions`."
        ]
        
    elif cell["cell_type"] == "code" and "Downloading negative samples in spatial tiles" in "".join(cell["source"]):
        nb["cells"][i]["source"] = [
            "import time\n",
            "\n",
            "selectors = ['lon', 'lat'] + composite.bandNames().getInfo() + ['landslide_presence']\n",
            "dfs = []\n",
            "\n",
            "print(\"Downloading positive samples...\")\n",
            "t0 = time.time()\n",
            "url = pos_sampled.getDownloadURL(\n",
            "    filetype='csv',\n",
            "    selectors=selectors,\n",
            "    filename='lsa_dataset_positive'\n",
            ")\n",
            "dfs.append(pd.read_csv(url))\n",
            "print(f\"  Done in {time.time() - t0:.1f}s ({len(dfs[0])} points).\")\n",
            "\n",
            "print(\"Sampling negative locations...\")\n",
            "neg_sampled = composite.sampleRegions(\n",
            "    collection=neg_fc,\n",
            "    scale=30,\n",
            "    geometries=True,\n",
            "    tileScale=4\n",
            ")\n",
            "neg_sampled = neg_sampled.map(add_coords)\n",
            "\n",
            "print(\"Downloading negative samples...\")\n",
            "t0 = time.time()\n",
            "neg_url = neg_sampled.getDownloadURL(\n",
            "    filetype='csv',\n",
            "    selectors=selectors,\n",
            "    filename='lsa_dataset_negative'\n",
            ")\n",
            "dfs.append(pd.read_csv(neg_url))\n",
            "print(f\"  Done in {time.time() - t0:.1f}s ({len(dfs[1])} points).\")\n",
            "\n",
            "df_final = pd.concat(dfs, ignore_index=True)\n",
            "print(f\"\\nExtracted {len(df_final)} total samples.\")"
        ]
        nb["cells"][i]["outputs"] = []
        nb["cells"][i]["execution_count"] = None

with open(file_path, "w", encoding="utf-8") as f:
    json.dump(nb, f, indent=1)
    # add trailing newline
    f.write('\n')

print("Notebook updated successfully.")
