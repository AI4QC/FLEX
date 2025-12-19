import json
import pandas as pd
import pubchempy as pcp
import requests  # 新增：用于调用 OPSIN 和 CIR API，丰富PubChem查询
from rdkit import Chem
from rdkit import RDLogger
from rdkit.Chem import rdMolDescriptors 
from rdkit.Chem.SaltRemover import SaltRemover
from tqdm import tqdm
import os
import time

# 静音 RDKit 报错
RDLogger.DisableLog('rdApp.*') 

class ElectrolyteCleaner:
    def __init__(self):
        self.remover = SaltRemover()
        self.name_cache = {}
        # 请求头，防止被 API 屏蔽
        self.headers = {'User-Agent': 'Mozilla/5.0 (Scientific Research Data Cleaning)'}
        
    def _clean_text_name(self, name):
        """简单的名称预处理，修正 LLM 的常见 Typos"""
        n = name.strip()
        # 修正常见的氟拼写错误
        n = n.replace("flouro", "fluoro").replace("Flouro", "Fluoro")
        return n

    def query_opsin(self, name):
        """使用 OPSIN API 解析 IUPAC 名称 (非常适合磷酸酯类)"""
        try:
            url = f"https://opsin.ch.cam.ac.uk/opsin/{name}.json"
            response = requests.get(url, headers=self.headers, timeout=5)
            if response.status_code == 200:
                data = response.json()
                return data.get("smiles")
        except:
            pass
        return None

    def query_cir(self, name):
        """使用 NCI/CADD Resolver (Cactus)"""
        try:
            # 必须对特殊字符进行 URL 编码，这里简单处理
            url = f"https://cactus.nci.nih.gov/chemical/structure/{name}/smiles"
            response = requests.get(url, headers=self.headers, timeout=5)
            if response.status_code == 200:
                return response.text.strip()
        except:
            pass
        return None

    def query_pubchem(self, name):
        """原有的 PubChem 查询"""
        try:
            compounds = pcp.get_compounds(name, 'name')
            if compounds:
                return compounds[0].smiles
        except:
            pass
        return None

    def resolve_name_to_smiles(self, raw_name):
        clean_name = self._clean_text_name(raw_name)
        if not clean_name: return None, "Empty Name"
        
        # 0. 查缓存
        if clean_name in self.name_cache:
            return self.name_cache[clean_name], "Cache"

        # --- 多源级联查询 ---
        
        # 1. OPSIN (最快且最准确用于 IUPAC)
        smiles = self.query_opsin(clean_name)
        if smiles:
            self.name_cache[clean_name] = smiles
            return smiles, "OPSIN"
            
        # 2. PubChem (最全的数据库)
        smiles = self.query_pubchem(clean_name)
        if smiles:
            self.name_cache[clean_name] = smiles
            return smiles, "PubChem"

        # 3. CIR (补充来源)
        smiles = self.query_cir(clean_name)
        if smiles:
            self.name_cache[clean_name] = smiles
            return smiles, "CIR_NCI"
        
        # 4. 如果都失败
        self.name_cache[clean_name] = None
        return None, "Lookup Failed"

    def standardize_molecule(self, smiles, name):
        mol = None
        source = "LLM_Raw"
        lookup_source = None
        
        # A. 优先尝试多源名字解析
        resolved_smiles, method = self.resolve_name_to_smiles(name)
        if resolved_smiles:
            try:
                mol = Chem.MolFromSmiles(resolved_smiles)
                source = method # 记录是由 OPSIN 还是 PubChem 找到的
            except:
                pass
        
        # B. 如果名字全军覆没，回退到原始 SMILES
        if mol is None and smiles:
            try:
                mol = Chem.MolFromSmiles(smiles)
                source = "LLM_Raw"
            except:
                pass

        if mol is None:
            return None, None, None, "Invalid Structure"

        # C. 去盐和标准化
        try:
            stripped_mol = self.remover.StripMol(mol)
            frags = Chem.GetMolFrags(stripped_mol, asMols=True)
            if len(frags) > 1:
                mol = max(frags, default=mol, key=lambda m: m.GetNumAtoms())
            else:
                mol = stripped_mol
                
            canonical_smiles = Chem.MolToSmiles(mol, isomericSmiles=True, canonical=True)
            return mol, canonical_smiles, source, None
        except:
            return None, None, None, "Normalization Failed"

    def is_target_molecule(self, mol):
        if mol is None: return False, "Null"
        try:
            atoms = [atom.GetSymbol() for atom in mol.GetAtoms()]
            if 'F' not in atoms: return False, "No Fluorine"
            metals = {'Li', 'Na', 'K', 'Mg', 'Ca', 'Al', 'Zn', 'Cu', 'Fe', 'Ni', 'Co', 'Mn'}
            if set(atoms).intersection(metals): return False, "Has Metal"
            if 'C' not in atoms: return False, "No Carbon"
            # 补充：磷酸酯通常含 P，这里不做强制要求，但可以作为 sanity check
        except:
            return False, "Check Error"
        return True, "Valid"

def process_files(file_list, jsonl_out, csv_out, failed_file):
    processor = ElectrolyteCleaner()
    unique_molecules = {}
    failed_records = [] 
    raw_data = []
    
    print("正在读取文件...")
    for f_path in file_list:
        if os.path.exists(f_path):
            with open(f_path, 'r', encoding='utf-8') as f:
                for line in f:
                    try: raw_data.append(json.loads(line))
                    except: continue
    
    print(f"共 {len(raw_data)} 条记录，启用 [OPSIN + PubChem + CIR] 联合验证...")
    
    for entry in tqdm(raw_data):
        full_name = entry.get('molecule_name_full', '')
        raw_smiles = entry.get('smiles')
        
        if not full_name or len(full_name) > 200: continue

        mol, can_smiles, source, error = processor.standardize_molecule(raw_smiles, full_name)
        
        if mol is None:
            failed_records.append({"name": full_name, "raw_smiles": raw_smiles, "reason": error})
            continue
        
        is_target, reject_reason = processor.is_target_molecule(mol)
        if is_target:
            if can_smiles not in unique_molecules:
                unique_molecules[can_smiles] = {
                    "molecule_name": full_name,
                    "smiles": can_smiles,
                    "formula": rdMolDescriptors.CalcMolFormula(mol),
                    "source_method": source,
                    "papers": set(), "roles": set()
                }
            unique_molecules[can_smiles]['papers'].add(entry.get('paper_doi'))
            unique_molecules[can_smiles]['roles'].add(entry.get('role'))
        else:
            failed_records.append({
                "name": full_name, "raw_smiles": raw_smiles, 
                "standardized": can_smiles, "reason": reject_reason
            })

    # --- 导出阶段 ---
    output_data = []
    for smiles, data in unique_molecules.items():
        output_data.append({
            "molecule_name": data["molecule_name"],
            "smiles": smiles,
            "formula": data["formula"],
            "doi_count": len(data["papers"]),
            "dois": list(data["papers"]),  # 转为列表以便 JSON 序列化
            "roles": list(data["roles"]),
            "verified_by": data["source_method"]
        })
    
    # 1. 显式保存 CSV
    print(f"正在保存 CSV 至: {csv_out}")
    df = pd.DataFrame(output_data)
    # 将列表列转换为字符串，防止 Excel 显示格式问题
    df['dois'] = df['dois'].apply(lambda x: '; '.join(x))
    df['roles'] = df['roles'].apply(lambda x: '; '.join(x))
    df.to_csv(csv_out, index=False, encoding='utf-8-sig') # utf-8-sig 防止 Excel 打开中文乱码

    # 2. 显式保存 JSONL
    print(f"正在保存 JSONL 至: {jsonl_out}")
    with open(jsonl_out, 'w', encoding='utf-8') as f:
        for item in output_data: 
            f.write(json.dumps(item) + '\n')

    # 3. 保存失败日志
    if failed_records:
        pd.DataFrame(failed_records).to_csv(failed_file, index=False, encoding='utf-8-sig')
        print(f"已生成失败日志: {failed_file}")

    print(f"处理完成！最终提取有效分子: {len(unique_molecules)} 个")

# --- 最终配置区域 ---
input_files = [
    'literature_testset_molecules_full_V1.jsonl', 
    'literature_testset_molecules_full_V2.jsonl'
]

# 在这里明确定义你的输出文件名
output_jsonl = 'fluorinated_electrolytes_final.jsonl'
output_csv   = 'fluorinated_electrolytes_final_with_stats.csv'  # <--- 明确的 CSV 输出
failed_log   = 'failed_molecules_log.csv'

if __name__ == "__main__":
    process_files(input_files, output_jsonl, output_csv, failed_log)