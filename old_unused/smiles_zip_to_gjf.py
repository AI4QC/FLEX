#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
SMILES → MOL → GJF 批处理脚本

功能
- 从压缩包(.zip)中读取包含 SMILES 的文件(.smi/.txt/.csv)
- 通过 Open Babel 或 RDKit 生成三维结构的 .mol 文件
- 基于现有模板批量生成 Gaussian 输入文件：*_opt.gjf 和 *_sp.gjf

依赖（两者任选其一）
- Open Babel CLI: obabel 可执行程序
- RDKit (Python)：pip/conda 安装后可用

用法示例
  python smiles_zip_to_gjf.py molecules.zip --driver obabel \
    --nprocs 64 --mem 20GB \
    --opt-method B3LYP --opt-basis "6-31G*" \
    --sp-method B3LYP --sp-basis "6-311++G(2d,2p)"

默认参数与 gaussian_batch.sh 对齐。
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple


# ----------------------------- 数据模型 -----------------------------

@dataclass
class SmilesEntry:
    name: str
    smiles: str
    charge: int = 0
    spin: int = 1


# ----------------------------- 解析输入 -----------------------------

SMI_LINE_RE = re.compile(r"^\s*([^#\s]+)(?:\s+(.+?))?\s*$")


def read_smiles_from_smi_or_txt(path: str) -> List[SmilesEntry]:
    entries: List[SmilesEntry] = []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for idx, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = SMI_LINE_RE.match(line)
            if not m:
                continue
            smiles = m.group(1).strip()
            name = (m.group(2) or f"mol_{idx}").strip()
            entries.append(SmilesEntry(name=name, smiles=smiles))
    return entries


def read_smiles_from_csv(path: str) -> List[SmilesEntry]:
    with open(path, "r", encoding="utf-8", errors="ignore", newline="") as f:
        reader = csv.DictReader(f)
        # 尝试匹配列名
        cols = {c.lower(): c for c in reader.fieldnames or []}
        smile_key = cols.get("smiles") or cols.get("smile") or cols.get("smilestring")
        name_key = cols.get("name") or cols.get("id") or cols.get("title")
        charge_key = cols.get("charge")
        spin_key = cols.get("spin") or cols.get("multiplicity")
        if not smile_key:
            raise ValueError(f"CSV 缺少 SMILES 列: {path}")
        entries: List[SmilesEntry] = []
        for i, row in enumerate(reader, 1):
            s = (row.get(smile_key) or "").strip()
            if not s:
                continue
            n = (row.get(name_key) or f"mol_{i}").strip()
            try:
                q = int((row.get(charge_key) or "0").strip()) if charge_key else 0
            except Exception:
                q = 0
            try:
                m = int((row.get(spin_key) or "1").strip()) if spin_key else 1
            except Exception:
                m = 1
            entries.append(SmilesEntry(name=n, smiles=s, charge=q, spin=m))
    return entries


def collect_smiles_from_zip(zip_path: str) -> List[SmilesEntry]:
    entries: List[SmilesEntry] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        # 只解压文本文件到临时目录
        with tempfile.TemporaryDirectory(prefix="smiles_zip_") as tmpdir:
            for info in zf.infolist():
                lower = info.filename.lower()
                if lower.endswith((".smi", ".txt", ".csv")) and not info.is_dir():
                    target = os.path.join(tmpdir, os.path.basename(info.filename))
                    with zf.open(info, "r") as src, open(target, "wb") as dst:
                        dst.write(src.read())
                    if lower.endswith((".smi", ".txt")):
                        entries.extend(read_smiles_from_smi_or_txt(target))
                    elif lower.endswith(".csv"):
                        entries.extend(read_smiles_from_csv(target))
    # 去重：同名保留第一次
    seen = set()
    unique: List[SmilesEntry] = []
    for e in entries:
        if e.name in seen:
            continue
        seen.add(e.name)
        unique.append(e)
    return unique


# ----------------------------- 结构生成 -----------------------------

def have_obabel() -> bool:
    return shutil.which("obabel") is not None


def gen3d_with_obabel(entry: SmilesEntry, out_mol: str) -> None:
    # obabel -:"SMILES" --gen3d -h -O name.mol
    cmd = [
        "obabel",
        f"-:{entry.smiles}",
        "--gen3d",
        "-h",
        "-O",
        out_mol,
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0 or not os.path.exists(out_mol):
        raise RuntimeError(f"Open Babel 生成失败: {entry.name}\n{proc.stderr}")


def have_rdkit() -> bool:
    try:
        import rdkit  # type: ignore
        return True
    except Exception:
        return False


def gen3d_with_rdkit(entry: SmilesEntry, out_mol: str) -> None:
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.MolFromSmiles(entry.smiles)
    if mol is None:
        raise ValueError(f"无法解析 SMILES: {entry.smiles}")
    mol = Chem.AddHs(mol)
    # ETKDG + UFF 优化
    params = AllChem.ETKDGv3()
    params.randomSeed = 0xC0FFEE
    if AllChem.EmbedMolecule(mol, params) != 0:
        raise RuntimeError(f"嵌入三维结构失败: {entry.name}")
    AllChem.UFFOptimizeMolecule(mol, maxIters=200)

    # 写 V2000 mol
    mb = Chem.MolToMolBlock(mol)
    with open(out_mol, "w", encoding="utf-8") as f:
        f.write(mb)
    if not os.path.exists(out_mol) or os.path.getsize(out_mol) == 0:
        raise RuntimeError(f"写入 mol 失败: {out_mol}")


# ----------------------------- GJF 生成 -----------------------------

def read_atoms_from_mol(mol_path: str) -> List[Tuple[str, float, float, float]]:
    with open(mol_path, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    if len(lines) < 5:
        raise ValueError(f"mol 文件格式错误: {mol_path}")
    try:
        n_atoms = int(lines[3].split()[0])
    except Exception as e:
        raise ValueError(f"无法读取原子数: {mol_path}") from e
    atoms: List[Tuple[str, float, float, float]] = []
    for i in range(4, 4 + n_atoms):
        parts = lines[i].split()
        x, y, z = float(parts[0]), float(parts[1]), float(parts[2])
        sym = parts[3]
        atoms.append((sym, x, y, z))
    return atoms


def write_opt_gjf(
    basename: str,
    atoms: List[Tuple[str, float, float, float]],
    nprocs: int,
    mem: str,
    method: str,
    basis: str,
    charge: int,
    spin: int,
) -> str:
    gjf = f"{basename}_opt.gjf"
    chk = f"{basename}_opt.chk"
    with open(gjf, "w", encoding="utf-8") as f:
        f.write(f"%nproc={nprocs}\n")
        f.write(f"%mem={mem}\n")
        f.write(f"%chk={chk}\n")
        f.write(f"#p {method}/{basis} opt freq\n\n")
        f.write(f"Geometry Optimization of {basename}\n\n")
        f.write(f"{charge} {spin}\n")
        for sym, x, y, z in atoms:
            f.write(f"{sym:2s}  {x:12.6f}  {y:12.6f}  {z:12.6f}\n")
        f.write("\n")
    return gjf


def write_sp_gjf(
    basename: str,
    nprocs: int,
    mem: str,
    method: str,
    basis: str,
    charge: int,
    spin: int,
) -> str:
    opt_chk = f"{basename}_opt.chk"
    sp_chk = f"{basename}_sp.chk"
    gjf = f"{basename}_sp.gjf"
    with open(gjf, "w", encoding="utf-8") as f:
        f.write(f"%nproc={nprocs}\n")
        f.write(f"%mem={mem}\n")
        f.write(f"%oldchk={opt_chk}\n")
        f.write(f"%chk={sp_chk}\n")
        f.write(f"#p {method}/{basis} geom=check guess=read\n\n")
        f.write(f"Single Point Energy of {basename}\n\n")
        f.write(f"{charge} {spin}\n\n")
    return gjf


# ----------------------------- 主流程 -----------------------------

def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="SMILES ZIP 批量生成 Gaussian 输入")
    p.add_argument("zip", help="包含 SMILES 的 zip 压缩包")
    p.add_argument("--driver", choices=["obabel", "rdkit"], default="obabel",
                   help="3D 结构生成后端")
    p.add_argument("--nprocs", type=int, default=64)
    p.add_argument("--mem", default="20GB")
    p.add_argument("--opt-method", default="B3LYP")
    p.add_argument("--opt-basis", default="6-31G*")
    p.add_argument("--sp-method", default="B3LYP")
    p.add_argument("--sp-basis", default="6-311++G(2d,2p)")
    p.add_argument("--charge", type=int, default=0)
    p.add_argument("--spin", type=int, default=1)
    p.add_argument("--outdir", default="gjf_out", help="输出目录")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    zip_path = args.zip
    if not os.path.exists(zip_path):
        print(f"[ERR] 压缩文件不存在: {zip_path}", file=sys.stderr)
        return 2

    print("==========================================")
    print("  SMILES → GJF 批处理")
    print("==========================================")
    print(f"压缩包: {zip_path}")
    print(f"后端: {args.driver}")
    print(f"输出目录: {args.outdir}")
    print(f"优化: {args.opt_method}/{args.opt_basis}")
    print(f"单点: {args.sp_method}/{args.sp_basis}")
    print(f"资源: nproc={args.nprocs}, mem={args.mem}")
    print("------------------------------------------")

    # 收集 SMILES
    entries = collect_smiles_from_zip(zip_path)
    if not entries:
        print("[ERR] 未在压缩包中找到任何 .smi/.txt/.csv 的 SMILES 记录", file=sys.stderr)
        return 3
    print(f"发现分子数: {len(entries)}")

    # 准备输出目录
    os.makedirs(args.outdir, exist_ok=True)

    # 选择后端
    use_obabel = args.driver == "obabel"
    if use_obabel and not have_obabel():
        print("[ERR] 未发现 obabel 可执行程序，请安装 Open Babel 或改用 --driver rdkit", file=sys.stderr)
        return 4
    if not use_obabel and not have_rdkit():
        print("[ERR] 未检测到 RDKit，请安装 RDKit 或改用 --driver obabel", file=sys.stderr)
        return 5

    ok = 0
    fail = 0
    for i, entry in enumerate(entries, 1):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", entry.name).strip("._") or f"mol_{i}"
        base = os.path.join(args.outdir, safe_name)
        mol_path = f"{base}.mol"
        try:
            if use_obabel:
                gen3d_with_obabel(entry, mol_path)
            else:
                gen3d_with_rdkit(entry, mol_path)

            atoms = read_atoms_from_mol(mol_path)
            write_opt_gjf(
                basename=base,
                atoms=atoms,
                nprocs=args.nprocs,
                mem=args.mem,
                method=args.opt_method,
                basis=args.opt_basis,
                charge=entry.charge if entry.charge is not None else args.charge,
                spin=entry.spin if entry.spin is not None else args.spin,
            )
            write_sp_gjf(
                basename=base,
                nprocs=args.nprocs,
                mem=args.mem,
                method=args.sp_method,
                basis=args.sp_basis,
                charge=entry.charge if entry.charge is not None else args.charge,
                spin=entry.spin if entry.spin is not None else args.spin,
            )
            ok += 1
            print(f"[OK] {safe_name}")
        except Exception as e:
            fail += 1
            print(f"[FAIL] {safe_name}: {e}", file=sys.stderr)

    print("------------------------------------------")
    print(f"完成: 成功 {ok}, 失败 {fail}")
    print(f"GJF 输出目录: {args.outdir}")
    print("下一步: 使用 g16 运行 *_opt.gjf，完成后再运行 *_sp.gjf")
    return 0 if ok > 0 and fail == 0 else (0 if ok > 0 else 6)


if __name__ == "__main__":
    raise SystemExit(main())

