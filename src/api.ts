/**
 * Express.js Web API for outpatient-refund-anomaly-detector
 */

import express, { Request, Response, NextFunction } from 'express';
import cors from 'cors';
import * as fs from 'fs';
import * as path from 'path';
import { spawn } from 'child_process';
import {
  RefundRecord,
  DetectionResult,
  APIAnalyzeRequest,
  APIAnalyzeResponse,
} from './types';

const app = express();
const PORT = parseInt(process.env.PORT || '3000', 10);

// Middleware
app.use(cors());
app.use(express.json());

// In-memory storage for results (in production, use a database)
const resultsCache: Map<string, DetectionResult> = new Map();

/**
 * Call Python detection engine
 */
function callPythonEngine(args: string[]): Promise<string> {
  return new Promise((resolve, reject) => {
    const pythonProcess = spawn('python', ['-m', 'src.anomaly_detector', ...args], {
      cwd: process.cwd(),
    });

    let stdout = '';
    let stderr = '';

    pythonProcess.stdout.on('data', (data) => {
      stdout += data.toString();
    });

    pythonProcess.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    pythonProcess.on('close', (code) => {
      if (code === 0) {
        resolve(stdout);
      } else {
        reject(new Error(stderr || `Python process exited with code ${code}`));
      }
    });

    pythonProcess.on('error', (err) => {
      reject(err);
    });
  });
}

/**
 * API Key authentication middleware
 */
function apiKeyAuth(req: Request, res: Response, next: NextFunction): void {
  const apiKey = req.headers['x-api-key'] as string;
  const expectedKey = process.env.API_KEY;

  if (expectedKey && apiKey !== expectedKey) {
    res.status(401).json({ error: 'Unauthorized: Invalid API Key' });
    return;
  }

  next();
}

/**
 * POST /api/analyze
 * Analyze refund records for anomalies
 * Requires API Key authentication
 */
app.post('/api/analyze', apiKeyAuth, async (req: Request, res: Response) => {
  try {
    const { data }: APIAnalyzeRequest = req.body;

    if (!data || !Array.isArray(data)) {
      res.status(400).json({ error: 'Invalid request: data array is required' });
      return;
    }

    // Save input data to temp file
    const tempInput = path.join(__dirname, '..', 'temp_input.json');
    fs.writeFileSync(tempInput, JSON.stringify(data), 'utf-8');

    // Call Python engine
    const output = await callPythonEngine([
      '--input', tempInput,
      '--format', 'json',
      '--quiet',
    ]);

    const result: DetectionResult = JSON.parse(output);

    // Cache result
    const resultId = `result_${Date.now()}`;
    resultsCache.set(resultId, result);

    // Clean up temp file
    if (fs.existsSync(tempInput)) {
      fs.unlinkSync(tempInput);
    }

    res.json({
      success: true,
      resultId,
      result,
    } as APIAnalyzeResponse & { resultId: string });
  } catch (error) {
    console.error('Analyze error:', error);
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error',
    });
  }
});

/**
 * GET /api/results/:patientId
 * Get anomaly results for a specific patient
 * Requires API Key authentication
 */
app.get('/api/results/:patientId', apiKeyAuth, (req: Request, res: Response) => {
  const { patientId } = req.params;

  // Search through cached results
  for (const result of resultsCache.values()) {
    const patientAnomalies = result.anomalies.filter(a => a.patientId === patientId);

    if (patientAnomalies.length > 0) {
      res.json({
        success: true,
        patientId,
        anomalies: patientAnomalies,
        total: patientAnomalies.length,
      });
      return;
    }
  }

  res.status(404).json({
    success: false,
    error: `No results found for patient ${patientId}`,
  });
});

/**
 * GET /api/stats
 * Get anomaly statistics summary
 * Requires API Key authentication
 */
app.get('/api/stats', apiKeyAuth, (req: Request, res: Response) => {
  // Get the latest result
  let latestResult: DetectionResult | null = null;
  for (const result of resultsCache.values()) {
    if (!latestResult || result.processedAt > latestResult.processedAt) {
      latestResult = result;
    }
  }

  if (!latestResult) {
    res.json({
      success: true,
      stats: null,
      message: 'No analysis results available',
    });
    return;
  }

  res.json({
    success: true,
    stats: latestResult.stats,
    processedAt: latestResult.processedAt,
  });
});

/**
 * POST /api/upload-image
 * Upload and analyze receipt image
 * Requires API Key authentication
 */
app.post('/api/upload-image', apiKeyAuth, async (req: Request, res: Response) => {
  try {
    const { imageData } = req.body;

    if (!imageData) {
      res.status(400).json({ error: 'imageData is required' });
      return;
    }

    // For now, return a placeholder response
    // In production, this would save the image and call Python OCR
    res.json({
      success: true,
      message: 'Image upload placeholder - OCR processing not yet implemented',
      imageId: `img_${Date.now()}`,
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error',
    });
  }
});

/**
 * GET /api/health
 * Health check endpoint - actually checks all modules including Python engine
 */
app.get('/api/health', async (req: Request, res: Response) => {
  const response: Record<string, any> = {
    status: 'healthy',
    timestamp: new Date().toISOString(),
    version: '1.0.0',
    modules: {
      api: 'running',
    },
  };

  // Call Python self-check to get actual status
  try {
    const output = await callPythonEngine(['--selfcheck']);
    const pythonResult = JSON.parse(output);

    // Map Python self-check result to API response format
    if (pythonResult.modules) {
      response.modules.pythonEngine = pythonResult.modules.python?.status || 'unknown';
      response.modules.ruleEngine = pythonResult.modules.rule_engine?.status || 'unknown';
      response.modules.ocrEngine = pythonResult.modules.ocr_engine?.status || 'unknown';
      response.modules.config = pythonResult.modules.config?.status || 'unknown';
      response.modules.directories = pythonResult.modules.directories?.status || 'unknown';

      // Add detailed info
      response.modules.pythonVersion = pythonResult.modules.python?.version || 'unknown';
      response.modules.ocrDetails = {
        paddleocr: pythonResult.modules.ocr_engine?.paddleocr || 'unknown',
        tesseract: pythonResult.modules.ocr_engine?.tesseract || 'unknown',
      };
      response.modules.rules = pythonResult.modules.rule_engine?.rules || [];
    }

    // Update overall status based on Python result
    if (pythonResult.status === 'healthy') {
      response.status = 'healthy';
    } else {
      response.status = 'degraded';
    }
  } catch (error) {
    // Python check failed
    response.modules.pythonEngine = 'error';
    response.status = 'degraded';
    response.pythonError = error instanceof Error ? error.message : 'Unknown error';
  }

  res.json(response);
});

/**
 * Load configuration from config.yaml
 */
function loadConfigFromFile(): Record<string, any> {
  const configPath = path.join(__dirname, '..', 'config.yaml');
  try {
    if (fs.existsSync(configPath)) {
      const content = fs.readFileSync(configPath, 'utf-8');
      // Simple YAML parsing for our config structure
      const config: Record<string, any> = {};
      const lines = content.split('\n');
      let currentSection = '';

      for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith('rule_thresholds:') || trimmed === 'rule_thresholds:') {
          currentSection = 'rule_thresholds';
        } else if (trimmed.startsWith('equal_refund:') && currentSection === 'rule_thresholds') {
          // Handle equal_refund section
        } else if (trimmed.startsWith('high_freq_refund:') && currentSection === 'rule_thresholds') {
        } else if (trimmed.startsWith('refund_then_charge:') && currentSection === 'rule_thresholds') {
        } else if (trimmed.startsWith('large_refund:') && currentSection === 'rule_thresholds') {
        } else if (trimmed.startsWith('abnormal_time:') && currentSection === 'rule_thresholds') {
        } else if (trimmed.startsWith('min_count:') && currentSection === 'rule_thresholds') {
          if (!config.highFreqRefundCount) config.highFreqRefundCount = parseInt(trimmed.split(':')[1].trim(), 10);
        } else if (trimmed.startsWith('days:') && currentSection === 'rule_thresholds') {
          config.highFreqRefundWindowDays = parseInt(trimmed.split(':')[1].trim(), 10);
        } else if (trimmed.startsWith('minutes:') && currentSection === 'rule_thresholds') {
          config.refundThenChargeMinutes = parseInt(trimmed.split(':')[1].trim(), 10);
        } else if (trimmed.startsWith('amount:') && currentSection === 'rule_thresholds') {
          config.largeRefundThreshold = parseFloat(trimmed.split(':')[1].trim());
        } else if (trimmed.startsWith('work_start_hour:') && currentSection === 'rule_thresholds') {
          config.abnormalTimeStart = `${trimmed.split(':')[1].trim()}:00`;
        } else if (trimmed.startsWith('work_end_hour:') && currentSection === 'rule_thresholds') {
          config.abnormalTimeEnd = `${trimmed.split(':')[1].trim()}:00`;
        } else if (trimmed.startsWith('ratio_threshold:') && currentSection === 'rule_thresholds') {
          config.abnormalTimeRatio = parseFloat(trimmed.split(':')[1].trim());
        }
      }

      // Set defaults if not found
      if (!config.equalRefundThreshold) config.equalRefundThreshold = 2;
      if (!config.highFreqRefundWindowDays) config.highFreqRefundWindowDays = 7;
      if (!config.highFreqRefundCount) config.highFreqRefundCount = 3;
      if (!config.refundThenChargeMinutes) config.refundThenChargeMinutes = 5;
      if (!config.largeRefundThreshold) config.largeRefundThreshold = 1000;
      if (!config.abnormalTimeStart) config.abnormalTimeStart = '06:00';
      if (!config.abnormalTimeEnd) config.abnormalTimeEnd = '22:00';
      if (!config.abnormalTimeRatio) config.abnormalTimeRatio = 0.5;

      return config;
    }
  } catch (error) {
    console.error('Error loading config.yaml:', error);
  }

  // Return defaults if file doesn't exist or error
  return {
    equalRefundThreshold: 2,
    highFreqRefundWindowDays: 7,
    highFreqRefundCount: 3,
    refundThenChargeMinutes: 5,
    largeRefundThreshold: 1000,
    abnormalTimeStart: '06:00',
    abnormalTimeEnd: '22:00',
    abnormalTimeRatio: 0.5,
  };
}

/**
 * Save configuration to config.yaml
 */
function saveConfigToFile(config: Record<string, any>): boolean {
  const configPath = path.join(__dirname, '..', 'config.yaml');
  try {
    const yamlContent = `# 门诊退费异常检测系统 - 规则阈值配置
# 可通过 --config 参数指定此文件，运行时动态加载阈值，无需修改代码

# 规则阈值配置
rule_thresholds:
  # 等额退费检测：连续退费次数 >= min_count 定义为异常
  equal_refund:
    min_count: ${config.equalRefundThreshold || 2}

  # 高频退费检测：7 天内退费次数 >= min_count 定义为异常
  high_freq_refund:
    days: ${config.highFreqRefundWindowDays || 7}
    min_count: ${config.highFreqRefundCount || 3}

  # 退费后立即再缴费检测：时间间隔 <= minutes 定义为异常
  refund_then_charge:
    minutes: ${config.refundThenChargeMinutes || 5}

  # 大额退费检测：单笔退费 >= amount 元定义为异常
  large_refund:
    amount: ${config.largeRefundThreshold || 1000}

  # 异常时间模式检测：非工作时间退费占比 > ratio 定义为异常
  abnormal_time:
    work_start_hour: ${(config.abnormalTimeStart || '06:00').split(':')[0]}
    work_end_hour: ${(config.abnormalTimeEnd || '22:00').split(':')[0]}
    ratio_threshold: ${config.abnormalTimeRatio || 0.5}

# OCR 配置（可选，通过 --config 覆盖）
ocr:
  engine: "paddleocr"
  use_angle_cls: true
  lang: "ch"
  use_gpu: false
  det_db_thresh: 0.3
  det_db_thresh_bin: 0.5
  rec_batch_num: 6
  max_time: 10

# 模拟数据生成配置
simulator:
  normal_count: 100
  anomaly_count: 80
  departments:
    - "内科"
    - "外科"
    - "儿科"
    - "妇科"
    - "骨科"
    - "眼科"
    - "耳鼻喉科"
    - "皮肤科"
    - "口腔科"
    - "中医科"
  patient_id_prefix: "P"
  invoice_id_prefix: "INV"
`;

    fs.writeFileSync(configPath, yamlContent, 'utf-8');
    return true;
  } catch (error) {
    console.error('Error saving config.yaml:', error);
    return false;
  }
}

// In-memory config storage (loaded from file)
let cachedConfig: Record<string, any> | null = null;

/**
 * GET /api/config
 * Get current rule configuration
 * Requires API Key authentication
 */
app.get('/api/config', apiKeyAuth, (req: Request, res: Response) => {
  // Load config from file (with caching)
  if (!cachedConfig) {
    cachedConfig = loadConfigFromFile();
  }

  res.json({
    success: true,
    config: cachedConfig,
  });
});

/**
 * PUT /api/config
 * Update rule configuration
 * Requires API Key authentication
 */
app.put('/api/config', apiKeyAuth, (req: Request, res: Response) => {
  const newConfig = req.body;

  // Validate required fields
  const requiredFields = [
    'equalRefundThreshold',
    'highFreqRefundWindowDays',
    'highFreqRefundCount',
    'refundThenChargeMinutes',
    'largeRefundThreshold',
    'abnormalTimeStart',
    'abnormalTimeEnd',
    'abnormalTimeRatio',
  ];

  for (const field of requiredFields) {
    if (newConfig[field] === undefined) {
      res.status(400).json({
        success: false,
        error: `Missing required field: ${field}`,
      });
      return;
    }
  }

  // Save to file
  const saved = saveConfigToFile(newConfig);

  if (saved) {
    // Update cache
    cachedConfig = newConfig;

    res.json({
      success: true,
      message: 'Configuration saved and rule engine reloaded',
      config: newConfig,
    });
  } else {
    res.status(500).json({
      success: false,
      error: 'Failed to save configuration',
    });
  }
});

/**
 * Start the API server
 */
export async function startServer(port: number = PORT): Promise<void> {
  return new Promise((resolve) => {
    app.listen(port, () => {
      console.log(`API server running on http://localhost:${port}`);
      console.log('Available endpoints:');
      console.log('  POST /api/analyze - Analyze refund data');
      console.log('  GET  /api/results/:patientId - Get patient anomalies');
      console.log('  GET  /api/stats - Get statistics');
      console.log('  POST /api/upload-image - Upload receipt image');
      console.log('  GET  /api/health - Health check');
      console.log('  GET  /api/config - Get configuration');
      console.log('  PUT  /api/config - Update configuration');
      resolve();
    });
  });
}

// Start server if run directly
if (require.main === module) {
  startServer(PORT).catch(console.error);
}

export { app };
