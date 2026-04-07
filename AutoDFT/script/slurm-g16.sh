#!/bin/bash
#SBATCH -J autodft_g16
#SBATCH -p q_ysuan
#SBATCH -N 1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=32G
#SBATCH -o logs/%x_%j.out
#SBATCH -e logs/%x_%j.err

set -euo pipefail

INPUT_GJF="${1:-}"
if [ -z "$INPUT_GJF" ]; then
    echo "Usage: sbatch slurm-g16.sh input.gjf"
    exit 1
fi

if [ ! -f "$INPUT_GJF" ]; then
    echo "Input file not found: $INPUT_GJF"
    exit 1
fi

source ~/yeesuan/software/g16/g16.sh

WORK_DIR="$(pwd)"
FILE_NAME="$(basename "$INPUT_GJF")"
BASE_NAME="${FILE_NAME%.gjf}"

mkdir -p logs

echo "Working directory: $WORK_DIR"
echo "Input file: $FILE_NAME"
echo "Start time: $(date)"

g16 < "$FILE_NAME" > "logs/${BASE_NAME}.log"

echo "End time: $(date)"
