-- The team roster lives in Identity Service; no duplicate chat membership table.
CREATE TABLE chat_messages (
    id UUID PRIMARY KEY,
    team_id UUID NOT NULL,
    sequence BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
    sender_id UUID NOT NULL,
    ciphertext BYTEA NOT NULL,
    nonce BYTEA NOT NULL,
    key_id VARCHAR(128) NOT NULL,
    urgent BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chat_messages_nonce_length CHECK (octet_length(nonce) = 12),
    CONSTRAINT chat_messages_ciphertext_present CHECK (octet_length(ciphertext) > 16)
);
CREATE INDEX ix_chat_messages_team_sequence ON chat_messages(team_id, sequence DESC);

CREATE TABLE chat_read_positions (
    team_id UUID NOT NULL,
    user_id UUID NOT NULL,
    last_read_sequence BIGINT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (team_id, user_id),
    CONSTRAINT chat_read_position_nonnegative CHECK (last_read_sequence >= 0)
);

CREATE TABLE chat_urgent_acknowledgements (
    message_id UUID NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    acknowledged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (message_id, user_id)
);
