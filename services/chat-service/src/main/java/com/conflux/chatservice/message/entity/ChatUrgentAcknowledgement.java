package com.conflux.chatservice.message.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.IdClass;
import jakarta.persistence.Table;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "chat_urgent_acknowledgements")
@IdClass(ChatUrgentAcknowledgementId.class)
public class ChatUrgentAcknowledgement {

    @Id
    @Column(name = "message_id")
    private UUID messageId;

    @Id
    @Column(name = "user_id")
    private UUID userId;

    @Column(name = "acknowledged_at", nullable = false)
    private Instant acknowledgedAt;

    protected ChatUrgentAcknowledgement() {}

    public ChatUrgentAcknowledgement(UUID messageId, UUID userId) {
        this.messageId = messageId;
        this.userId = userId;
        this.acknowledgedAt = Instant.now();
    }

    public UUID getMessageId() { return messageId; }
    public UUID getUserId() { return userId; }
    public Instant getAcknowledgedAt() { return acknowledgedAt; }
}
