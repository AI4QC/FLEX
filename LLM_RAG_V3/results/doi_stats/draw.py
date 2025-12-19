import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import io
import os
import matplotlib.ticker as ticker
from matplotlib.patches import Patch

# ================= 1. Data preparation (unchanged) =================
data_publishers = """publisher,count
Elsevier BV,2103
Wiley,1755
American Chemical Society,943
Nature Portfolio,698
Royal Society of Chemistry,560
Springer Science+Business Media,420
Hindawi Publishing Corporation,80
Multidisciplinary Digital Publishing Institute,60
National Academy of Sciences,47
Springer Nature,23
"""

data_journals = """journal,count
Journal of Power Sources,610
Nature Communications,542
Advanced Energy Materials,445
ACS Applied Materials & Interfaces,404
Advanced Functional Materials,344
Journal of Materials Chemistry A,318
Advanced Materials,257
Advanced Science,257
Small,203
Energy storage materials,197
Nano-Micro Letters,195
ACS Applied Energy Materials,170
Energy & Environmental Science,154
Chemical Engineering Journal,144
Science China Materials,141
"""

data_years = """pub_year,count
2000,11
2001,25
2002,14
2003,24
2004,18
2005,26
2006,28
2007,23
2008,43
2009,43
2010,38
2011,49
2012,69
2013,127
2014,172
2015,228
2016,263
2017,348
2018,422
2019,524
2020,648
2021,698
2022,831
2023,949
2024,636
2025,523
"""

# Load inline CSV data
df_pub = pd.read_csv(io.StringIO(data_publishers))
df_jou = pd.read_csv(io.StringIO(data_journals))
df_year = pd.read_csv(io.StringIO(data_years))

# ================= 2. Flagship-journal styling (Aesthetics) =================
# Define a Nature-inspired palette
COLOR_PRIMARY = "#3C5488"    # Classic deep blue often used in Nature figures
COLOR_ACCENT = "#E64B35"     # Accent color for peaks
COLOR_GREY = "#7B848F"       # Supporting gray
COLOR_LIGHT_GREY = "#F0F0F0" # Grid lines

# Global font settings (prefer Helvetica or Arial)
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.sans-serif'] = ['Arial', 'Helvetica', 'DejaVu Sans']
plt.rcParams['text.color'] = '#333333' # Soft dark gray text for readability
plt.rcParams['axes.labelcolor'] = '#333333'
plt.rcParams['xtick.color'] = '#333333'
plt.rcParams['ytick.color'] = '#333333'
plt.rcParams['font.size'] = 12

# ================= 3. Plotting logic =================

# Use constrained_layout to reduce overlapping
fig = plt.figure(figsize=(16, 12), dpi=300, constrained_layout=True)
gs = fig.add_gridspec(2, 2, height_ratios=[0.8, 1.2]) # Top row ~40%, bottom row ~60%

ax1 = fig.add_subplot(gs[0, :]) # Annual trend (full width)
ax2 = fig.add_subplot(gs[1, 0]) # Journal distribution
ax3 = fig.add_subplot(gs[1, 1]) # Publisher distribution

# --- Subplot 1: Annual trend (bar chart) ---
# Use blue for typical years and highlight the peak year in red
colors = [COLOR_ACCENT if x == df_year['count'].max() else COLOR_PRIMARY for x in df_year['count']]
bars1 = ax1.bar(df_year['pub_year'], df_year['count'], color=colors, alpha=0.85, width=0.75, zorder=3)

# Annotate the peak year
peak_idx = df_year['count'].idxmax()
peak_val = df_year.loc[peak_idx, 'count']
peak_year = df_year.loc[peak_idx, 'pub_year']
ax1.annotate(f'Peak: {peak_val}', xy=(peak_year, peak_val), xytext=(peak_year-4, peak_val+50),
             arrowprops=dict(facecolor=COLOR_ACCENT, arrowstyle='->', lw=1.5),
             fontsize=12, fontweight='bold', color=COLOR_ACCENT)

# Styling tweaks
ax1.set_title('a  Global Publication Trend (2000-2025)', fontsize=16, fontweight='bold', loc='left', pad=20)
ax1.set_ylabel('Number of Publications', fontsize=12, labelpad=10)
ax1.spines['top'].set_visible(False)
ax1.spines['right'].set_visible(False)
ax1.spines['left'].set_linewidth(1.5)
ax1.spines['bottom'].set_linewidth(1.5)
ax1.grid(axis='y', color=COLOR_LIGHT_GREY, linestyle='--', zorder=0)
ax1.set_xlim(1999, 2026)

# --- Subplot 2: Top 15 journals (horizontal bar chart) ---
df_jou_sorted = df_jou.sort_values('count', ascending=True) # Sort descending to place the largest bar at the top
y_pos = range(len(df_jou_sorted))
bars2 = ax2.barh(y_pos, df_jou_sorted['count'], color=COLOR_PRIMARY, alpha=0.85, height=0.65, zorder=3)

# Styling tweaks
ax2.set_yticks(y_pos)
ax2.set_yticklabels(df_jou_sorted['journal'], fontsize=11) # Left-align journal names
ax2.set_title('b  Top 15 Most Productive Journals', fontsize=16, fontweight='bold', loc='left', pad=20)
ax2.set_xlabel('Publications', fontsize=12)
ax2.spines['top'].set_visible(False)
ax2.spines['right'].set_visible(False)
ax2.spines['left'].set_linewidth(1.5)
ax2.spines['bottom'].set_linewidth(1.5)
ax2.grid(axis='x', color=COLOR_LIGHT_GREY, linestyle='--', zorder=0)

# Add value labels to the right of each bar
max_width = df_jou_sorted['count'].max()
ax2.set_xlim(0, max_width * 1.15) # Leave room for the numeric annotations
for i, v in enumerate(df_jou_sorted['count']):
    ax2.text(v + (max_width*0.02), i, str(v), color='black', va='center', fontsize=10)

# --- Subplot 3: Top publishers (horizontal bar chart) ---
df_pub_sorted = df_pub.sort_values('count', ascending=True)
y_pos_pub = range(len(df_pub_sorted))
bars3 = ax3.barh(y_pos_pub, df_pub_sorted['count'], color='#00A087', alpha=0.85, height=0.65, zorder=3) # Use a distinct green for contrast

# Styling tweaks
ax3.set_yticks(y_pos_pub)
ax3.set_yticklabels(df_pub_sorted['publisher'], fontsize=11)
ax3.set_title('c  Top Publishers Distribution', fontsize=16, fontweight='bold', loc='left', pad=20)
ax3.set_xlabel('Publications', fontsize=12)
ax3.spines['top'].set_visible(False)
ax3.spines['right'].set_visible(False)
ax3.spines['left'].set_linewidth(1.5)
ax3.spines['bottom'].set_linewidth(1.5)
ax3.grid(axis='x', color=COLOR_LIGHT_GREY, linestyle='--', zorder=0)

# Add value labels to the right of each bar
max_width_pub = df_pub_sorted['count'].max()
ax3.set_xlim(0, max_width_pub * 1.15)
for i, v in enumerate(df_pub_sorted['count']):
    ax3.text(v + (max_width_pub*0.02), i, str(v), color='black', va='center', fontsize=10)

# ================= 4. Save outputs =================

# Determine output paths relative to the current working directory
current_dir = os.getcwd()
file_name_png = 'doi_analysis.png'
file_name_pdf = 'doi_analysis.pdf'
save_path_png = os.path.join(current_dir, file_name_png)
save_path_pdf = os.path.join(current_dir, file_name_pdf)

print("Generating figures...")
print(f"1. PNG (preview): {save_path_png}")
print(f"2. PDF (manuscript-quality): {save_path_pdf}")

# Save to disk
plt.savefig(save_path_png, dpi=300, bbox_inches='tight', facecolor='white')
plt.savefig(save_path_pdf, dpi=300, bbox_inches='tight', facecolor='white')

# Display in the active matplotlib backend
plt.show()
