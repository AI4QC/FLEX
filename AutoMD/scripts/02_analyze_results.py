import os
import glob
import numpy as np
import pandas as pd
import subprocess

# ================= 配置 =================
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK_DIR = os.path.join(PROJECT_ROOT, "work_dir")
RESULT_FILE = os.path.join(PROJECT_ROOT, "results_summary.csv")
GMX_CMD = "gmx_mpi" # 分析用

def run_gmx_energy(edr_file, terms, output_xvg):
    """提取能量项"""
    if not os.path.exists(edr_file): return False
    
    # 构造输入: terms 以换行分隔，最后 0 退出
    input_str = "\n".join(terms) + "\n0\n"
    cmd = [GMX_CMD, "energy", "-f", edr_file, "-o", output_xvg]
    
    try:
        subprocess.run(cmd, input=input_str, text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except:
        return False

def parse_xvg(xvg_file):
    """读取 xvg 数据"""
    data = []
    if not os.path.exists(xvg_file): return np.array([])
    with open(xvg_file, 'r') as f:
        for line in f:
            if not line.startswith(("@", "#")):
                parts = line.split()
                if parts: data.append([float(x) for x in parts])
    return np.array(data)

def analyze_viscosity(edr_file, output_xvg):
    """使用 gmx energy -vis 计算粘度"""
    if not os.path.exists(edr_file): return np.nan
    
    # 选择 Pressure (通常在列表中直接选 Pressure 即可触发粘度计算)
    # 或者直接输入 'Pressure' 让 GMX 自动处理 PACF
    # 注意：某些版本跑不通，后续修改
    # 这里尝试最通用的 'Pressure'
    input_str = "Pressure\n0\n"
    cmd = [GMX_CMD, "energy", "-f", edr_file, "-vis", output_xvg]
    
    try:
        subprocess.run(cmd, input=input_str, text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        data = parse_xvg(output_xvg)
        if len(data) > 0:
            # 取最后 10% 的平均值作为收敛结果
            return np.mean(data[-int(len(data)*0.1):, 1])
    except:
        pass
    return np.nan

def main():
    results = []
    mol_dirs = glob.glob(os.path.join(WORK_DIR, "*"))
    print(f"Found {len(mol_dirs)} directories. Starting analysis...")
    
    for mol_dir in mol_dirs:
        mol_name = os.path.basename(mol_dir)
        prod_edr = os.path.join(mol_dir, "prod.edr")
        
        if not os.path.exists(prod_edr):
            continue
            
        print(f"Analyzing {mol_name}...")
        
        # 1. 密度
        dens_xvg = os.path.join(mol_dir, "density.xvg")
        run_gmx_energy(prod_edr, ["Density"], dens_xvg)
        dens_data = parse_xvg(dens_xvg)
        avg_density = np.mean(dens_data[100:, 1]) if len(dens_data) > 100 else np.nan
        
        # 2. 粘度
        visc_xvg = os.path.join(mol_dir, "viscosity.xvg")
        # 注意：这里简化处理，实际粘度需要复杂的 Green-Kubo 拟合
        # 这里仅尝试调用 gmx 自带的分析
        viscosity = analyze_viscosity(prod_edr, visc_xvg)
        
        results.append({
            "Molecule": mol_name,
            "Density (kg/m3)": avg_density,
            "Viscosity (Est.)": viscosity
        })
        
    df = pd.DataFrame(results)
    df.to_csv(RESULT_FILE, index=False)
    print(f"Done. Saved to {RESULT_FILE}")

if __name__ == "__main__":
    main()