import os
import glob
import subprocess
import shutil
import time
import logging
import getpass
from rdkit import Chem
from rdkit.Chem import Descriptors

# ================= 配置区域 =================
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XYZ_DIR = os.path.join(PROJECT_ROOT, "input_xyz")
TEMPLATE_DIR = os.path.join(PROJECT_ROOT, "templates")
WORK_DIR = os.path.join(PROJECT_ROOT, "work_dir")
LOG_FILE = os.path.join(PROJECT_ROOT, "pipeline.log")

# 任务控制
MAX_CONCURRENT_JOBS = 95
CHECK_INTERVAL = 300
USER_NAME = getpass.getuser()

# 模拟体系参数
TARGET_TEMP = 298.15
N_MOLECULES = 1500         # 分子总数

# Slurm 脚本模板

SLURM_TEMPLATE = """#!/bin/bash
#SBATCH -J MD_{mol_name}
#SBATCH -p q_ysuan
#SBATCH -o job_%j.log
#SBATCH -n 64

echo "=== Job Started at `date` ==="
echo "Working Directory: $PWD"

# 1. 加载 GROMACS
spack load gromacs@2024.1

# 2. 激活环境
source ~/.bashrc
conda activate md_lab

export OMP_NUM_THREADS=1

# === GROMACS 模拟流程 ===
# 注意：system_init.gro 已经由 Packmol 在前处理阶段生成好了

# 1. EM (能量最小化)
echo "--> [Step 1] Starting EM..."
gmx_mpi grompp -f em.mdp -c system_init.gro -p topol.top -o em.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm em

# 2. NVT
echo "--> [Step 2] Starting NVT..."
gmx_mpi grompp -f nvt.mdp -c em.gro -p topol.top -o nvt.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm nvt

# 3. NPT
echo "--> [Step 3] Starting NPT..."
gmx_mpi grompp -f npt.mdp -c nvt.gro -p topol.top -o npt.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm npt

# 4. Production
echo "--> [Step 4] Starting Production..."
gmx_mpi grompp -f prod.mdp -c npt.gro -p topol.top -o prod.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm prod

echo "=== Job Finished at `date` ==="
"""

# ================= 日志初始化 =================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ================= 功能函数 =================

def run_cmd(cmd, cwd=None):
    try:
        subprocess.check_call(cmd, shell=True, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError as e:
        logger.error(f"Command failed in {cwd}: {cmd}")
        raise e

def get_running_jobs_count():
    try:
        cmd = f"squeue -u {USER_NAME} -h | wc -l"
        result = subprocess.check_output(cmd, shell=True)
        return int(result.strip())
    except Exception:
        return MAX_CONCURRENT_JOBS

def prepare_mol_files(xyz_path, work_path, mol_name):
    """准备 mol2 (给Antechamber) 和 pdb (给Packmol)"""
    os.chdir(work_path)
    # 生成 mol2
    run_cmd(f"obabel -ixyz {xyz_path} -omol2 -O {mol_name}.mol2 --gen3d")
    # 生成 pdb
    run_cmd(f"obabel -ixyz {xyz_path} -opdb -O {mol_name}.pdb --gen3d")

def generate_topology(mol_name, work_path):
    os.chdir(work_path)
    mol2_file = f"{mol_name}.mol2"
    cmd_ante = f"antechamber -i {mol2_file} -fi mol2 -o {mol_name}_gaff.mol2 -fo mol2 -at gaff2 -c bcc -nc 0 -pf y"
    run_cmd(cmd_ante, cwd=work_path)
    cmd_acpype = f"acpype -i {mol_name}_gaff.mol2 -b {mol_name}"
    run_cmd(cmd_acpype, cwd=work_path)
    acpype_dir = f"{mol_name}.acpype"
    if os.path.exists(acpype_dir):
        for f in glob.glob(os.path.join(acpype_dir, "*")):
            shutil.copy(f, ".")

def run_packmol_build(mol_name, work_path):
    """使用 Packmol 构建盒子，然后用 OpenBabel 转为 gro"""
    os.chdir(work_path)
    
    # 1. 计算盒子大小
    # Packmol 可以处理得稍微紧一点，我们设初始密度 0.8 g/cm3
    INIT_DENSITY = 0.8 
    mol = Chem.MolFromMol2File(f"{mol_name}.mol2", removeHs=False)
    mw = Descriptors.ExactMolWt(mol) if mol else 100.0
    vol_nm3 = (N_MOLECULES * mw) / (602.2 * INIT_DENSITY)
    box_L = round(vol_nm3 ** (1/3) + 0.2, 3)
    # 单位！Packmol 用的是埃 (Angstrom)，不仅要 *10，还要考虑边界缓冲 (tolerance 2.0)
    # 把分子限制在 盒子中心到边界减去 2A 的范围内
    box_angstrom = box_L * 10.0
    
    logger.info(f"Packmol Build: Box={box_L} nm, MW={mw:.1f}")

    # 2. 编写 Packmol 输入文件
    pack_inp = f"""
tolerance 2.0
filetype pdb
output system_init.pdb

structure {mol_name}.pdb
  number {N_MOLECULES}
  inside box 0. 0. 0. {box_angstrom} {box_angstrom} {box_angstrom}
end structure
"""
    with open("pack.inp", "w") as f:
        f.write(pack_inp)
        
    # 3. 运行 Packmol
    # packmol 可能会从 stdin 读取，或者 packmol < pack.inp
    # 注意：conda 安装的 packmol 命令通常就是 'packmol'
    with open("pack.inp", "r") as infile:
        with open("packmol.log", "w") as outfile:
            subprocess.run("packmol", stdin=infile, stdout=outfile, cwd=work_path, check=True)
            
    # 4. 将生成的 PDB 转换为 GRO (使用 OpenBabel，不需要 GMX)
    # 这一步解决了登录节点没有 gmx 的问题
    # 同时在 gro 文件末尾写入盒子大小 (obabel 生成的 gro 盒子大小有时不准，手动指定一下稳妥)
    run_cmd(f"obabel -ipdb system_init.pdb -ogro -O system_init_raw.gro")
    
    # OpenBabel 生成的 gro 盒子尺寸可能为0或不准，我们需要用修正盒子
    # GRO 文件最后一行格式: v1(x) v2(y) v3(z) (单位 nm)
    
    with open("system_init_raw.gro", "r") as f:
        lines = f.readlines()
    
    # 替换最后一行盒子向量
    lines[-1] = f"   {box_L:.5f}   {box_L:.5f}   {box_L:.5f}\n"
    
    with open("system_init.gro", "w") as f:
        f.writelines(lines)

def prepare_slurm_script(mol_name, work_path):
    for mdp in glob.glob(os.path.join(TEMPLATE_DIR, "*.mdp")):
        shutil.copy(mdp, work_path)
        
    # 修改 TOP 文件 (N_MOLECULES)
    top_file = os.path.join(work_path, f"{mol_name}_GMX.top")
    final_top = os.path.join(work_path, "topol.top")
    with open(top_file, 'r') as f:
        lines = f.readlines()
    new_lines = []
    mol_section = False
    for line in lines:
        if line.strip().startswith("[ molecules ]"):
            mol_section = True
            new_lines.append(line)
            continue
        if mol_section and line.strip() and not line.strip().startswith(";"):
            parts = line.split()
            if len(parts) >= 1:
                new_lines.append(f"{parts[0]}   {N_MOLECULES}\n")
        else:
            new_lines.append(line)
    with open(final_top, 'w') as f:
        f.writelines(new_lines)

    # 生成 Slurm
    slurm_content = SLURM_TEMPLATE.format(mol_name=mol_name)
    slurm_path = os.path.join(work_path, "run.slurm")
    with open(slurm_path, 'w') as f:
        f.write(slurm_content)

def main():
    if not os.path.exists(WORK_DIR):
        os.makedirs(WORK_DIR)
    
    logger.info(">>> Pipeline Daemon (Packmol Edition) Started.")
    
    while True:
        xyz_files = glob.glob(os.path.join(XYZ_DIR, "*.xyz"))
        current_jobs = get_running_jobs_count()
        slots_available = MAX_CONCURRENT_JOBS - current_jobs
        
        logger.info(f"Queue: {current_jobs}/{MAX_CONCURRENT_JOBS}. Slots: {slots_available}")
        
        if slots_available <= 0:
            time.sleep(CHECK_INTERVAL)
            continue
            
        submitted_count = 0
        for xyz_file in xyz_files:
            if submitted_count >= slots_available: break
            mol_name = os.path.splitext(os.path.basename(xyz_file))[0]
            mol_dir = os.path.join(WORK_DIR, mol_name)
            flag_file = os.path.join(mol_dir, "SUBMITTED.flag")
            error_file = os.path.join(mol_dir, "ERROR.flag")
            
            if os.path.exists(flag_file) or os.path.exists(error_file): continue
                
            try:
                if not os.path.exists(mol_dir): os.makedirs(mol_dir)
                logger.info(f"Processing {mol_name}...")
                
                # 1. 准备文件 (mol2 和 pdb)
                prepare_mol_files(xyz_file, mol_dir, mol_name)
                
                # 2. 生成拓扑
                generate_topology(mol_name, mol_dir)
                
                # 3. 使用 Packmol 建盒子 (Login节点完成，生成 system_init.gro)
                run_packmol_build(mol_name, mol_dir)
                
                # 4. 准备 Slurm
                prepare_slurm_script(mol_name, mol_dir)
                
                # 5. 提交
                subprocess.run(["sbatch", "run.slurm"], cwd=mol_dir, check=True)
                
                with open(flag_file, 'w') as f: f.write(f"Submitted: {time.ctime()}")
                logger.info(f"--> Submitted {mol_name}")
                submitted_count += 1
                
            except Exception as e:
                logger.error(f"Error on {mol_name}: {str(e)}")
                with open(error_file, 'w') as f: f.write(str(e))
        
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()