import os
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import gridspec

# ================= 1. Data preparation =================
BASE_DIR = Path(__file__).resolve().parent

# 模拟数据读取 (请确保你的CSV文件路径正确)
# 如果文件不存在，请确保路径正确或注释掉读取代码使用模拟数据
try:
    df_pub_raw = pd.read_csv(BASE_DIR / "doi_dist_publishers.csv")
    df_jou = pd.read_csv(BASE_DIR / "doi_dist_journals.csv")
    df_year = pd.read_csv(BASE_DIR / "doi_dist_years.csv")
except FileNotFoundError:
    print("Error: CSV files not found. Please ensure data files exist.")
    exit()

def normalize_publisher(name: str) -> str:
    if not isinstance(name, str): return str(name)
    mapping = {
        "Elsevier BV": "Elsevier",
        "Springer Science+Business Media": "Springer Nature",
        "Springer Nature": "Springer Nature",
        "Springer": "Springer Nature",
        "Nature Portfolio": "Springer Nature",
        "Institute of Electrical and Electronics Engineers (IEEE)": "IEEE",
        "American Chemical Society (ACS)": "ACS",
    }
    return mapping.get(name, name)

df_pub_raw["publisher_norm"] = df_pub_raw["publisher"].apply(normalize_publisher)
df_pub = (
    df_pub_raw.groupby("publisher_norm", as_index=False)["count"].sum().rename(
        columns={"publisher_norm": "publisher"}
    )
)

# Sort and keep top 10/15
df_pub = df_pub.sort_values("count", ascending=False).head(10)
df_jou = df_jou.sort_values("count", ascending=False).head(15)

# Save normalized debug file
normalized_csv_path = BASE_DIR / "doi_dist_publishers_normalized.csv"
df_pub.to_csv(normalized_csv_path, index=False)

# ================= 2. Aesthetics (Nature-style) =================
# Nature guidelines:
# - Sans-serif fonts (Arial or Helvetica)
# - Max width ~180mm (for double column), but we create a large figure for visibility
# - Tick marks pointing outward or minimal
# - Panel labels (a, b, c) in bold lowercase

COLOR_PRIMARY = "#3C5488"    # NPG Blue
COLOR_ACCENT = "#E64B35"     # NPG Red
COLOR_GREY = "#7B848F"
COLOR_PUB = "#00A087"        # NPG Green

plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.sans-serif'] = ['Arial', 'Helvetica', 'DejaVu Sans']
plt.rcParams['font.size'] = 10
plt.rcParams['axes.labelsize'] = 11
plt.rcParams['axes.titlesize'] = 12
plt.rcParams['xtick.labelsize'] = 10
plt.rcParams['ytick.labelsize'] = 10
plt.rcParams['axes.linewidth'] = 1.0 # Thinner spines
plt.rcParams['lines.linewidth'] = 1.5

# Helper to wrap long labels
def wrap_labels(labels, width=30):
    return ['\n'.join(textwrap.wrap(l, width)) for l in labels]

# ================= 3. Plotting logic =================

# Increase figure width to accommodate side-by-side horizontal bars
fig = plt.figure(figsize=(18, 14), dpi=300) 

# Use GridSpec for manual control over spacing
gs = gridspec.GridSpec(2, 2, height_ratios=[0.7, 1.3], wspace=0.35, hspace=0.3)

ax1 = fig.add_subplot(gs[0, :]) # Annual trend
ax2 = fig.add_subplot(gs[1, 0]) # Journal dist
ax3 = fig.add_subplot(gs[1, 1]) # Publisher dist

# --- Subplot 1: Annual trend ---
colors = [COLOR_ACCENT if x == df_year['count'].max() else COLOR_PRIMARY for x in df_year['count']]
bars1 = ax1.bar(df_year['pub_year'], df_year['count'], color=colors, alpha=0.9, width=0.7, zorder=3)

# Peak Annotation
peak_idx = df_year['count'].idxmax()
peak_val = df_year.loc[peak_idx, 'count']
peak_year = df_year.loc[peak_idx, 'pub_year']

ax1.annotate(f'Peak: {peak_val}', 
             xy=(peak_year, peak_val), 
             xytext=(peak_year - 5, peak_val), # Shift text left
             arrowprops=dict(facecolor=COLOR_ACCENT, arrowstyle='->', lw=1.5),
             fontsize=11, color=COLOR_ACCENT, va='center')

# Axis styling
ax1.set_ylabel('Number of Publications')
ax1.set_xlim(df_year['pub_year'].min()-1, df_year['pub_year'].max()+1)
ax1.spines['top'].set_visible(False)
ax1.spines['right'].set_visible(False)
ax1.grid(axis='y', color='#E0E0E0', linestyle='--', linewidth=0.5, zorder=0)

# Add panel label "a"
ax1.text(-0.03, 1.05, 'a', transform=ax1.transAxes, fontsize=16, fontweight='bold', va='bottom', ha='right')
ax1.set_title('Global Publication Trend (2000-2025)', fontsize=14, loc='left', pad=10)


# --- Subplot 2: Journals (Horizontal) ---
# Sort ascending for plotting (so largest is at top)
df_jou_plot = df_jou.sort_values('count', ascending=True)

# Wrap long journal names! This prevents the "collapsed axes" error
wrapped_journals = wrap_labels(df_jou_plot['journal'], width=40)

y_pos = range(len(df_jou_plot))
ax2.barh(y_pos, df_jou_plot['count'], color=COLOR_PRIMARY, alpha=0.9, height=0.7, zorder=3)

# Labels & Styling
ax2.set_yticks(y_pos)
ax2.set_yticklabels(wrapped_journals) # Use wrapped labels
ax2.set_xlabel('Publications')
ax2.spines['top'].set_visible(False)
ax2.spines['right'].set_visible(False)
ax2.grid(axis='x', color='#E0E0E0', linestyle='--', linewidth=0.5, zorder=0)

# Value annotations
max_width = df_jou_plot['count'].max()
ax2.set_xlim(0, max_width * 1.2) # Extra space for numbers
for i, v in enumerate(df_jou_plot['count']):
    ax2.text(v + (max_width*0.01), i, str(v), color='black', va='center', fontsize=9)

# Panel label "b"
ax2.text(-0.15, 1.02, 'b', transform=ax2.transAxes, fontsize=16, fontweight='bold', va='bottom', ha='right')
ax2.set_title('Top 15 Most Productive Journals', fontsize=14, loc='left', pad=10)


# --- Subplot 3: Publishers (Horizontal) ---
df_pub_plot = df_pub.sort_values('count', ascending=True)
wrapped_publishers = wrap_labels(df_pub_plot['publisher'], width=35)

y_pos_pub = range(len(df_pub_plot))
ax3.barh(y_pos_pub, df_pub_plot['count'], color=COLOR_PUB, alpha=0.9, height=0.7, zorder=3)

# Labels & Styling
ax3.set_yticks(y_pos_pub)
ax3.set_yticklabels(wrapped_publishers)
ax3.set_xlabel('Publications')
ax3.spines['top'].set_visible(False)
ax3.spines['right'].set_visible(False)
ax3.grid(axis='x', color='#E0E0E0', linestyle='--', linewidth=0.5, zorder=0)

# Value annotations
max_width_pub = df_pub_plot['count'].max()
ax3.set_xlim(0, max_width_pub * 1.2)
for i, v in enumerate(df_pub_plot['count']):
    ax3.text(v + (max_width_pub*0.01), i, str(v), color='black', va='center', fontsize=9)

# Panel label "c"
ax3.text(-0.15, 1.02, 'c', transform=ax3.transAxes, fontsize=16, fontweight='bold', va='bottom', ha='right')
ax3.set_title('Top Publishers Distribution', fontsize=14, loc='left', pad=10)


# ================= 4. Save outputs =================
current_dir = os.getcwd()
file_name_png = 'doi_analysis.png'
file_name_pdf = 'doi_analysis.pdf'
save_path_png = os.path.join(current_dir, file_name_png)
save_path_pdf = os.path.join(current_dir, file_name_pdf)

print("Generating figures...")

# Final layout adjustment
# We use tight_layout but with padding for the panel labels
plt.tight_layout(rect=[0, 0, 1, 0.97]) 

print(f"1. PNG: {save_path_png}")
plt.savefig(save_path_png, dpi=300, bbox_inches='tight', facecolor='white')

print(f"2. PDF: {save_path_pdf}")
plt.savefig(save_path_pdf, dpi=300, bbox_inches='tight', facecolor='white')

plt.show()