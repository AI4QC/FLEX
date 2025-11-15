# run_surge.py (优化版)
import subprocess
import os
import time
import gzip

# 配置参数
SURGE_PATH = r"H:\VS_code\ML_Study\packages\surge-windows-v1.0\surge-windows-v1.0.exe"
FORMULA_FILE = "formulas_2.txt"
OUTPUT_FILE = "CHOF_structures_2.smi.gz"  # 改为gzip压缩格式
LOG_FILE = "surge_generation_2.log"

def run_surge():
    # 读取分子式
    with open(FORMULA_FILE, "r") as f:
        formulas = [line.strip() for line in f.readlines() if line.strip()]
    
    total_formulas = len(formulas)
    processed = 0
    
    # 创建日志文件
    with open(LOG_FILE, "w") as log:
        log.write(f"Starting Surge generation at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        log.write(f"Total formulas to process: {total_formulas}\n\n")
    
    # 创建压缩输出文件
    with gzip.open(OUTPUT_FILE, "wt") as out:
        out.write("SMILES\tFormula\n")
    
    # 处理每个分子式
    for formula in formulas:
        processed += 1
        progress = f"[{processed}/{total_formulas}] Processing {formula}"
        print(progress)
        
        # 记录到日志
        with open(LOG_FILE, "a") as log:
            log.write(progress + "\n")
        
        try:
            # 构建Surge命令
            command = [SURGE_PATH, "-S", "-d4", "-c4", "-B1,2,5,6","-T", "-P", formula]
            
            # 执行命令
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=True,
                timeout=120  # 最长120秒超时
            )
            
            # 处理输出并实时写入压缩文件
            if result.stdout:
                with gzip.open(OUTPUT_FILE, "at") as out:  # 追加模式
                    for smiles in result.stdout.strip().split('\n'):
                        if smiles:
                            out.write(f"{smiles}\t{formula}\n")
                
                # 记录成功
                with open(LOG_FILE, "a") as log:
                    log.write(f"  Generated {len(result.stdout.strip().split('\n'))} structures\n")
            else:
                with open(LOG_FILE, "a") as log:
                    log.write("  No structures generated\n")
        
        except subprocess.CalledProcessError as e:
            error_msg = f"  Error: {e.stderr.strip() if e.stderr else 'Unknown error'}"
            print(error_msg)
            with open(LOG_FILE, "a") as log:
                log.write(error_msg + "\n")
        
        except subprocess.TimeoutExpired:
            error_msg = "  Timeout after 30 seconds, skipping"
            print(error_msg)
            with open(LOG_FILE, "a") as log:
                log.write(error_msg + "\n")
    
    # 完成日志
    with open(LOG_FILE, "a") as log:
        log.write(f"\nCompleted at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        log.write(f"Processed {processed}/{total_formulas} formulas\n")
    
    print(f"\nGeneration complete. Compressed results saved to {OUTPUT_FILE}")
    print(f"Log saved to {LOG_FILE}")

if __name__ == "__main__":
    run_surge()
