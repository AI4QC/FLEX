# MicuAPI Cost Estimate For Full-DFT Multi-Model Screen

Date: 2026-06-15

## Scope

Estimate the first-pass full-DFT v006 screen across five MicuAPI models:

- `claude-opus-4-8`
- `qwen3.7-max`
- `gpt-5.5`
- `gemini-3.1-pro-preview`
- `MiniMax-M3`

No API call was made for this estimate.

## Sources And Pricing Formula

Sources checked:

- Pricing page/API: `https://www.micuapi.ai/pricing` and `https://www.micuapi.ai/api/pricing`
- Status/API route metadata: `https://www.micuapi.ai/api/status`
- Docs link exposed by status: `https://docs.micuapi.ai/new/`

For standard token-billed rows, MicuAPI's current frontend formula is:

```text
input_price_per_1m = model_ratio * 2 * group_ratio
output_price_per_1m = input_price_per_1m * completion_ratio
```

This estimate uses `group_ratio=1`, no cache discount, and the public display
price units exposed by the site on 2026-06-15. The public status currently
reports CNY display settings with `usd_exchange_rate=1`, so the numeric values
below should be treated as MicuAPI page-display amounts rather than audited
bank-statement currency. Account-specific groups can change the final price.

MiniMax M3 uses dynamic pricing:

```text
len <= 512000: input 2.1 / 1M, output 8.4 / 1M, cache-read 0.42 / 1M
len > 512000:  input 4.2 / 1M, output 16.8 / 1M, cache-read 0.84 / 1M
```

The planned fixed 100-card batches are far below 512k input tokens per request,
so the base tier is expected.

## Token Assumptions

Local dry-run payloads:

- base payloads: 212
- total message characters: 22,917,505
- estimated input tokens per model:
  - 5.73M at 4 chars/token
  - 6.55M at 3.5 chars/token
- assumed output tokens per model:
  - 0.742M at 3,500 output tokens per batch
  - 1.06M at 5,000 output tokens per batch

## Estimate

| Model | Input / 1M | Output / 1M | Estimated run cost, page-display amount |
|---|---:|---:|---:|
| `claude-opus-4-8` | 5.00 | 25.00 | 47.20-59.24 |
| `qwen3.7-max` | 12.00 | 36.00 | 95.46-116.73 |
| `gpt-5.5` | 5.00 | 30.00 | 50.91-64.54 |
| `gemini-3.1-pro-preview` | 2.00 | 12.00 | 20.36-25.82 |
| `MiniMax-M3` | 2.10 | 8.40 | 18.26-22.65 |
| **Total** |  |  | **232.20-288.98** |

Practical budgeting note: reserve a separate approval ceiling above this range
for canary tests, retries, failed JSON outputs, and any account-specific group
multiplier. Do not launch the full run without explicit user approval.
