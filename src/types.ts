/**
 * TypeScript type definitions for outpatient-refund-anomaly-detector
 */

export interface RefundRecord {
  patientId: string;
  receiptNo: string;
  timestamp: string;
  department: string;
  chargeAmount: number;
  refundAmount: number;
  items: string[];
}

export interface AnomalyResult {
  patientId: string;
  anomalyType: AnomalyType;
  department?: string;
  description: string;
  details: Record<string, unknown>;
  timestamp?: string;
}

export type AnomalyType =
  | 'equal_refund'
  | 'high_freq_refund'
  | 'refund_then_charge'
  | 'large_refund'
  | 'abnormal_time';

export interface AnomalyStats {
  totalAnomalies: number;
  byType: Record<AnomalyType, number>;
  byDepartment: Record<string, number>;
}

export interface DetectionResult {
  anomalies: AnomalyResult[];
  stats: AnomalyStats;
  processedAt: string;
}

export interface CLIOptions {
  input?: string;
  output?: string;
  format?: 'json' | 'csv' | 'html';
  rules?: string[];
  config?: string;
  verbose?: boolean;
  save?: boolean;
}

export interface APIAnalyzeRequest {
  data: RefundRecord[];
}

export interface APIAnalyzeResponse {
  success: boolean;
  result?: DetectionResult;
  error?: string;
}
