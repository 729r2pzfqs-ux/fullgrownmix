CREATE TABLE IF NOT EXISTS dogs (
  id TEXT PRIMARY KEY,
  key_hash TEXT NOT NULL,          -- SHA-256 of the owner's private delete key
  mix TEXT NOT NULL,
  generation TEXT NOT NULL DEFAULT '',
  sex TEXT NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  photo INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved
  created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS dogs_status ON dogs (status, created);
CREATE TABLE IF NOT EXISTS weights (
  dog_id TEXT NOT NULL,
  weeks REAL NOT NULL,
  lb REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS weights_dog ON weights (dog_id);
-- Submissions per visitor and day, so one visitor cannot flood the queue.
CREATE TABLE IF NOT EXISTS hits (
  who TEXT NOT NULL,
  day TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (who, day)
);
