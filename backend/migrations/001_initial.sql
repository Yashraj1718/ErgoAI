-- 001_initial.sql
-- ErgoAI schema: nine domain tables. Requires MySQL 8.0.16+ (CHECK constraints
-- are enforced from that version). All timestamps are UTC (the app sets
-- time_zone = '+00:00' on every connection).
--
-- Ownership: every user-owned row has user_id, and children reference parents
-- through composite foreign keys that include user_id, so the database itself
-- refuses a row that points at another user's data.

CREATE TABLE users (
  id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  email          VARCHAR(254) NOT NULL,
  password_hash  VARCHAR(255) NOT NULL,
  display_name   VARCHAR(80)  NOT NULL,
  timezone       VARCHAR(64)  NOT NULL DEFAULT 'UTC',
  is_active      BOOLEAN      NOT NULL DEFAULT TRUE,
  created_at     DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at     DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  last_login_at  DATETIME(3)  NULL,
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE user_sessions (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id       BIGINT UNSIGNED NOT NULL,
  token_hash    BINARY(32)   NOT NULL,
  created_at    DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  last_seen_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  expires_at    DATETIME(3)  NOT NULL,
  revoked_at    DATETIME(3)  NULL,
  user_agent    VARCHAR(255) NULL,
  UNIQUE KEY uq_sessions_token (token_hash),
  KEY ix_sessions_user (user_id),
  CONSTRAINT fk_sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE workstation_setups (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id      BIGINT UNSIGNED NOT NULL,
  name         VARCHAR(80)  NOT NULL,
  description  VARCHAR(500) NULL,
  archived_at  DATETIME(3)  NULL,
  created_at   DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at   DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  UNIQUE KEY uq_setups_user_name (user_id, name),
  UNIQUE KEY uq_setups_id_user (id, user_id),
  CONSTRAINT fk_setups_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE calibration_profiles (
  id                         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id                    BIGINT UNSIGNED NOT NULL,
  setup_id                   BIGINT UNSIGNED NOT NULL,
  version                    INT UNSIGNED NOT NULL,
  shoulder_tilt_baseline     DECIMAL(7,4) NOT NULL,
  head_tilt_baseline         DECIMAL(7,4) NOT NULL,
  neck_inclination_baseline  DECIMAL(7,4) NOT NULL,
  sample_count               SMALLINT UNSIGNED NOT NULL,
  restored_from_id           BIGINT UNSIGNED NULL,
  created_at                 DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  UNIQUE KEY uq_calib_setup_version (setup_id, version),
  UNIQUE KEY uq_calib_owner (id, setup_id, user_id),
  KEY ix_calib_setup_user (setup_id, user_id),
  CONSTRAINT fk_calib_setup FOREIGN KEY (setup_id, user_id)
    REFERENCES workstation_setups(id, user_id) ON DELETE CASCADE,
  CONSTRAINT fk_calib_restored FOREIGN KEY (restored_from_id)
    REFERENCES calibration_profiles(id) ON DELETE SET NULL,
  CONSTRAINT ck_calib_range CHECK (
    shoulder_tilt_baseline BETWEEN -180 AND 180 AND
    head_tilt_baseline BETWEEN -180 AND 180 AND
    neck_inclination_baseline BETWEEN -180 AND 180 AND
    sample_count >= 10)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE monitoring_sessions (
  id                 BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id            BIGINT UNSIGNED NOT NULL,
  setup_id           BIGINT UNSIGNED NOT NULL,
  calibration_id     BIGINT UNSIGNED NOT NULL,
  started_at         DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  last_heartbeat_at  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  ended_at           DATETIME(3) NULL,
  active_seconds     INT UNSIGNED NOT NULL DEFAULT 0,
  end_reason         ENUM('stopped','timeout') NULL,
  UNIQUE KEY uq_msess_owner (id, user_id, setup_id, calibration_id),
  KEY ix_msess_user_time (user_id, started_at),
  KEY ix_msess_setup_time (setup_id, started_at),
  KEY ix_msess_calib (calibration_id, setup_id, user_id),
  CONSTRAINT fk_msess_calib FOREIGN KEY (calibration_id, setup_id, user_id)
    REFERENCES calibration_profiles(id, setup_id, user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE posture_events (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id             BIGINT UNSIGNED NOT NULL,
  setup_id            BIGINT UNSIGNED NOT NULL,
  calibration_id      BIGINT UNSIGNED NOT NULL,
  session_id          BIGINT UNSIGNED NOT NULL,
  shoulder_deviation  DECIMAL(5,2) NOT NULL DEFAULT 0,
  head_deviation      DECIMAL(5,2) NOT NULL DEFAULT 0,
  neck_deviation      DECIMAL(5,2) NOT NULL DEFAULT 0,
  occurred_at         DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  KEY ix_events_user_time (user_id, occurred_at),
  KEY ix_events_setup_time (setup_id, occurred_at),
  KEY ix_events_session (session_id, user_id, setup_id, calibration_id),
  CONSTRAINT fk_events_session FOREIGN KEY (session_id, user_id, setup_id, calibration_id)
    REFERENCES monitoring_sessions(id, user_id, setup_id, calibration_id) ON DELETE CASCADE,
  CONSTRAINT ck_events_range CHECK (
    shoulder_deviation BETWEEN -180 AND 180 AND
    head_deviation BETWEEN -180 AND 180 AND
    neck_deviation BETWEEN -180 AND 180),
  CONSTRAINT ck_events_nonzero CHECK (
    shoulder_deviation <> 0 OR head_deviation <> 0 OR neck_deviation <> 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE recommendations (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id      BIGINT UNSIGNED NOT NULL,
  setup_id     BIGINT UNSIGNED NULL,
  period_days  SMALLINT UNSIGNED NOT NULL DEFAULT 7,
  content      TEXT NOT NULL,
  model        VARCHAR(64) NOT NULL,
  created_at   DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  KEY ix_rec_lookup (user_id, setup_id, created_at),
  KEY ix_rec_setup (setup_id, user_id),
  CONSTRAINT fk_rec_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_rec_setup FOREIGN KEY (setup_id, user_id)
    REFERENCES workstation_setups(id, user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE assistant_conversations (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id     BIGINT UNSIGNED NOT NULL,
  title       VARCHAR(120) NOT NULL,
  created_at  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at  DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  UNIQUE KEY uq_conv_owner (id, user_id),
  KEY ix_conv_user_recent (user_id, updated_at),
  CONSTRAINT fk_conv_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE assistant_messages (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  conversation_id  BIGINT UNSIGNED NOT NULL,
  user_id          BIGINT UNSIGNED NOT NULL,
  role             ENUM('user','model') NOT NULL,
  content          TEXT NOT NULL,
  created_at       DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  KEY ix_msg_conv (conversation_id, user_id, id),
  CONSTRAINT fk_msg_conv FOREIGN KEY (conversation_id, user_id)
    REFERENCES assistant_conversations(id, user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
