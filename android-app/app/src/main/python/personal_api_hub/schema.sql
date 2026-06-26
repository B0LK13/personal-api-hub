CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    name TEXT,
    status TEXT,
    category TEXT,
    priority TEXT,
    notes TEXT,
    created_at TEXT,
    updated_at TEXT,
    phase INTEGER,
    due_date TEXT,
    project_id INTEGER,
    recurrence TEXT,
    github_issue TEXT,
    completion_time TEXT
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    name TEXT
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY,
    name TEXT,
    color TEXT
);

CREATE TABLE IF NOT EXISTS task_tags (
    task_id INTEGER,
    tag_id INTEGER,
    PRIMARY KEY (task_id, tag_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    ts TEXT,
    command TEXT,
    exit_code INTEGER
);
