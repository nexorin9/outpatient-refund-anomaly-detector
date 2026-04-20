#!/usr/bin/env node

/**
 * TypeScript CLI for outpatient-refund-anomaly-detector
 * Entry point for the command-line interface
 */

import { Command } from 'commander';
import chalk from 'chalk';
import * as fs from 'fs';
import * as path from 'path';
import { DetectionResult, CLIOptions } from './types';
import { spawn } from 'child_process';
import {
  getHistorySummaries,
  getHistoryById,
  saveToHistory,
  saveToHistoryAsync,
  getHistorySummariesAsync,
  getHistoryByIdAsync,
  getHistoryCountAsync,
} from './history';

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
 * Type labels mapping
 */
const typeLabels: Record<string, string> = {
  equal_refund: '等额退费',
  high_freq_refund: '高频退费',
  refund_then_charge: '退费后立即再缴费',
  large_refund: '大额退费',
  abnormal_time: '异常时间模式',
};

/**
 * Pad string to specified length for table formatting
 */
function pad(str: string, len: number, align: 'left' | 'right' = 'left'): string {
  const s = String(str);
  if (s.length >= len) return s.substring(0, len);
  const padding = ' '.repeat(len - s.length);
  return align === 'right' ? padding + s : s + padding;
}

/**
 * Print a formatted table row
 */
function printTableRow(cols: string[], widths: number[], colors: chalk.Chalk[]): void {
  const row = cols.map((col, i) => pad(col, widths[i], i === 0 ? 'left' : 'right')).join(' │ ');
  console.log('│ ' + row + ' │');
}

/**
 * Print separator line for table
 */
function printTableSeparator(widths: number[]): void {
  const line = widths.map(w => '─'.repeat(w)).join('─┼─');
  console.log('├─' + line + '─┤');
}

/**
 * Print formatted statistics table
 */
function printStatsTable(result: DetectionResult): void {
  console.log(chalk.bold('\n┌──────────────────────────────────────────────┐'));
  console.log(chalk.bold('│         门诊退费异常检测统计报表            │'));
  console.log(chalk.bold('└──────────────────────────────────────────────┘\n'));

  // Summary row
  console.log(chalk.cyan('  总异常记录: ') + chalk.bold.red(result.stats.totalAnomalies.toString()));
  console.log(chalk.cyan('  检测时间:   ') + chalk.gray(result.processedAt));
  console.log();

  // Anomaly types table
  const typeWidths = [20, 10];
  console.log(chalk.bold.yellow('  ┌──────────────────────┬──────────┐'));
  console.log(chalk.bold.yellow('  │ 异常类型              │    数量  │'));
  console.log(chalk.bold.yellow('  ├──────────────────────┼──────────┤'));

  for (const [type, count] of Object.entries(result.stats.byType)) {
    const label = typeLabels[type] || type;
    const countStr = count.toString();
    const row = `  │ ${pad(label, 18)} │ ${pad(countStr, 8)} │`;
    console.log(count > 0 ? chalk.red(row) : chalk.green(row));
  }
  console.log(chalk.bold.yellow('  └──────────────────────┴──────────┘'));

  // Department distribution table
  const deptEntries = Object.entries(result.stats.byDepartment);
  if (deptEntries.length > 0) {
    console.log(chalk.bold('\n  科室分布:'));
    console.log(chalk.bold.yellow('  ┌──────────────────────┬──────────┐'));
    console.log(chalk.bold.yellow('  │ 科室                  │    数量  │'));
    console.log(chalk.bold.yellow('  ├──────────────────────┼──────────┤'));

    for (const [dept, count] of deptEntries) {
      const row = `  │ ${pad(dept, 18)} │ ${pad(count.toString(), 8)} │`;
      console.log(chalk.cyan(row));
    }
    console.log(chalk.bold.yellow('  └──────────────────────┴──────────┘'));
  }
}

/**
 * Print progress bar
 */
function printProgress(current: number, total: number, label: string = ''): void {
  const width = 30;
  const percent = total > 0 ? Math.min(100, Math.round((current / total) * 100)) : 0;
  const filled = Math.round((percent / 100) * width);
  const empty = width - filled;
  const bar = '█'.repeat(filled) + '░'.repeat(empty);
  const labelStr = label ? ` ${label}` : '';
  process.stdout.write(`\r  ${chalk.cyan('进度:')} [${chalk.green(bar)}] ${percent}%${labelStr} (${current}/${total})`);
  if (current >= total) {
    process.stdout.write('\n');
  }
}

/**
 * Format and print anomaly statistics (legacy)
 */
function printStats(result: DetectionResult): void {
  printStatsTable(result);
}

/**
 * Print colorful summary header
 */
function printHeader(title: string): void {
  const line = '═'.repeat(46);
  console.log(chalk.bold.cyan(`\n  ${line}`));
  console.log(chalk.bold.cyan(`  │ ${pad(title, 42)} │`));
  console.log(chalk.bold.cyan(`  ${line}\n`));
}

/**
 * Analyze command handler
 */
async function handleAnalyze(options: CLIOptions): Promise<void> {
  try {
    const inputFile = options.input || 'data/sample_refunds.json';
    const outputFormat = options.format || 'json';
    const saveResult = (options as any).save || false;

    printHeader('门诊退费异常检测');

    // Show progress simulation before calling Python
    console.log(chalk.cyan('  正在加载数据文件...'));
    let recordCount = 0;
    if (fs.existsSync(inputFile)) {
      const data = fs.readFileSync(inputFile, 'utf-8');
      try {
        const parsed = JSON.parse(data);
        recordCount = Array.isArray(parsed) ? parsed.length : (parsed.records?.length || 0);
      } catch {
        recordCount = 0;
      }
      printProgress(1, 4, '加载数据');
    }

    console.log(chalk.cyan('\n  正在调用 Python 检测引擎...'));
    printProgress(2, 4, 'OCR识别');

    const args: string[] = ['--input', inputFile];

    if (options.output) {
      args.push('--output', options.output);
    }

    args.push('--format', outputFormat);

    if (options.verbose) {
      args.push('--verbose');
    }

    // Use --quiet for JSON format to get clean JSON output without text stats
    if (outputFormat === 'json' && !options.verbose) {
      args.push('--quiet');
    }

    const output = await callPythonEngine(args);
    printProgress(3, 4, '规则检测');

    // Try to parse and display results
    try {
      // Handle mixed output (text + JSON) by extracting JSON portion
      let jsonStr = output.trim();
      const firstBrace = jsonStr.indexOf('{');
      const lastBrace = jsonStr.lastIndexOf('}');

      if (firstBrace !== -1 && lastBrace !== -1 && lastBrace > firstBrace) {
        jsonStr = jsonStr.substring(firstBrace, lastBrace + 1);
      }

      const rawResult = JSON.parse(jsonStr);

      // Normalize Python output format to DetectionResult
      const result: DetectionResult = {
        anomalies: rawResult.anomaly_details || rawResult.anomalies || [],
        stats: {
          totalAnomalies: rawResult.total_anomalies || rawResult.summary?.total || 0,
          byType: rawResult.summary || rawResult.stats?.byType || {},
          byDepartment: rawResult.by_department || rawResult.stats?.byDepartment || {},
        },
        processedAt: rawResult.generated_at || rawResult.processedAt || new Date().toISOString(),
      };

      recordCount = rawResult.total_records || recordCount;

      printProgress(4, 4, '生成报告');
      printStats(result);

      // Save to history if --save flag is set
      if (saveResult) {
        const historyId = await saveToHistoryAsync(
          inputFile,
          options.output || null,
          outputFormat,
          recordCount,
          result
        );
        console.log(chalk.green('\n  ✓ 结果已保存到历史记录 (ID: ') + chalk.bold.yellow(historyId.toString()) + chalk.green(')'));
        console.log(chalk.gray('    使用 history 命令查看所有记录，使用 recall ' + historyId + ' 查看详情'));
      }

      // Print format confirmation
      const formatColors: Record<string, chalk.Chalk> = {
        json: chalk.green,
        csv: chalk.yellow,
        html: chalk.blue,
        md: chalk.cyan,
        xlsx: chalk.magenta,
      };
      console.log(chalk.cyan('\n  输出格式: ') + (formatColors[outputFormat] || chalk.white)(outputFormat.toUpperCase()));

      if (options.output) {
        console.log(chalk.cyan('  输出路径: ') + chalk.white(options.output));
      }
    } catch (e) {
      // If not JSON, just print raw output
      console.log(output);
    }
  } catch (error) {
    console.error(chalk.red('  分析失败:'), error instanceof Error ? error.message : String(error));
    process.exit(1);
  }
}

/**
 * Report command handler
 */
async function handleReport(options: CLIOptions): Promise<void> {
  try {
    const inputFile = options.input || 'data/sample_refunds.json';
    const outputFile = options.output || 'reports/anomalies.html';

    printHeader('HTML 报告生成');

    // Ensure output directory exists
    const outputDir = path.dirname(outputFile);
    if (!fs.existsSync(outputDir)) {
      fs.mkdirSync(outputDir, { recursive: true });
    }

    console.log(chalk.cyan('  正在处理数据并生成报告...'));

    const args = [
      '--input', inputFile,
      '--output', outputFile,
      '--format', 'html',
    ];

    // Progress indicator for report generation
    printProgress(1, 3, '读取数据');
    await callPythonEngine(args);
    printProgress(2, 3, '分析异常');
    printProgress(3, 3, '生成HTML');

    console.log(chalk.green(`\n  ✓ 报告已生成: ${chalk.white(outputFile)}`));
    console.log(chalk.gray('  使用 CLI 命令 "analyze" 查看详细统计\n'));
  } catch (error) {
    console.error(chalk.red('  报告生成失败:'), error instanceof Error ? error.message : String(error));
    process.exit(1);
  }
}

/**
 * Serve command handler
 */
async function handleServe(port: number): Promise<void> {
  try {
    const { startServer } = await import('./api');
    console.log(chalk.blue(`启动 Web API 服务...`));
    await startServer(port);
  } catch (error) {
    console.error(chalk.red('服务启动失败:'), error instanceof Error ? error.message : String(error));
    process.exit(1);
  }
}

/**
 * Main CLI entry point
 */
function main(): void {
  const program = new Command();

  program
    .name('outpatient-refund-anomaly-detector')
    .description('门诊退费异常模式检测系统 CLI')
    .version('1.0.0');

  program
    .command('analyze')
    .description('运行异常检测分析')
    .option('-i, --input <path>', '输入数据文件路径', 'data/sample_refunds.json')
    .option('-o, --output <path>', '输出文件路径')
    .option('-f, --format <format>', '输出格式 (json/csv/html/md/xlsx)', 'json')
    .option('-r, --rules <rules>', '启用的规则 (逗号分隔)')
    .option('-c, --config <path>', '配置文件路径')
    .option('-v, --verbose', '显示详细输出')
    .option('-s, --save', '保存结果到历史记录')
    .action(handleAnalyze);

  program
    .command('report')
    .description('生成 HTML 可视化报告')
    .option('-i, --input <path>', '输入数据文件路径', 'data/sample_refunds.json')
    .option('-o, --output <path>', '输出报告路径', 'reports/anomalies.html')
    .action(handleReport);

  program
    .command('serve')
    .description('启动 Web API 服务')
    .option('-p, --port <port>', '服务端口', '3000')
    .action((options) => handleServe(parseInt(options.port, 10)));

  program
    .command('selfcheck')
    .description('系统自检')
    .action(async () => {
      printHeader('系统自检');

      console.log(chalk.green('  ✓ TypeScript CLI: 正常'));
      console.log(chalk.green('  ✓ Node.js 版本:'), chalk.white(process.version));
      console.log(chalk.green('  ✓ CLI 彩色输出: 已启用'));
      console.log(chalk.green('  ✓ 进度条显示: 已启用'));

      // Call Python self-check
      console.log(chalk.cyan('\n  正在检测 Python 环境...'));
      try {
        const output = await callPythonEngine(['--selfcheck']);
        try {
          const result = JSON.parse(output);
          console.log();

          // Python 状态
          if (result.modules?.python?.status === 'healthy') {
            const pyVersion = (result.modules.python.version || '').split(' ')[0];
            console.log(chalk.green('  ✓ Python 环境: 正常 ') + chalk.gray(`(${pyVersion})`));
          } else {
            console.log(chalk.red('  ✗ Python 环境: 异常'));
          }

          // 规则引擎状态
          if (result.modules?.rule_engine?.status === 'healthy') {
            console.log(chalk.green('  ✓ 规则引擎: 正常 '));
            const rules = result.modules.rule_engine.rules || [];
            console.log(chalk.gray('    规则数量: ') + chalk.white(rules.length.toString()));
          } else {
            console.log(chalk.red('  ✗ 规则引擎: 异常'));
          }

          // OCR 引擎状态
          const ocrStatus = result.modules?.ocr_engine;
          if (ocrStatus?.status === 'healthy') {
            console.log(chalk.green('  ✓ OCR 引擎: 正常'));
            const paddleStatus = ocrStatus.paddleocr || 'unknown';
            const tesseractStatus = ocrStatus.tesseract || 'unknown';
            const paddleDisplay = paddleStatus === 'available' ? chalk.green('可用') : chalk.gray('不可用');
            const tesseractDisplay = tesseractStatus === 'available' ? chalk.green('可用') : chalk.gray('不可用');
            console.log(chalk.gray('    PaddleOCR: ') + paddleDisplay);
            console.log(chalk.gray('    Tesseract: ') + tesseractDisplay);
          } else {
            console.log(chalk.red('  ✗ OCR 引擎: 异常'));
          }

          // 配置模块状态
          if (result.modules?.config?.status === 'healthy') {
            console.log(chalk.green('  ✓ 配置模块: 正常'));
          } else {
            console.log(chalk.red('  ✗ 配置模块: 异常'));
          }

          // 目录状态
          const dirStatus = result.modules?.directories;
          if (dirStatus?.status === 'healthy') {
            const dataOk = dirStatus.data_dir_exists ? chalk.green('✓') : chalk.red('✗');
            const outputOk = dirStatus.output_dir_exists ? chalk.green('✓') : chalk.red('✗');
            console.log(chalk.green('  ✓ 目录: 正常'));
            console.log(chalk.gray(`    data/: ${dataOk}  output/: ${outputOk}`));
          } else {
            console.log(chalk.red('  ✗ 目录: 异常'));
          }

          // 总体状态
          console.log();
          const overallStatus = result.status === 'healthy' ? chalk.green('正常') : chalk.yellow('降级运行');
          console.log(chalk.cyan('  系统状态: ') + overallStatus);
          console.log(chalk.gray('  版本: ') + chalk.white(result.version || '1.0.0'));
        } catch (e) {
          console.log(chalk.yellow('  ○ Python 自检输出解析失败'));
          console.log(chalk.gray('  原始输出: '), output.substring(0, 200));
        }
      } catch (error) {
        console.log(chalk.red('  ✗ Python 环境: 无法执行'));
        console.log(chalk.gray('    错误: '), error instanceof Error ? error.message : String(error));
      }

      console.log();
    });

  program
    .command('history')
    .description('查看历史分析记录')
    .option('-l, --limit <number>', '显示记录数量', '50')
    .action(async (options) => {
      printHeader('历史分析记录');
      const limit = parseInt(options.limit, 10) || 50;
      const entries = await getHistorySummariesAsync(limit);
      const totalCount = await getHistoryCountAsync();

      if (entries.length === 0) {
        console.log(chalk.yellow('  暂无历史记录'));
        console.log();
        return;
      }

      console.log(chalk.cyan(`  共 ${totalCount} 条记录，显示最近 ${entries.length} 条\n`));

      // Table header
      const widths = [6, 30, 12, 10, 10];
      console.log(chalk.bold.yellow('  ┌──────┬──────────────────────────────┬────────────┬────────────┬────────────┐'));
      console.log(chalk.bold.yellow('  │ ID   │ 输入文件                       │ 时间       │ 记录数     │ 异常数     │'));
      console.log(chalk.bold.yellow('  ├──────┼──────────────────────────────┼────────────┼────────────┼────────────┤'));

      for (const entry of entries) {
        const inputFile = entry.inputFile.length > 28 ? '...' + entry.inputFile.slice(-28) : entry.inputFile;
        const time = entry.createdAt.slice(0, 19).replace('T', ' ');
        const id = pad(entry.id.toString(), 4);
        const records = pad(entry.totalRecords.toString(), 8);
        const anomalies = pad(entry.totalAnomalies.toString(), 8);
        const row = `  │ ${chalk.white(id)} │ ${chalk.cyan(inputFile.padEnd(28))} │ ${chalk.gray(time)} │ ${chalk.white(records)} │ ${entry.totalAnomalies > 0 ? chalk.red(anomalies) : chalk.green(anomalies)} │`;
        console.log(row);
      }
      console.log(chalk.bold.yellow('  └──────┴──────────────────────────────┴────────────┴────────────┴────────────┘'));
      console.log(chalk.gray('\n  使用 recall <id> 查看详情\n'));
    });

  program
    .command('recall <id>')
    .description('查看指定历史记录的详情')
    .action(async (id) => {
      printHeader('历史记录详情');
      const recordId = parseInt(id, 10);

      if (isNaN(recordId)) {
        console.log(chalk.red('  无效的记录 ID'));
        process.exit(1);
      }

      const entry = await getHistoryByIdAsync(recordId);

      if (!entry) {
        console.log(chalk.yellow(`  未找到 ID 为 ${recordId} 的记录`));
        process.exit(1);
      }

      console.log(chalk.cyan('  ID:         ') + chalk.white(entry.id.toString()));
      console.log(chalk.cyan('  输入文件:   ') + chalk.white(entry.inputFile));
      console.log(chalk.cyan('  输出文件:   ') + chalk.white(entry.outputFile || '(无)'));
      console.log(chalk.cyan('  格式:       ') + chalk.white(entry.format));
      console.log(chalk.cyan('  记录数:     ') + chalk.white(entry.totalRecords.toString()));
      console.log(chalk.cyan('  异常数:     ') + (entry.totalAnomalies > 0 ? chalk.red(entry.totalAnomalies.toString()) : chalk.green('0')));
      console.log(chalk.cyan('  分析时间:   ') + chalk.gray(entry.createdAt.replace('T', ' ')));
      console.log();

      // Parse and display full result
      try {
        const result: DetectionResult = JSON.parse(entry.resultData);
        printStats(result);
      } catch {
        console.log(chalk.gray('  (无法解析完整结果数据)'));
      }
    });

  program.parse(process.argv);

  if (!process.argv.slice(2).length) {
    program.outputHelp();
  }
}

main();
