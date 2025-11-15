from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from pathlib import Path
from typing import List, Dict

from rdkit import Chem

try:
    from .provider_ollama import OllamaClient, ensure_model  # type: ignore
except Exception:
    from provider_ollama import OllamaClient, ensure_model  # type: ignore


def read_abstract_snippets(path: Path, k: int = 20) -> List[str]:
    snippets: List[str] = []
    if not path.exists():
        return snippets
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except Exception:
                continue
            ab = obj.get("abstract") or ""
            title = (obj.get("title") or [""])
            if isinstance(title, list):
                title = title[0] if title else ""
            txt = (title or "") + "\n" + (ab or "")
            if any(kw in txt.lower() for kw in [
                "fluorinated", "carbonate", "ether", "sulfone", "nitrile", "sodium", "na+",
            ]):
                snippets.append(txt[:800])
            if len(snippets) >= k:
                break
    return snippets


def start_ollama_if_needed() -> None:
    try:
        import requests

        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=2)
        if r.status_code == 200:
            return
    except Exception:
        pass
    exe = Path("H:/Scoop/shims/ollama.exe")
    if not exe.exists():
        exe = Path("ollama")
    try:
        subprocess.Popen([str(exe), "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(3)
    except Exception:
        pass


def extract_json(text: str) -> List[Dict]:
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    m = re.search(r"```json\s*(\[.*?\])\s*```", text, flags=re.S)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass
    return []


def validate_items(items: List[Dict]) -> List[Dict]:
    out: List[Dict] = []
    seen = set()
    for it in items:
        smi = (it.get("smiles") or "").strip()
        mol = Chem.MolFromSmiles(smi)
        if not mol:
            continue
        # 分子量限制（<=400）与比值
        try:
            from rdkit.Chem import Descriptors

            mw = Descriptors.MolWt(mol)
        except Exception:
            mw = None
        if mw is not None and mw > 400.0:
            continue
        f_cnt = sum(1 for a in mol.GetAtoms() if a.GetSymbol() == "F")
        c_cnt = sum(1 for a in mol.GetAtoms() if a.GetSymbol() == "C")
        o_cnt = sum(1 for a in mol.GetAtoms() if a.GetSymbol() == "O")
        fc = round(f_cnt / c_cnt, 3) if c_cnt else None
        fo = round(f_cnt / o_cnt, 3) if o_cnt else None

        can = Chem.MolToSmiles(mol, canonical=True)
        if can in seen:
            continue
        seen.add(can)
        it = dict(it)
        it["smiles"] = can
        if mw is not None:
            it["mw"] = round(mw, 3)
        if fc is not None:
            it["fc_ratio"] = fc
        if fo is not None:
            it["fo_ratio"] = fo
        out.append(it)
    return out


def build_messages(snippets: List[str], n: int) -> List[Dict[str, str]]:
    sys = (
        "你是电解液化学家。以'含氟碳酸酯'和'含氟醚'为主进行候选分子生成；碳酸酯需区分'环状'与'链状'两个子类，可少量补充其它潜在电解液分子（腈、砜/磺酰胺等）。"
        "必须输出严格 JSON 数组，每项包含: name, family, subfamily, smiles, fluorine_pattern, rationale, source, fc_ratio, fo_ratio, mw。"
        "目标：研究不同氟化程度、F/C 比、F/O 比、氟化位点（相对羰基/醚氧的 α/β/γ）对粘度、LUMO、介电常数、ESP 等的影响。"
        "要求：尽量满足分子量 ≤ 400；优先生成合理的含氟碳酸酯（环状/链状）与含氟醚；禁止明显高风险基团（酸氯、过氧、叠氮等）。"
        "family 取值建议：fluorinated carbonate / fluorinated ether / sulfone / nitrile；subfamily 对碳酸酯写 cyclic 或 linear，其它可用 'na'。"
        "SMILES 必须为可被 RDKit 解析的中性闭合分子：不要包含原子级方括号如 [CH2]、[O-]、[Na+] 或占位符；不要输出片段或模板。"
        "如果不确定某些比值，可估计后给出大致范围；但必须提供可解析的 SMILES。"
    )
    ctx = "\n\n".join(snippets)
    usr = (
        f"基于下面文献摘要片段（已去噪，仅供参考）生成{n}个含氟候选分子。"
        f"总体偏好：低黏度、较高介电、在 Na 负极易形成稳定 SEI（更低 LUMO 倾向）。"
        f"只给严格 JSON 数组，不要自然语言解释。\n---\n{ctx}\n---\n"
    )
    return [{"role": "system", "content": sys}, {"role": "user", "content": usr}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:7b-instruct-q4_K_M")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--attempts", type=int, default=6)
    ap.add_argument("--threads", type=int, default=10, help="Ollama CPU 线程数 (num_thread)")
    ap.add_argument("--out", default="data/raw/candidates_llm.jsonl")
    args = ap.parse_args()

    start_ollama_if_needed()
    client = OllamaClient()
    if not client.is_alive():
        raise SystemExit("Ollama 服务未运行，请先启动 ollama serve")

    ensure_model(args.model)
    snippets = read_abstract_snippets(Path("data/raw/papers_crossref.jsonl"), k=30)
    msgs = build_messages(snippets, args.n)
    options = {"temperature": 0.35, "top_p": 0.9, "num_thread": int(args.threads)}
    items: List[Dict] = []
    for _ in range(args.attempts):
        text = client.chat(args.model, msgs, options=options, timeout_s=7200)
        batch = validate_items(extract_json(text))
        seen_smiles = {it["smiles"] for it in items}
        for it in batch:
            if it["smiles"] not in seen_smiles:
                items.append(it)
                seen_smiles.add(it["smiles"])
        if len(items) >= args.n:
            break
        msgs.append({
            "role": "user",
            "content": "上轮出现无法解析或分子量超限的 SMILES。请仅输出可被 RDKit 解析的中性闭合分子（不得含 [CH*]/[O-]/[Na+] 等括号原子），分子量≤400，补足到目标数量。仍只给严格 JSON。",
        })

    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    with outp.open("w", encoding="utf-8") as f:
        for it in items[: args.n]:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(f"generated {len(items[: args.n])} valid items -> {outp}")


if __name__ == "__main__":
    main()

