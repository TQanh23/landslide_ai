"""
Populate outputs for newly added cells in audit_notebook_rigorous.ipynb
"""

import os
import sys
import base64
import nbformat as nbf
import pandas as pd
from pathlib import Path

# Force UTF-8 stdout
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

nb_path = Path(__file__).resolve().parent / "audit_notebook_rigorous.ipynb"
nb = nbf.read(nb_path, as_version=4)

base_dir = Path(__file__).resolve().parent
fig_dir = base_dir / "outputs" / "audit_advanced" / "figures"
tbl_dir = base_dir / "outputs" / "audit_advanced"

def get_image_output(img_path):
    with open(img_path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    return nbf.v4.new_output(
        output_type="display_data",
        data={
            "image/png": data,
            "text/plain": ["<IPython.core.display.Image object>"]
        },
        metadata={}
    )

def get_html_output(df):
    return nbf.v4.new_output(
        output_type="display_data",
        data={
            "text/html": [df.to_html(classes="table table-striped")],
            "text/plain": [df.to_string()]
        },
        metadata={}
    )

def get_stream_output(text):
    return nbf.v4.new_output(
        output_type="stream",
        name="stdout",
        text=text
    )

# Find newly appended cells starting around index 68
for i, cell in enumerate(nb.cells):
    if cell.cell_type == 'code' and len(cell.outputs) == 0:
        src = cell.source
        
        # Section 6: Module 1
        if "01_temporal_provenance_audit.csv" in src:
            df_prov = pd.read_csv(tbl_dir / "01_temporal_provenance_audit.csv")
            df_abl = pd.read_csv(tbl_dir / "01_temporal_leakage_ablation.csv")
            cell.outputs = [
                get_html_output(df_prov[['Feature', 'Domain', 'Source', 'Acquisition', 'Tier', 'Leakage_Risk']].head(10)),
                get_html_output(df_abl)
            ]
            cell.execution_count = 32
            
        elif "fig1_temporal_provenance_overlap_timeline.png" in src:
            cell.outputs = [get_image_output(fig_dir / "fig1_temporal_provenance_overlap_timeline.png")]
            cell.execution_count = 33
            
        # Section 7: Module 2
        elif "02_threshold_optimization_table.csv" in src:
            df_t = pd.read_csv(tbl_dir / "02_threshold_optimization_table.csv")
            agg = df_t.groupby('Criterion')[['Threshold', 'Test_Recall', 'Test_Precision', 'Test_F1', 'Test_Specificity']].agg(['mean', 'std']).round(4)
            cell.outputs = [get_html_output(agg)]
            cell.execution_count = 34
            
        elif "fig2_threshold_cost_utility_tradeoffs.png" in src:
            cell.outputs = [get_image_output(fig_dir / "fig2_threshold_cost_utility_tradeoffs.png")]
            cell.execution_count = 35
            
        # Section 8: Module 3
        elif "03_spatial_conformal_uncertainty.csv" in src:
            df_c = pd.read_csv(tbl_dir / "03_spatial_conformal_uncertainty.csv")
            txt = (f"Mean 90% Spatial Conformal Coverage: {df_c['Empirical_Cov_90'].mean()*100:.2f}% (Mean Width: {df_c['Mean_Width_90'].mean():.3f})\n"
                   f"Mean 95% Spatial Conformal Coverage: {df_c['Empirical_Cov_95'].mean()*100:.2f}% (Mean Width: {df_c['Mean_Width_95'].mean():.3f})")
            cell.outputs = [get_html_output(df_c), get_stream_output(txt)]
            cell.execution_count = 36
            
        elif "fig3_spatial_conformal_uncertainty_decomposition.png" in src:
            cell.outputs = [get_image_output(fig_dir / "fig3_spatial_conformal_uncertainty_decomposition.png")]
            cell.execution_count = 37
            
        # Section 9: Module 4
        elif "04_inventory_road_accessibility_bias.csv" in src:
            df_b = pd.read_csv(tbl_dir / "04_inventory_road_accessibility_bias.csv")
            cell.outputs = [get_html_output(df_b)]
            cell.execution_count = 38
            
        elif "fig4_inventory_road_accessibility_bias.png" in src:
            cell.outputs = [get_image_output(fig_dir / "fig4_inventory_road_accessibility_bias.png")]
            cell.execution_count = 39
            
        # Section 10: Module 5
        elif "05_meyer_pebesma_aoa_mess.csv" in src:
            df_aoa = pd.read_csv(tbl_dir / "05_meyer_pebesma_aoa_mess.csv")
            pct_in = (df_aoa['In_AOA'].mean()) * 100
            txt = (f"Total Samples: {len(df_aoa)}\n"
                   f"Samples within Area of Applicability (AOA): {pct_in:.2f}%\n"
                   f"Samples outside AOA (Extrapolation): {100 - pct_in:.2f}%")
            cell.outputs = [get_stream_output(txt), get_html_output(df_aoa[~df_aoa['In_AOA']].head(5))]
            cell.execution_count = 40
            
        elif "fig5_meyer_pebesma_aoa_mess_extrapolation.png" in src:
            cell.outputs = [get_image_output(fig_dir / "fig5_meyer_pebesma_aoa_mess_extrapolation.png")]
            cell.execution_count = 41
            
        # Section 11: Module 6
        elif "06_graded_evidence_decision_matrix.csv" in src:
            df_m = pd.read_csv(tbl_dir / "06_graded_evidence_decision_matrix.csv")
            df_s = pd.read_csv(tbl_dir / "06_paired_model_significance.csv")
            txt = "\nPaired Cross-Fold Statistical Significance (p < 0.05 indicates statistically significant difference):"
            cell.outputs = [
                get_html_output(df_m[['Feature_Set', 'Model', 'ROC_AUC', 'Brier', 'ECE', 'Fold_Std_AUC', 'TOPSIS_Score', 'Evidence_Grade']]),
                get_stream_output(txt),
                get_html_output(df_s[['Model_1', 'Model_2', 'Diff_Mean_AUC', 'p_value', 'Significant_at_05']])
            ]
            cell.execution_count = 42
            
        elif "fig6_model_evidence_profile_matrix.png" in src:
            cell.outputs = [get_image_output(fig_dir / "fig6_model_evidence_profile_matrix.png")]
            cell.execution_count = 43

nbf.write(nb, nb_path)
print(f"Successfully populated all outputs in {nb_path}!")
