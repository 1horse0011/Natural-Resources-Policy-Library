CREATE TABLE IF NOT EXISTS download_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  visitor_hash TEXT NOT NULL,
  file_type TEXT NOT NULL CHECK(file_type IN ('技术标准','法律法规')),
  file_name TEXT NOT NULL,
  file_url_hash TEXT NOT NULL,
  created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_download_logs_visitor_time
  ON download_logs(visitor_hash, created_at);

CREATE INDEX IF NOT EXISTS idx_download_logs_time
  ON download_logs(created_at);
