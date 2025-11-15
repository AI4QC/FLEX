#!/usr/bin/env bash
# SMILES(压缩包) → GJF → Gaussian 批处理（RDKit 版，Linux）
# 需求：
#   - 可用的 Python 环境并安装 RDKit
#   - 已配置 Gaussian，可使用 g16（或设置 G16 为绝对路径）
#   - 可选：formchk 用于生成 .fchk

set -euo pipefail

# --------------------------- 配置（可用环境变量覆盖） ---------------------------
MODE=${MODE:-run}                 # generate: 只生成GJF；run: 生成后顺序运行g16
PYTHON=${PYTHON:-python}          # Python 可执行
G16=${G16:-g16}                   # Gaussian 命令（如 /opt/gaussian/g16/g16）
FORMCHK=${FORMCHK:-formchk}       # formchk 命令

NPROCS=${NPROCS:-64}
MEM=${MEM:-20GB}

OPT_METHOD=${OPT_METHOD:-B3LYP}
OPT_BASIS=${OPT_BASIS:-6-31G*}
SP_METHOD=${SP_METHOD:-B3LYP}
SP_BASIS=${SP_BASIS:-6-311++G(2d,2p)}

CHARGE=${CHARGE:-0}
SPIN=${SPIN:-1}

OUTDIR=${OUTDIR:-gjf_out}

# --------------------------- 颜色输出 ---------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# --------------------------- 帮助信息 ---------------------------
usage() {
  cat <<EOF
用法: $(basename "$0") <SMILES_ZIP>

环境变量/参数（可覆盖默认值）:
  MODE=run|generate     只生成或生成后运行 (默认: run)
  PYTHON=python         Python 解释器 (默认: python)
  G16=g16               Gaussian 命令 (默认: g16)
  FORMCHK=formchk       formchk 命令 (可选)
  OUTDIR=gjf_out        输出目录

  NPROCS=64             %nproc
  MEM=20GB              %mem

  OPT_METHOD=B3LYP      优化方法
  OPT_BASIS=6-31G*      优化基组
  SP_METHOD=B3LYP       单点方法
  SP_BASIS=6-311++G(2d,2p) 单点基组

  CHARGE=0              电荷
  SPIN=1                自旋多重度

示例:
  MODE=generate NPROCS=32 MEM=16GB \\
  $(basename "$0") molecules.zip

  $(basename "$0") molecules.zip
EOF
}

# --------------------------- 检查参数 ---------------------------
if [[ ${1:-} == "-h" || ${1:-} == "--help" || ${#@} -lt 1 ]]; then
  usage
  exit 1
fi

ZIP="$1"
if [[ ! -f "$ZIP" ]]; then
  echo -e "${RED}[错误] 压缩文件不存在: $ZIP${NC}"
  exit 2
fi

# --------------------------- 检查依赖 ---------------------------
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo -e "${RED}[错误] 未找到 Python：$PYTHON${NC}"
  exit 3
fi

# RDKit 检查
if ! "$PYTHON" - <<'PY' >/dev/null 2>&1; then
import sys
try:
    import rdkit  # noqa: F401
except Exception as e:
    sys.exit(1)
sys.exit(0)
PY
then
  echo -e "${RED}[错误] 未检测到 RDKit。请在当前 Python 环境中安装 RDKit。${NC}"
  echo "  参考：conda install -c rdkit rdkit"
  exit 4
fi

# 生成脚本存在性检查
if [[ ! -f "smiles_zip_to_gjf.py" ]]; then
  echo -e "${RED}[错误] 缺少 smiles_zip_to_gjf.py，请将脚本置于同一目录。${NC}"
  exit 5
fi

echo "=========================================="
echo "  SMILES → GJF → Gaussian 批处理 (RDKit)"
echo "=========================================="
echo "Zip: $ZIP"
echo "输出目录: $OUTDIR"
echo "模式: $MODE"
echo "优化: ${OPT_METHOD}/${OPT_BASIS}"
echo "单点: ${SP_METHOD}/${SP_BASIS}"
echo "资源: nproc=${NPROCS}, mem=${MEM}"
echo "------------------------------------------"

# --------------------------- 生成 GJF ---------------------------
echo -e "${YELLOW}[生成] RDKit 生成 *.mol 并写出 *_opt.gjf / *_sp.gjf${NC}"
"$PYTHON" smiles_zip_to_gjf.py "$ZIP" \
  --driver rdkit \
  --outdir "$OUTDIR" \
  --nprocs "$NPROCS" --mem "$MEM" \
  --opt-method "$OPT_METHOD" --opt-basis "$OPT_BASIS" \
  --sp-method  "$SP_METHOD"  --sp-basis  "$SP_BASIS" \
  --charge "$CHARGE" --spin "$SPIN"

if [[ "$MODE" == "generate" ]]; then
  echo -e "${GREEN}[完成] 已生成 GJF，模式为 generate，未运行 Gaussian。${NC}"
  exit 0
fi

# --------------------------- 检查 Gaussian ---------------------------
if ! command -v "$G16" >/dev/null 2>&1; then
  echo -e "${RED}[错误] 未找到 Gaussian 命令：$G16${NC}"
  echo "  请确认 Gaussian 已安装且环境变量已配置。"
  exit 6
fi

if compgen -G "$OUTDIR/*_opt.gjf" > /dev/null; then
  :
else
  echo -e "${RED}[错误] 输出目录中未发现 *_opt.gjf：$OUTDIR${NC}"
  exit 7
fi

# --------------------------- 工具函数 ---------------------------
extract_energy() {
  local log_file="$1"
  local out_file="${log_file%.log}_energy.txt"
  {
    echo "==================== 能量信息 ====================="
    echo "文件: $log_file"
    echo "生成: $(date '+%Y-%m-%d %H:%M:%S')"
    echo
    echo "SCF能量:"
    grep "SCF Done" "$log_file" | tail -1 || true
    echo
    echo "零点能校正:"
    grep "Zero-point correction" "$log_file" || true
    echo
    echo "热校正与自由能:"
    grep "thermal Enthalpies" "$log_file" || true
    grep "thermal Free Energies" "$log_file" || true
    echo "==================================================="
  } >"$out_file"
}

gen_fchk() {
  local chk="$1"
  local fchk="${chk%.chk}.fchk"
  if command -v "$FORMCHK" >/dev/null 2>&1 && [[ -f "$chk" ]]; then
    echo "生成 fchk: $fchk"
    "$FORMCHK" "$chk" "$fchk" || true
  fi
}

# --------------------------- 运行 Gaussian ---------------------------
total=0; ok=0; fail=0
shopt -s nullglob
for opt_gjf in "$OUTDIR"/*_opt.gjf; do
  (( total++ ))
  base="${opt_gjf%_opt.gjf}"
  opt_log="${base}_opt.log"
  sp_gjf="${base}_sp.gjf"
  sp_log="${base}_sp.log"

  echo -e "${YELLOW}==> 优化: $(basename "$opt_gjf")${NC}"
  "$G16" "$opt_gjf"
  sleep 2
  if [[ -f "$opt_log" ]] && grep -q "Normal termination" "$opt_log"; then
    echo -e "${GREEN}[成功] 优化完成${NC}"
    extract_energy "$opt_log"
    gen_fchk "${base}_opt.chk"
  else
    echo -e "${RED}[失败] 优化未正常结束：$opt_log${NC}"
    tail -n 20 "$opt_log" || true
    (( fail++ ))
    echo
    continue
  fi

  if [[ ! -f "$sp_gjf" ]]; then
    echo -e "${RED}[失败] 未找到单点输入：$sp_gjf${NC}"
    (( fail++ ))
    echo
    continue
  fi

  echo -e "${YELLOW}==> 单点: $(basename "$sp_gjf")${NC}"
  "$G16" "$sp_gjf"
  sleep 2
  if [[ -f "$sp_log" ]] && grep -q "Normal termination" "$sp_log"; then
    echo -e "${GREEN}[成功] 单点计算完成${NC}"
    extract_energy "$sp_log"
    gen_fchk "${base}_sp.chk"
    (( ok++ ))
  else
    echo -e "${RED}[失败] 单点计算未正常结束：$sp_log${NC}"
    tail -n 20 "$sp_log" || true
    (( fail++ ))
  fi

  echo
done
shopt -u nullglob

echo
echo "=========================================="
echo "  统计: 总数 $total, 成功 $ok, 失败 $fail"
echo "  输出目录: $OUTDIR"
echo "=========================================="

exit 0

