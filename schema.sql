
-- =========================================================
-- CISC 450: Database Design
-- MindTrack: Personal Activity and Wellbeing Analytics
-- Group Members: Ezana Asfaw, Hamza Omar, and Keri Gagnow
-- Database: SQLite
-- =========================================================


-- Enable foreign key enforcement
PRAGMA foreign_keys = ON;


-- =========================================================
-- 1. USER PROFILE
-- Stores user profiles and their login information.
-- =========================================================

CREATE TABLE IF NOT EXISTS user_profile (
    user_id         INTEGER PRIMARY KEY,
    profile_name    TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash   TEXT NOT NULL
);


-- =========================================================
-- 2. ACTIVITY CATEGORY
-- Stores general categories such as Health and Academic.
-- =========================================================

CREATE TABLE IF NOT EXISTS activity_category (
    category_id     INTEGER PRIMARY KEY,
    category_name   TEXT NOT NULL UNIQUE
);


-- =========================================================
-- 3. ACTIVITY TYPE
-- Stores user-defined activities within categories.
-- =========================================================

CREATE TABLE IF NOT EXISTS activity_type (
    user_id          INTEGER NOT NULL,
    activity_type_id INTEGER NOT NULL,
    category_id      INTEGER NOT NULL,
    type_name        TEXT NOT NULL COLLATE NOCASE,
    is_archived      BOOLEAN NOT NULL DEFAULT 0,

    PRIMARY KEY (user_id, activity_type_id),

    FOREIGN KEY (user_id)
        REFERENCES user_profile(user_id),

    FOREIGN KEY (category_id)
        REFERENCES activity_category(category_id),

    UNIQUE (user_id, type_name),

    CHECK (is_archived IN (0, 1))
);


-- =========================================================
-- 4. DAILY CHECK-IN
-- Records daily mood and energy ratings for each user.
-- =========================================================

CREATE TABLE IF NOT EXISTS daily_check_in (
    user_id         INTEGER NOT NULL,
    check_in_date   DATE NOT NULL,
    mood_rating     INTEGER NOT NULL,
    energy_rating   INTEGER NOT NULL,
    comment         TEXT,

    PRIMARY KEY (user_id, check_in_date),

    FOREIGN KEY (user_id)
        REFERENCES user_profile(user_id),

    CHECK (mood_rating BETWEEN 1 AND 5),
    CHECK (energy_rating BETWEEN 1 AND 5)
);


-- =========================================================
-- 5. ACTIVITY LOG
-- Records completed activities, dates, and durations.
-- =========================================================

CREATE TABLE IF NOT EXISTS activity_log (
    user_id           INTEGER NOT NULL,
    log_id            INTEGER NOT NULL,
    activity_type_id  INTEGER NOT NULL,
    activity_date     DATE NOT NULL,
    start_time        TIME NOT NULL,
    duration_minutes  INTEGER NOT NULL,
    notes             TEXT,

    PRIMARY KEY (user_id, log_id),

    FOREIGN KEY (user_id)
        REFERENCES user_profile(user_id),

    FOREIGN KEY (user_id, activity_type_id)
        REFERENCES activity_type(user_id, activity_type_id),

    CHECK (duration_minutes BETWEEN 1 AND 1440)
);


-- =========================================================
-- 6. ACTIVITY TAG
-- Stores user-created tags for organizing activities.
-- =========================================================

CREATE TABLE IF NOT EXISTS activity_tag (
    user_id     INTEGER NOT NULL,
    tag_id      INTEGER NOT NULL,
    tag_name    TEXT NOT NULL COLLATE NOCASE,

    PRIMARY KEY (user_id, tag_id),

    FOREIGN KEY (user_id)
        REFERENCES user_profile(user_id),

    UNIQUE (user_id, tag_name)
);


-- =========================================================
-- 7. ACTIVITY LOG TAG
-- Connects activity logs to their assigned tags.
-- Resolves a many-to-many relationship.
-- =========================================================

CREATE TABLE IF NOT EXISTS activity_log_tag (
    user_id    INTEGER NOT NULL,
    log_id     INTEGER NOT NULL,
    tag_id     INTEGER NOT NULL,

    PRIMARY KEY (user_id, log_id, tag_id),

    FOREIGN KEY (user_id, log_id)
        REFERENCES activity_log(user_id, log_id)
        ON DELETE CASCADE,

    FOREIGN KEY (user_id, tag_id)
        REFERENCES activity_tag(user_id, tag_id)
);


-- =========================================================
-- 8. WEEKLY GOAL
-- Stores weekly targets for categories or activity types.
-- =========================================================

CREATE TABLE IF NOT EXISTS weekly_goal (
    user_id           INTEGER NOT NULL,
    goal_id           INTEGER NOT NULL,
    week_start_date   DATE NOT NULL,
    target_minutes    INTEGER NOT NULL,
    category_id       INTEGER,
    activity_type_id  INTEGER,

    PRIMARY KEY (user_id, goal_id),

    FOREIGN KEY (user_id)
        REFERENCES user_profile(user_id),

    FOREIGN KEY (category_id)
        REFERENCES activity_category(category_id),

    FOREIGN KEY (user_id, activity_type_id)
        REFERENCES activity_type(user_id, activity_type_id),

    CHECK (strftime('%w', week_start_date) = '1'),
    CHECK (target_minutes > 0),

    CHECK (
        (category_id IS NULL) !=
        (activity_type_id IS NULL)
    )
);


-- =========================================================
-- INDEXES
-- Improve query performance and prevent duplicate goals.
-- =========================================================

-- One category goal per user, week, and category
CREATE UNIQUE INDEX IF NOT EXISTS goal_category
ON weekly_goal (user_id, week_start_date, category_id)
WHERE category_id IS NOT NULL;


-- One activity-type goal per user, week, and activity type
CREATE UNIQUE INDEX IF NOT EXISTS goal_type
ON weekly_goal (user_id, week_start_date, activity_type_id)
WHERE activity_type_id IS NOT NULL;


-- Improve activity history searches by user and date
CREATE INDEX IF NOT EXISTS log_date
ON activity_log (user_id, activity_date);


-- =========================================================
-- INITIAL DATA
-- Insert the six default activity categories.
-- =========================================================

INSERT OR IGNORE INTO activity_category
    (category_id, category_name)
VALUES
    (1, 'Health'),
    (2, 'Academic'),
    (3, 'Social'),
    (4, 'Rest'),
    (5, 'Work'),
    (6, 'Personal');
