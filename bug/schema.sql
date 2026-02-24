CREATE TABLE developers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    specialties TEXT NOT NULL DEFAULT '[]',
    bugs_solved INTEGER NOT NULL DEFAULT 0,
    total_assigned INTEGER NOT NULL DEFAULT 0,
    accuracy REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE bugs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    labels TEXT NOT NULL DEFAULT '[]',
    github_url TEXT,
    github_issue_number INTEGER,
    source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'github')),
    assigned_developer TEXT,
    confidence REAL,
    model_used TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'solved', 'manual_assignment')),
    top_predictions TEXT NOT NULL DEFAULT '[]',
    tfidf_keywords TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(github_issue_number)
);

CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    bug_id INTEGER,
    developer_name TEXT,
    details TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (bug_id) REFERENCES bugs(id) ON DELETE SET NULL
);

CREATE TABLE model_metrics (
    model_name TEXT PRIMARY KEY,
    accuracy REAL NOT NULL DEFAULT 0,
    precision_score REAL NOT NULL DEFAULT 0,
    recall REAL NOT NULL DEFAULT 0,
    f1_score REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
