# Expert Review Results

Five experts evaluated 75 first-round and 74 second-round molecules. The
result tables contain one aggregate record per molecule, with all six criteria
reported as reviewer means.

Mean overall priority increased from 2.98 in Round 1 to 3.12 in Round 2
(`delta = +0.13`, 95% bootstrap CI `-0.04 to +0.31`, two-sided permutation
`P = 0.14`). This is evidence of an upward trend in testing priority rather
than a conclusive population-level difference.

![Overall-priority comparison](figures/score_comparison.png)

## Second-round Top 20

Candidates are ordered by the established practical score:

```text
0.05 x structure + 0.20 x additive + 0.20 x interface
+ 0.20 x purchase/synthesis + 0.10 x safety + 0.25 x overall priority
```

The Top 20 have a mean overall priority of 3.76, and 16 received an `accept`
decision from at least three experts. They include nine nitriles, seven esters,
and one carbonate, ether, sulfone, and other structure.

![Second-round Top 20](figures/top20.png)

## Chemical space

The reviewed molecules are shown in the same 24,327-molecule reference space.
Density contours describe the reference space; open markers show the remaining
reviewed pool and filled markers show each round's Top 20. Numbered Round 2
markers correspond to the representative structures below the maps.

![Cross-round chemical space](figures/chemical_space.png)

## Files

```text
expert_review/
|-- README.md
|-- data/
|   |-- scores.csv       # 149 molecule-level aggregate records
|   |-- top20.csv        # ranked second-round Top 20
|   |-- space.csv        # reference-space coordinates
|   `-- summary.json     # principal counts and statistics
`-- figures/
    |-- score_comparison.png
    |-- chemical_space.png
    `-- top20.png
```

Expert scores and DFT descriptors are prioritization evidence, not direct
electrochemical performance measurements.
