CREATE TABLE IF NOT EXISTS profiles (
  code TEXT PRIMARY KEY,
  secret_hash TEXT NOT NULL,
  payload TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_profiles_updated_at ON profiles(updated_at);
