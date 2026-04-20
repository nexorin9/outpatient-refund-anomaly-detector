# Outpatient Refund Anomaly Detection System

A system that performs OCR on outpatient payment refund receipt scans, detecting patterns such as equal-amount refunds, high-frequency refunds, immediate recharging after refund, and large-amount refunds, outputting a suspicious list and HTML visualization report to help the medical insurance office and security department identify suspicious refund behaviors.

## Core Features

- **OCR Receipt Recognition**: Supports PaddleOCR and Tesseract engines, automatically identifying amounts, timestamps, departments, receipt numbers, and other information from outpatient receipts
- **Equal-Amount Refund Detection**: Detects abnormal patterns where consecutive refund amounts to the same department for the same patient are identical
- **High-Frequency Refund Detection**: Detects abnormal records where a patient has more than the threshold number of refunds within 7 days
- **Immediate Recharging After Refund Detection**: Detects abnormal behavior where the same department charges again within 5 minutes after a refund
- **Large-Amount Refund Detection**: Detects records where a single refund amount exceeds the configured threshold
- **HTML Visualization Report**: Generates interactive reports containing statistical overview, anomaly distribution charts, and suspicious patient lists

## Technical Architecture

- **Python Data Adapter Layer**: Simulated receipt generator, OCR engine wrapper, rule engine, anomaly detection main program
- **TypeScript/Node.js CLI**: Command-line tool with color output, report generation, and local server preview
- **Express.js Web API**: Provides RESTful interfaces for receipt upload and result queries

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          Outpatient Refund Anomaly Detection System          │
└─────────────────────────────────────────────────────────────────────────────┘

  ┌──────────────┐      ┌────────────────┐      ┌──────────────────┐
  │  Receipt     │ ──→ │  OCR Engine     │ ──→ │  Structured      │
  │  Scan (PNG/  │      │  PaddleOCR /   │      │  Data (Amount/   │
  │  JPEG/PDF)   │      │  Tesseract      │      │  Time/Dept/No.)  │
  └──────────────┘      └────────────────┘      └────────┬─────────┘
                                                          │
                                                          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Rule Engine (4 Detection Rules)                    │
├─────────────────────────────────────────────────────────────────────────────┤
│  Rule 1: Equal-Amount Refund   │ Same patient, same dept, identical amounts │
│  Rule 2: High-Frequency Refund │ >3 refunds within 7 days for same patient │
│  Rule 3: Immediate Recharge     │ Same dept recharged within 5 min of refund│
│  Rule 4: Large-Amount Refund    │ Single refund >1000 yuan threshold         │
└─────────────────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              Output Layer                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │
│  │  JSON Report│  │  CSV Export │  │  HTML Report│  │ Markdown   │  │   Excel    │  │  Web API   │ │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘ │
│                                     │                                      │
│                                     ▼                                      │
│                          ┌─────────────────────┐                           │
│                          │  Suspicious Patient │                           │
│                          │  List + Timeline    │                           │
│                          │  View + Dept        │                           │
│                          │  Distribution Map   │                           │
│                          └─────────────────────┘                           │
└─────────────────────────────────────────────────────────────────────────────┘

Data Flow:
1. Receipt scan (PNG/JPEG/PDF) → OCR engine recognition → Structured data
2. Structured data → Rule engine (4 rules in parallel) → Anomaly records
3. Anomaly records → Merge & deduplicate → Output reports (JSON/CSV/HTML/Markdown/Excel/Web API)
```

## Directory Structure

```
outpatient-refund-anomaly-detector/
├── data/                    # Data directory (simulated receipt data, detection results)
├── templates/               # HTML report templates
├── public/                  # Web UI static files
├── src/                     # Python + TypeScript source code
│   ├── __init__.py
│   ├── config.py           # Configuration parameters
│   ├── data_simulator.py   # Simulated receipt generator
│   ├── ocr_engine.py       # OCR engine wrapper
│   ├── rule_engine.py      # Rule engine
│   ├── anomaly_detector.py # Anomaly detection main program
│   ├── cli.ts             # TypeScript CLI main program
│   ├── api.ts             # Express.js Web API
│   ├── anomalyVisualizer.ts # HTML report visualization
│   └── types.ts           # TypeScript type definitions
├── dist/                    # TypeScript compilation output
├── tests/                   # Test files
├── .env.example             # Environment variable example
├── package.json             # Node.js dependencies
├── tsconfig.json            # TypeScript configuration
├── requirements.txt         # Python dependencies
└── README.md
```

## Installation

### Python Dependencies

```bash
pip install -r requirements.txt
```

### Node.js Dependencies

```bash
npm install
```

### Tesseract OCR (Optional)

For using Tesseract as a fallback:

```bash
# Ubuntu
sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim

# macOS
brew install tesseract tesseract-lang

# Windows
# Download and install from https://github.com/UB-Mannheim/tesseract/wiki
```

## Usage

### Python CLI

```bash
# Generate simulated data
python -m src.data_simulator --output data/sample_refunds.json --normal 100 --anomaly 80

# Run detection
python -m src.anomaly_detector --input data/sample_refunds.json --output data/anomalies.json

# Generate HTML report
python -m src.anomaly_detector --input data/sample_refunds.json --output data/report.html --format html

# Generate Markdown report
python -m src.anomaly_detector --input data/sample_refunds.json --output data/report.md --format md

# Generate Excel report
python -m src.anomaly_detector --input data/sample_refunds.json --output data/report.xlsx --format xlsx
```

### TypeScript CLI

```bash
# Compile TypeScript
npm run build

# Analyze data (default JSON output)
node dist/cli.js analyze --input data/sample_refunds.json

# Specify output format
node dist/cli.js analyze --input data/sample_refunds.json --format md --output report.md
node dist/cli.js analyze --input data/sample_refunds.json --format xlsx --output report.xlsx

# Generate HTML report
node dist/cli.js report --input data/sample_refunds.json --output reports/test.html

# Start local server to preview report
node dist/cli.js serve
```

### Web API

```bash
# Start service
node dist/api.js

# Upload data and analyze (auth required)
curl -X POST http://localhost:3000/api/analyze \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your_api_key_here" \
  -d @data/sample_refunds.json

# Query statistics (auth required)
curl http://localhost:3000/api/stats \
  -H "X-API-Key: your_api_key_here"

# Health check (no auth required)
curl http://localhost:3000/api/health
```

#### API Authentication

The Web API uses API Key authentication. All protected endpoints (`/api/analyze`, `/api/stats`, `/api/results/:patientId`, `/api/upload-image`, `/api/config`) require the `X-API-Key` header in requests.

Configuration:
1. Copy `.env.example` to `.env`
2. Set `API_KEY=your_secure_api_key_here` in `.env`
3. Restart the API service

**Note**: The `/api/health` endpoint does not require authentication and is used for health checks.

## Configuration

Rule thresholds can be modified in `config.yaml`:

```yaml
rules:
  equal_refund:
    min_count: 2  # Consecutive equal-amount refund count
  high_freq_refund:
    days: 7
    min_count: 3  # Refund count within 7 days
  refund_then_charge:
    minutes: 5    # Time interval in minutes
  large_refund:
    amount: 1000  # Large-amount refund threshold in yuan
```

## Output Example

```
=== Outpatient Refund Anomaly Detection Report ===

Total: 180 refund records detected

[Equal-Amount Refund] 15 suspicious records found
[High-Frequency Refund] 8 suspicious records found
[Immediate Recharge After Refund] 5 suspicious records found
[Large-Amount Refund] 12 suspicious records found

Total: 40 anomaly records involving 28 patients
```

---

## Support the Author

If you find this project helpful, you're welcome to support the author!
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Currency | Address |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAcqvbWW92zabJdCmN3CSwpsVM6sd` |
