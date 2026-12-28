CREATE TABLE IF NOT EXISTS profiles (
  code TEXT PRIMARY KEY,
  secret_hash TEXT NOT NULL,
  payload TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_profiles_updated_at ON profiles(updated_at);

-- One Pokémon for another between two friends. Only the two of them can read a row.
-- status: offered, then once and for good accepted, declined, cancelled or expired
CREATE TABLE IF NOT EXISTS trades (
  id TEXT PRIMARY KEY,
  from_code TEXT NOT NULL,
  to_code TEXT NOT NULL,
  give TEXT NOT NULL,
  want TEXT NOT NULL,
  reply TEXT,
  status TEXT NOT NULL,
  from_done INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_trades_from ON trades(from_code);
CREATE INDEX IF NOT EXISTS idx_trades_to ON trades(to_code, status);
