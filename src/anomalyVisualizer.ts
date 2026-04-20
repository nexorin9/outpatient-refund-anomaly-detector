/**
 * Anomaly Visualizer - HTML Report Generation
 * Uses templates/report.html as the base template
 */

import * as fs from 'fs';
import * as path from 'path';
import { DetectionResult, AnomalyResult, AnomalyType } from './types';

/**
 * Type labels in Chinese
 */
const TYPE_LABELS: Record<AnomalyType, string> = {
  equal_refund: '等额退费',
  high_freq_refund: '高频退费',
  refund_then_charge: '退费后立即再缴费',
  large_refund: '大额退费',
  abnormal_time: '异常时间模式',
};

/**
 * Path to the HTML template file
 */
const TEMPLATE_PATH = path.join(__dirname, '..', 'templates', 'report.html');

/**
 * Generate HTML report from detection results using template
 */
export function generateHTMLReport(result: DetectionResult, outputPath: string): void {
  const html = buildHTMLFromTemplate(result);

  const outputDir = path.dirname(outputPath);
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  fs.writeFileSync(outputPath, html, 'utf-8');
}

/**
 * Build HTML content from template
 */
function buildHTMLFromTemplate(result: DetectionResult): string {
  // Read template file
  let template: string;
  try {
    template = fs.readFileSync(TEMPLATE_PATH, 'utf-8');
  } catch (err) {
    // Fallback to inline HTML if template not found
    console.warn('Template file not found, using inline HTML generation');
    return buildHTMLInline(result);
  }

  // Prepare report data for injection
  const reportData = {
    processedAt: result.processedAt || new Date().toISOString(),
    stats: result.stats,
    anomalies: result.anomalies
  };

  // Replace placeholder with JSON data
  const html = template.replace(
    '{{REPORT_DATA_PLACEHOLDER}}',
    JSON.stringify(reportData)
  );

  return html;
}

/**
 * Fallback: Build HTML inline (original implementation)
 */
function buildHTMLInline(result: DetectionResult): string {
  const { stats, anomalies, processedAt } = result;

  const statsCards = buildStatsCards(stats);
  const typeChartData = buildTypeChartData(stats.byType);
  const deptChartData = buildDeptChartData(stats.byDepartment);
  const anomaliesTable = buildAnomaliesTable(anomalies);
  const timeline = buildTimeline(anomalies);

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>门诊退费异常检测报告</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }
    .stat-card { border-left: 4px solid #0d6efd; }
    .stat-card.danger { border-left-color: #dc3545; }
    .table-danger { background-color: #fff5f5; }
    .timeline { border-left: 2px solid #dee2e6; padding-left: 20px; }
    .timeline-item { position: relative; padding-bottom: 20px; }
    .timeline-item::before {
      content: '';
      position: absolute;
      left: -26px;
      top: 0;
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: #0d6efd;
    }
    @media print {
      .no-print { display: none !important; }
      body { font-size: 12px; }
    }
  </style>
</head>
<body class="bg-light">
  <div class="container-fluid py-4">
    <!-- Header -->
    <div class="row mb-4">
      <div class="col-12">
        <div class="card">
          <div class="card-body">
            <h2 class="card-title">门诊退费异常模式检测报告</h2>
            <p class="text-muted mb-0">检测时间: ${processedAt}</p>
          </div>
        </div>
      </div>
    </div>

    <!-- Stats Cards -->
    <div class="row mb-4">
      ${statsCards}
    </div>

    <!-- Charts -->
    <div class="row mb-4">
      <div class="col-md-6">
        <div class="card">
          <div class="card-header">异常类型分布</div>
          <div class="card-body">
            <canvas id="typeChart"></canvas>
          </div>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card">
          <div class="card-header">科室分布</div>
          <div class="card-body">
            <canvas id="deptChart"></canvas>
          </div>
        </div>
      </div>
    </div>

    <!-- Anomalies Table -->
    <div class="row mb-4">
      <div class="col-12">
        <div class="card">
          <div class="card-header">可疑患者清单</div>
          <div class="card-body table-responsive">
            ${anomaliesTable}
          </div>
        </div>
      </div>
    </div>

    <!-- Timeline -->
    <div class="row">
      <div class="col-12">
        <div class="card">
          <div class="card-header">异常事件时间线</div>
          <div class="card-body">
            <div class="timeline">
              ${timeline}
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    // Type distribution chart
    new Chart(document.getElementById('typeChart'), {
      type: 'bar',
      data: ${typeChartData},
      options: {
        responsive: true,
        plugins: { legend: { display: false } }
      }
    });

    // Department distribution chart
    new Chart(document.getElementById('deptChart'), {
      type: 'pie',
      data: ${deptChartData},
      options: { responsive: true }
    });
  </script>
</body>
</html>`;
}

/**
 * Build stat cards HTML
 */
function buildStatsCards(stats: DetectionResult['stats']): string {
  return `
    <div class="col-md-3">
      <div class="card stat-card mb-3">
        <div class="card-body">
          <h5 class="card-title">总异常数</h5>
          <h2 class="text-danger">${stats.totalAnomalies}</h2>
        </div>
      </div>
    </div>
    <div class="col-md-3">
      <div class="card stat-card mb-3">
        <div class="card-body">
          <h5 class="card-title">等额退费</h5>
          <h2 class="${stats.byType.equal_refund > 0 ? 'text-danger' : 'text-success'}">${stats.byType.equal_refund}</h2>
        </div>
      </div>
    </div>
    <div class="col-md-3">
      <div class="card stat-card mb-3">
        <div class="card-body">
          <h5 class="card-title">高频退费</h5>
          <h2 class="${stats.byType.high_freq_refund > 0 ? 'text-danger' : 'text-success'}">${stats.byType.high_freq_refund}</h2>
        </div>
      </div>
    </div>
    <div class="col-md-3">
      <div class="card stat-card mb-3">
        <div class="card-body">
          <h5 class="card-title">大额退费</h5>
          <h2 class="${stats.byType.large_refund > 0 ? 'text-danger' : 'text-success'}">${stats.byType.large_refund}</h2>
        </div>
      </div>
    </div>
  `;
}

/**
 * Build type chart data for Chart.js
 */
function buildTypeChartData(byType: Record<string, number>): string {
  const labels = Object.keys(byType).map(k => TYPE_LABELS[k as AnomalyType] || k);
  const data = Object.values(byType);
  const colors = data.map((v, i) => v > 0 ? `hsl(${(i * 60) % 360}, 70%, 50%)` : 'rgba(200,200,200,0.5)');

  return JSON.stringify({
    labels,
    datasets: [{
      label: '异常数量',
      data,
      backgroundColor: colors,
    }]
  });
}

/**
 * Build department chart data for Chart.js
 */
function buildDeptChartData(byDepartment: Record<string, number>): string {
  const labels = Object.keys(byDepartment);
  const data = Object.values(byDepartment);
  const colors = labels.map((_, i) => `hsl(${(i * 40) % 360}, 70%, 50%)`);

  return JSON.stringify({
    labels,
    datasets: [{
      label: '异常数量',
      data,
      backgroundColor: colors,
    }]
  });
}

/**
 * Build anomalies table HTML
 */
function buildAnomaliesTable(anomalies: AnomalyResult[]): string {
  if (anomalies.length === 0) {
    return '<p class="text-success">未检测到异常</p>';
  }

  const rows = anomalies.map(a => `
    <tr class="table-danger">
      <td>${a.patientId}</td>
      <td>${TYPE_LABELS[a.anomalyType] || a.anomalyType}</td>
      <td>${a.department || '-'}</td>
      <td>${a.description}</td>
      <td>${a.timestamp || '-'}</td>
    </tr>
  `).join('\n');

  return `
    <table class="table table-sm table-hover">
      <thead>
        <tr>
          <th>患者ID</th>
          <th>异常类型</th>
          <th>科室</th>
          <th>描述</th>
          <th>时间</th>
        </tr>
      </thead>
      <tbody>
        ${rows}
      </tbody>
    </table>
  `;
}

/**
 * Build timeline HTML
 */
function buildTimeline(anomalies: AnomalyResult[]): string {
  if (anomalies.length === 0) {
    return '<p class="text-success">无时间线数据</p>';
  }

  const sorted = [...anomalies]
    .filter(a => a.timestamp)
    .sort((a, b) => (a.timestamp || '').localeCompare(b.timestamp || ''));

  if (sorted.length === 0) {
    return '<p class="text-muted">无可用时间信息</p>';
  }

  return sorted.map(a => `
    <div class="timeline-item">
      <div class="timeline-date">${a.timestamp || '-'}</div>
      <div class="timeline-content">
        <div class="timeline-patient">
          患者: ${a.patientId}
          <span class="badge badge-anomaly badge-${a.anomalyType || 'unknown'} ms-2">${TYPE_LABELS[a.anomalyType] || a.anomalyType}</span>
        </div>
        <p class="timeline-desc">${a.description}</p>
        <small class="text-muted">科室: ${a.department || '-'}</small>
      </div>
    </div>
  `).join('\n');
}

/**
 * Main visualizer class
 */
export class AnomalyVisualizer {
  /**
   * Render report from detection result
   */
  static renderReport(result: DetectionResult, outputPath: string): void {
    generateHTMLReport(result, outputPath);
  }
}
