def generate_formulas(output_file="formulas_2.txt"):
    formulas = []
    
    # 枚举所有可能的组合（确保四种元素都存在）
    for a in range(1, 11):          # 碳原子数 1-10
        for c in range(1, 11 - a):   # 氧原子数 1-(10-a)
            for d in range(1, 5):    # 氟原子数 1-4
                # 计算H原子数的范围
                # 总价键数必须为偶数：4a + 2c + d + b ≡ 0 (mod 2)
                base_valency = 4*a + 2*c + d
                parity = base_valency % 2  # 决定b的奇偶性
                
                # H原子数的上下界
                b_min = 1  # 至少1个H原子
                b_max = 2*a + d + 2
                
                # 生成可能的b值（满足价键规则）
                b_values = [b for b in range(b_min, b_max + 1) if b % 2 == parity]
                
                for b in b_values:
                    # 构建分子式字符串（按C、H、O、F顺序）
                    formula = f"C{a}H{b}O{c}F{d}"
                    formulas.append(formula)
    
    # 写入文件
    with open(output_file, "w") as f:
        for formula in formulas:
            f.write(formula + "\n")
    
    print(f"Generated {len(formulas)} valid formulas in {output_file}")
    print(f"符合条件：所有分子都包含C、H、O、F四种元素")
    print(f"碳氧原子总数≤10 ({a}+{c}≤10)，氟原子≤4 ({d}≤4)")

if __name__ == "__main__":

    generate_formulas()
