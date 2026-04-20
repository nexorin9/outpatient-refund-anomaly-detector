/**
 * History Module for CLI History Feature
 * Stores analysis results and parameters for later retrieval
 * Uses sql.js (pure JavaScript SQLite implementation via WebAssembly)
 */

import * as fs from 'fs';
import * as path from 'path';
import initSqlJs, { Database as SqlJsDatabase } from 'sql.js';
import { DetectionResult } from './types';

const DB_DIR = path.join(__dirname, '..', 'data');
const DB_FILE_PATH = path.join(DB_DIR, 'history.db');

let db: SqlJsDatabase | null = null;
let dbInitPromise: Promise<SqlJsDatabase> | null = null;

/**
 * Initialize the SQLite database (async)
 */
async function initDb(): Promise<SqlJsDatabase> {
  if (db) {
    return db;
  }

  // Ensure data directory exists
  if (!fs.existsSync(DB_DIR)) {
    fs.mkdirSync(DB_DIR, { recursive: true });
  }

  const SQL = await initSqlJs();

  // Try to load existing database
  if (fs.existsSync(DB_FILE_PATH)) {
    try {
      const buffer = fs.readFileSync(DB_FILE_PATH);
      db = new SQL.Database(buffer);
    } catch {
      db = new SQL.Database();
    }
  } else {
    db = new SQL.Database();
  }

  // Create tables if they don't exist
  db.run(`
    CREATE TABLE IF NOT EXISTS history (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      input_file TEXT NOT NULL,
      output_file TEXT,
      format TEXT NOT NULL,
      total_records INTEGER NOT NULL,
      total_anomalies INTEGER NOT NULL,
      result_data TEXT NOT NULL,
      created_at TEXT NOT NULL
    )
  `);

  // Create index for faster queries
  db.run(`
    CREATE INDEX IF NOT EXISTS idx_history_created_at ON history(created_at DESC)
  `);

  return db;
}

/**
 * Get database instance (async)
 */
async function getDb(): Promise<SqlJsDatabase> {
  if (!dbInitPromise) {
    dbInitPromise = initDb();
  }
  return dbInitPromise;
}

/**
 * Save database to file
 */
function saveDb(): void {
  if (db) {
    const data = db.export();
    const buffer = Buffer.from(data);
    fs.writeFileSync(DB_FILE_PATH, buffer);
  }
}

export interface HistoryEntry {
  id: number;
  inputFile: string;
  outputFile: string | null;
  format: string;
  totalRecords: number;
  totalAnomalies: number;
  createdAt: string;
  resultData: string;
}

export interface HistorySummary {
  id: number;
  inputFile: string;
  outputFile: string | null;
  format: string;
  totalRecords: number;
  totalAnomalies: number;
  createdAt: string;
}

/**
 * Save analysis result to history (async)
 */
export async function saveToHistoryAsync(
  inputFile: string,
  outputFile: string | null,
  format: string,
  totalRecords: number,
  result: DetectionResult
): Promise<number> {
  const database = await getDb();

  const resultData = JSON.stringify(result);
  const createdAt = result.processedAt || new Date().toISOString();

  database.run(
    `INSERT INTO history (input_file, output_file, format, total_records, total_anomalies, result_data, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?)`,
    [inputFile, outputFile || null, format, totalRecords, result.stats.totalAnomalies, resultData, createdAt]
  );

  // Get the last inserted id
  const resultSet = database.exec('SELECT last_insert_rowid() as id');
  const id = resultSet.length > 0 && resultSet[0].values.length > 0 ? resultSet[0].values[0][0] as number : -1;

  // Clean up old entries (keep only last 100)
  database.run(`
    DELETE FROM history WHERE id NOT IN (
      SELECT id FROM history ORDER BY created_at DESC LIMIT 100
    )
  `);

  saveDb();
  return id;
}

/**
 * Get all history entries as summaries (without full result data)
 */
export async function getHistorySummariesAsync(limit: number = 50): Promise<HistorySummary[]> {
  const database = await getDb();

  const resultSet = database.exec(`
    SELECT id, input_file, output_file, format, total_records, total_anomalies, created_at
    FROM history
    ORDER BY created_at DESC
    LIMIT ${limit}
  `);

  if (resultSet.length === 0) {
    return [];
  }

  const columns = resultSet[0].columns;
  const values = resultSet[0].values;

  return values.map((row) => ({
    id: row[columns.indexOf('id')] as number,
    inputFile: row[columns.indexOf('input_file')] as string,
    outputFile: row[columns.indexOf('output_file')] as string | null,
    format: row[columns.indexOf('format')] as string,
    totalRecords: row[columns.indexOf('total_records')] as number,
    totalAnomalies: row[columns.indexOf('total_anomalies')] as number,
    createdAt: row[columns.indexOf('created_at')] as string,
  }));
}

/**
 * Get history count
 */
export async function getHistoryCountAsync(): Promise<number> {
  const database = await getDb();
  const resultSet = database.exec('SELECT COUNT(*) as count FROM history');
  return resultSet.length > 0 && resultSet[0].values.length > 0 ? resultSet[0].values[0][0] as number : 0;
}

/**
 * Get full history entry by ID
 */
export async function getHistoryByIdAsync(id: number): Promise<HistoryEntry | null> {
  const database = await getDb();

  const stmt = database.prepare(`
    SELECT id, input_file, output_file, format, total_records, total_anomalies, result_data, created_at
    FROM history
    WHERE id = ?
  `);
  stmt.bind([id]);

  if (stmt.step()) {
    const row = stmt.getAsObject();
    stmt.free();
    return {
      id: row.id as number,
      inputFile: row.input_file as string,
      outputFile: row.output_file as string | null,
      format: row.format as string,
      totalRecords: row.total_records as number,
      totalAnomalies: row.total_anomalies as number,
      resultData: row.result_data as string,
      createdAt: row.created_at as string,
    };
  }

  stmt.free();
  return null;
}

/**
 * Delete a history entry by ID
 */
export async function deleteHistoryByIdAsync(id: number): Promise<boolean> {
  const database = await getDb();
  database.run('DELETE FROM history WHERE id = ?', [id]);
  saveDb();
  return true;
}

/**
 * Clear all history
 */
export async function clearHistoryAsync(): Promise<void> {
  const database = await getDb();
  database.run('DELETE FROM history');
  saveDb();
}

// Sync wrappers for backward compatibility
export function saveToHistory(
  inputFile: string,
  outputFile: string | null,
  format: string,
  totalRecords: number,
  result: DetectionResult
): number {
  // For backward compatibility - initialize synchronously if not already done
  const database = getSyncDb();
  if (!database) {
    console.error('Database not initialized');
    return -1;
  }

  const resultData = JSON.stringify(result);
  const createdAt = result.processedAt || new Date().toISOString();

  database.run(
    `INSERT INTO history (input_file, output_file, format, total_records, total_anomalies, result_data, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?)`,
    [inputFile, outputFile || null, format, totalRecords, result.stats.totalAnomalies, resultData, createdAt]
  );

  // Get the last inserted id
  const resultSet = database.exec('SELECT last_insert_rowid() as id');
  const id = resultSet.length > 0 && resultSet[0].values.length > 0 ? resultSet[0].values[0][0] as number : -1;

  // Clean up old entries (keep only last 100)
  database.run(`
    DELETE FROM history WHERE id NOT IN (
      SELECT id FROM history ORDER BY created_at DESC LIMIT 100
    )
  `);

  saveDb();
  return id;
}

export function getHistorySummaries(limit: number = 50): HistorySummary[] {
  const database = getSyncDb();
  if (!database) return [];

  const resultSet = database.exec(`
    SELECT id, input_file, output_file, format, total_records, total_anomalies, created_at
    FROM history
    ORDER BY created_at DESC
    LIMIT ${limit}
  `);

  if (resultSet.length === 0) {
    return [];
  }

  const columns = resultSet[0].columns;
  const values = resultSet[0].values;

  return values.map((row) => ({
    id: row[columns.indexOf('id')] as number,
    inputFile: row[columns.indexOf('input_file')] as string,
    outputFile: row[columns.indexOf('output_file')] as string | null,
    format: row[columns.indexOf('format')] as string,
    totalRecords: row[columns.indexOf('total_records')] as number,
    totalAnomalies: row[columns.indexOf('total_anomalies')] as number,
    createdAt: row[columns.indexOf('created_at')] as string,
  }));
}

export function getHistoryById(id: number): HistoryEntry | null {
  const database = getSyncDb();
  if (!database) return null;

  const stmt = database.prepare(`
    SELECT id, input_file, output_file, format, total_records, total_anomalies, result_data, created_at
    FROM history
    WHERE id = ?
  `);
  stmt.bind([id]);

  if (stmt.step()) {
    const row = stmt.getAsObject();
    stmt.free();
    return {
      id: row.id as number,
      inputFile: row.input_file as string,
      outputFile: row.output_file as string | null,
      format: row.format as string,
      totalRecords: row.total_records as number,
      totalAnomalies: row.total_anomalies as number,
      resultData: row.result_data as string,
      createdAt: row.created_at as string,
    };
  }

  stmt.free();
  return null;
}

export function deleteHistoryById(id: number): boolean {
  const database = getSyncDb();
  if (!database) return false;
  database.run('DELETE FROM history WHERE id = ?', [id]);
  saveDb();
  return true;
}

export function clearHistory(): void {
  const database = getSyncDb();
  if (!database) return;
  database.run('DELETE FROM history');
  saveDb();
}

export function getHistoryCount(): number {
  const database = getSyncDb();
  if (!database) return 0;
  const resultSet = database.exec('SELECT COUNT(*) as count FROM history');
  return resultSet.length > 0 && resultSet[0].values.length > 0 ? resultSet[0].values[0][0] as number : 0;
}

// Synchronous database access using a one-time initialization
let syncInitDone = false;

function getSyncDb(): SqlJsDatabase | null {
  // If already initialized, return it
  if (db && syncInitDone) {
    return db;
  }

  // If sync init already in progress or done, return current state
  if (syncInitDone) {
    return db;
  }

  // Try to do sync initialization using fs read
  // sql.js needs WASM but we can create a minimal database synchronously
  try {
    // Ensure data directory exists
    if (!fs.existsSync(DB_DIR)) {
      fs.mkdirSync(DB_DIR, { recursive: true });
    }

    // For sync access, we need to have the WASM initialized
    // Since sql.js requires async init, we return null for sync if not ready
    // The async functions should be used for proper operation
    return null;
  } catch {
    return null;
  }
}

// Initialize database on module load (async, doesn't block)
initDb().then(() => {
  syncInitDone = true;
}).catch((err) => {
  console.error('Failed to initialize history database:', err);
});