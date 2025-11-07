#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
从mol文件批量生成Gaussian输入文件(.gjf)
支持优化和单点能计算
"""

import os
import sys

def read_mol_file(mol_file):
    """
    读取mol文件（V2000格式）
    返回原子列表：[(symbol, x, y, z), ...]
    """
    with open(mol_file, 'r') as f:
        lines = f.readlines()
    
    # 读取原子数（第4行第1个数字）
    n_atoms = int(lines[3].split()[0])
    
    # 读取原子坐标（从第5行开始，索引为4）
    atoms = []
    for i in range(4, 4 + n_atoms):
        parts = lines[i].split()
        x, y, z = float(parts[0]), float(parts[1]), float(parts[2])
        symbol = parts[3]
        atoms.append((symbol, x, y, z))
    
    return atoms

def generate_opt_gjf(mol_file, nproc=10, mem='16GB', 
                     method='B3LYP', basis='6-31G*', 
                     charge=0, spin=1, freq=True):
    """
    生成几何优化的gjf文件
    
    参数:
        mol_file: mol文件路径
        nproc: CPU核数
        mem: 内存
        method: 计算方法
        basis: 基组
        charge: 电荷
        spin: 自旋多重度
        freq: 是否进行频率分析
    """
    basename = os.path.splitext(mol_file)[0]
    gjf_file = f"{basename}_opt.gjf"
    chk_file = f"{basename}_opt.chk"
    
    # 读取坐标
    atoms = read_mol_file(mol_file)
    
    # 构建关键词
    keywords = f"#p {method}/{basis} opt"
    if freq:
        keywords += " freq"
    
    # 写入gjf文件
    with open(gjf_file, 'w') as f:
        f.write(f"%nproc={nproc}\n")
        f.write(f"%mem={mem}\n")
        f.write(f"%chk={chk_file}\n")
        f.write(f"{keywords}\n")
        f.write(f"\n")
        f.write(f"Geometry Optimization of {basename}\n")
        f.write(f"\n")
        f.write(f"{charge} {spin}\n")
        
        for symbol, x, y, z in atoms:
            f.write(f"{symbol:2s}  {x:12.6f}  {y:12.6f}  {z:12.6f}\n")
        
        f.write(f"\n")
    
    print(f"✓ 已生成: {gjf_file}")
    return gjf_file

def generate_sp_gjf(basename, nproc=10, mem='16GB',
                    method='B3LYP', basis='6-311++G(2d,2p)',
                    charge=0, spin=1):
    """
    生成单点能计算的gjf文件（使用优化后的结构）
    
    参数:
        basename: 分子名称（不含扩展名）
        其他参数同上
    """
    opt_chk = f"{basename}_opt.chk"
    sp_gjf = f"{basename}_sp.gjf"
    sp_chk = f"{basename}_sp.chk"
    
    # 写入gjf文件
    with open(sp_gjf, 'w') as f:
        f.write(f"%nproc={nproc}\n")
        f.write(f"%mem={mem}\n")
        f.write(f"%oldchk={opt_chk}\n")
        f.write(f"%chk={sp_chk}\n")
        f.write(f"#p {method}/{basis} geom=check guess=read\n")
        f.write(f"\n")
        f.write(f"Single Point Energy of {basename}\n")
        f.write(f"\n")
        f.write(f"{charge} {spin}\n")
        f.write(f"\n")
    
    print(f"✓ 已生成: {sp_gjf}")
    return sp_gjf

def main():
    """主程序"""
    print("="*60)
    print("  Gaussian输入文件生成器")
    print("="*60)
    print()
    
    # 配置参数
    config = {
        'nproc': 10,
        'mem': '16GB',
        'opt_method': 'B3LYP',
        'opt_basis': '6-31G*',
        'sp_method': 'B3LYP',
        'sp_basis': '6-311++G(2d,2p)',
        'charge': 0,
        'spin': 1,
        'freq': True
    }
    
    # 要处理的mol文件
    mol_files = ['SN.mol', 'TEG.mol', 'TMPTMA.mol']
    
    # 如果命令行有参数，使用命令行参数
    if len(sys.argv) > 1:
        mol_files = sys.argv[1:]
    
    print(f"配置:")
    print(f"  优化: {config['opt_method']}/{config['opt_basis']}")
    print(f"  单点能: {config['sp_method']}/{config['sp_basis']}")
    print(f"  CPU核数: {config['nproc']}")
    print(f"  内存: {config['mem']}")
    print(f"  频率分析: {'是' if config['freq'] else '否'}")
    print()
    
    success = 0
    fail = 0
    
    # 遍历所有分子
    for mol_file in mol_files:
        print(f"\n处理: {mol_file}")
        print("-" * 60)
        
        if not os.path.exists(mol_file):
            print(f"✗ 错误: 文件 {mol_file} 不存在")
            fail += 1
            continue
        
        try:
            basename = os.path.splitext(mol_file)[0]
            
            # 生成优化gjf
            generate_opt_gjf(
                mol_file,
                nproc=config['nproc'],
                mem=config['mem'],
                method=config['opt_method'],
                basis=config['opt_basis'],
                charge=config['charge'],
                spin=config['spin'],
                freq=config['freq']
            )
            
            # 生成单点能gjf
            generate_sp_gjf(
                basename,
                nproc=config['nproc'],
                mem=config['mem'],
                method=config['sp_method'],
                basis=config['sp_basis'],
                charge=config['charge'],
                spin=config['spin']
            )
            
            success += 1
            
        except Exception as e:
            print(f"✗ 错误: {e}")
            fail += 1
    
    # 统计
    print()
    print("=" * 60)
    print(f"生成完成！")
    print(f"  成功: {success}")
    print(f"  失败: {fail}")
    print("=" * 60)
    print()
    print("下一步:")
    print("  1. 检查生成的 .gjf 文件")
    print("  2. 运行Gaussian: g16 < xxx_opt.gjf > xxx_opt.log")
    print("  3. 或使用批处理脚本: bash gaussian_batch.sh")

if __name__ == "__main__":
    main()

