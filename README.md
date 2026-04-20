# 门诊退费异常模式检测系统

门诊退费异常模式检测系统 — 对门诊缴费退费票据扫描件做 OCR，检测等额退费/高频退费/退费后立即再缴费/大额退费等异常模式，输出可疑清单和 HTML 可视化报告，帮助医保办和安保处发现可疑退费行为。

## 核心功能

- **OCR 票据识别**：支持 PaddleOCR 和 Tesseract 两种引擎，自动识别门诊票据上的金额、时间、科室、票据号等信息
- **等额退费检测**：检测同一患者同一科室连续退费金额完全相同的异常模式
- **高频退费检测**：检测同一患者 7 天内退费次数超过阈值的异常记录
- **退费后立即再缴费检测**：检测退费后 5 分钟内同科室再次缴费的异常行为
- **大额退费检测**：检测单笔退费金额超过配置阈值的记录
- **HTML 可视化报告**：生成包含统计概览、异常分布图、可疑患者清单的交互式报告

## 技术架构

- **Python 数据适配层**：模拟票据生成器、OCR 引擎封装、规则引擎、异常检测主程序
- **TypeScript/Node.js CLI**：命令行工具，支持彩色输出、报告生成、本地服务预览
- **Express.js Web API**：提供 RESTful 接口，支持票据上传和结果查询

## 架构图

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          门诊退费异常检测系统架构                              │
└─────────────────────────────────────────────────────────────────────────────┘

  ┌──────────────┐      ┌────────────────┐      ┌──────────────────┐
  │   票据扫描件   │ ──→ │  OCR 引擎       │ ──→ │  结构化数据       │
  │  (PNG/JPEG/  │      │  PaddleOCR /    │      │  (金额/时间/      │
  │   PDF)       │      │  Tesseract      │      │   科室/票据号)    │
  └──────────────┘      └────────────────┘      └────────┬─────────┘
                                                          │
                                                          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           规则引擎（4 条检测规则）                             │
├─────────────────────────────────────────────────────────────────────────────┤
│  规则 1: 等额退费检测    │ 同一患者同一科室连续退费金额完全相同                 │
│  规则 2: 高频退费检测    │ 同一患者 7 天内退费次数超过阈值 (≥3)               │
│  规则 3: 退费后立即再缴费 │ 退费后 5 分钟内同科室再次缴费                      │
│  规则 4: 大额退费检测    │ 单笔退费金额超过阈值 (≥1000 元)                     │
└─────────────────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              输出层                                          │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │
│  │  JSON 报告  │  │  CSV 导出   │  │  HTML 报告  │  │ Markdown   │  │   Excel    │  │  Web API   │ │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘ │
│                                     │                                      │
│                                     ▼                                      │
│                          ┌─────────────────────┐                           │
│                          │  可疑患者清单         │                           │
│                          │  + 时间线视图        │                           │
│                          │  + 科室分布图        │                           │
│                          └─────────────────────┘                           │
└─────────────────────────────────────────────────────────────────────────────┘

数据流：
1. 票据扫描件 (PNG/JPEG/PDF) → OCR 引擎识别 → 结构化数据
2. 结构化数据 → 规则引擎 (4 条规则并行检测) → 异常记录
3. 异常记录 → 合并去重 → 输出报告 (JSON/CSV/HTML/Markdown/Excel/Web API)
```

## 目录结构

```
outpatient-refund-anomaly-detector/
├── data/                    # 数据目录（模拟票据数据、检测结果）
├── templates/               # HTML 报告模板
├── public/                  # Web UI 静态文件
├── src/                     # Python + TypeScript 源代码
│   ├── __init__.py
│   ├── config.py           # 配置参数
│   ├── data_simulator.py   # 模拟票据生成器
│   ├── ocr_engine.py       # OCR 引擎封装
│   ├── rule_engine.py      # 规则引擎
│   ├── anomaly_detector.py # 异常检测主程序
│   ├── cli.ts             # TypeScript CLI 主程序
│   ├── api.ts             # Express.js Web API
│   ├── anomalyVisualizer.ts # HTML 报告可视化
│   └── types.ts           # TypeScript 类型定义
├── dist/                    # TypeScript 编译输出
├── tests/                   # 测试文件
├── .env.example             # 环境变量示例
├── package.json             # Node.js 依赖
├── tsconfig.json            # TypeScript 配置
├── requirements.txt         # Python 依赖
└── README.md
```

## 安装

### Python 依赖

```bash
pip install -r requirements.txt
```

### Node.js 依赖

```bash
npm install
```

### Tesseract OCR（可选）

如使用 Tesseract 作为降级方案：

```bash
# Ubuntu
sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim

# macOS
brew install tesseract tesseract-lang

# Windows
# 从 https://github.com/UB-Mannheim/tesseract/wiki 下载安装
```

## 使用

### Python CLI

```bash
# 生成模拟数据
python -m src.data_simulator --output data/sample_refunds.json --normal 100 --anomaly 80

# 运行检测
python -m src.anomaly_detector --input data/sample_refunds.json --output data/anomalies.json

# 生成 HTML 报告
python -m src.anomaly_detector --input data/sample_refunds.json --output data/report.html --format html

# 生成 Markdown 报告
python -m src.anomaly_detector --input data/sample_refunds.json --output data/report.md --format md

# 生成 Excel 报告
python -m src.anomaly_detector --input data/sample_refunds.json --output data/report.xlsx --format xlsx
```

### TypeScript CLI

```bash
# 编译 TypeScript
npm run build

# 分析数据（默认 JSON 输出）
node dist/cli.js analyze --input data/sample_refunds.json

# 指定输出格式
node dist/cli.js analyze --input data/sample_refunds.json --format md --output report.md
node dist/cli.js analyze --input data/sample_refunds.json --format xlsx --output report.xlsx

# 生成 HTML 报告
node dist/cli.js report --input data/sample_refunds.json --output reports/test.html

# 启动本地服务预览报告
node dist/cli.js serve
```

### Web API

```bash
# 启动服务
node dist/api.js

# 上传数据并分析（需认证）
curl -X POST http://localhost:3000/api/analyze \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your_api_key_here" \
  -d @data/sample_refunds.json

# 查询统计（需认证）
curl http://localhost:3000/api/stats \
  -H "X-API-Key: your_api_key_here"

# 健康检查（无需认证）
curl http://localhost:3000/api/health
```

#### API 认证

Web API 采用 API Key 认证机制。所有受保护端点（`/api/analyze`、`/api/stats`、`/api/results/:patientId`、`/api/upload-image`、`/api/config`）需要在请求头中携带 `X-API-Key`。

配置方式：
1. 复制 `.env.example` 为 `.env`
2. 在 `.env` 中设置 `API_KEY=your_secure_api_key_here`
3. 重启 API 服务

**注意**：`/api/health` 端点无需认证，用于健康检查。

## 配置

规则阈值可在 `config.yaml` 中修改：

```yaml
rules:
  equal_refund:
    min_count: 2  # 连续等额退费次数
  high_freq_refund:
    days: 7
    min_count: 3  # 7天内退费次数
  refund_then_charge:
    minutes: 5    # 时间间隔（分钟）
  large_refund:
    amount: 1000  # 大额退费阈值（元）
```

## 输出示例

```
=== 门诊退费异常检测报告 ===

共检测 180 条退费记录

【等额退费】发现 15 条可疑记录
【高频退费】发现 8 条可疑记录
【退费后立即再缴费】发现 5 条可疑记录
【大额退费】发现 12 条可疑记录

总计发现 40 条异常记录，涉及 28 名患者
```

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
