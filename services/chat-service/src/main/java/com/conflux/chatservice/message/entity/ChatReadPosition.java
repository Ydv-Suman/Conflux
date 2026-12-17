package com.conflux.chatservice.message.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.IdClass;
import jakarta.persistence.Table;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "chat_read_positions")
@IdClass(ChatReadPositionId.class)
public class ChatReadPosition {

    @Id
    @Column(name = "team_id")
    private UUID teamId;

    @Id
    @Column(name = "user_id")
    private UUID userId;

    @Column(name = "last_read_sequence", nullable = false)
    private long lastReadSequence;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected ChatReadPosition() {}

    public ChatReadPosition(UUID teamId, UUID userId, long lastReadSequence) {
        this.teamId = teamId;
        this.userId = userId;
        this.lastReadSequence = lastReadSequence;
        this.updatedAt = Instant.now();
    }

    public UUID getTeamId() { return teamId; }
    public UUID getUserId() { return userId; }
    public long getLastReadSequence() { return lastReadSequence; }
    public Instant getUpdatedAt() { return updatedAt; }

    public void advanceTo(long sequence) {
        if (sequence > this.lastReadSequence) {
            this.lastReadSequence = sequence;
            this.updatedAt = Instant.now();
        }
    }
}
