PRAGMA foreign_keys = ON;

BEGIN;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE
        CHECK(
            length(username) BETWEEN 3 AND 20
            AND username NOT GLOB '*[^A-Za-z0-9_]*'
        ),
    password_hash TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id)
        ON DELETE RESTRICT,
    kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
    name TEXT NOT NULL
        CHECK(length(name) BETWEEN 1 AND 20 AND name = trim(name)),
    UNIQUE(user_id, kind, name)
);

CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id)
        ON DELETE RESTRICT,
    amount_fen INTEGER NOT NULL
        CHECK(
            typeof(amount_fen) = 'integer'
            AND amount_fen BETWEEN 1 AND 9999999999
        ),
    occurred_on TEXT NOT NULL
        CHECK(
            occurred_on GLOB
                '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
            AND date(occurred_on, '+0 days') IS NOT NULL
            AND date(occurred_on, '+0 days') = occurred_on
        ),
    remark TEXT NOT NULL DEFAULT ''
        CHECK(length(remark) <= 200)
);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id)
        ON DELETE RESTRICT,
    month TEXT NOT NULL
        CHECK(
            month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
            AND substr(month, 6, 2) BETWEEN '01' AND '12'
        ),
    amount_fen INTEGER NOT NULL
        CHECK(
            typeof(amount_fen) = 'integer'
            AND amount_fen BETWEEN 1 AND 9999999999
        ),
    UNIQUE(user_id, month)
);

CREATE TRIGGER IF NOT EXISTS categories_identity_immutable
BEFORE UPDATE OF user_id, kind ON categories
WHEN NEW.user_id <> OLD.user_id OR NEW.kind <> OLD.kind
BEGIN
    SELECT RAISE(ABORT, 'category owner and kind cannot change');
END;

CREATE INDEX IF NOT EXISTS idx_records_category_date
ON records(category_id, occurred_on DESC, id DESC);

COMMIT;