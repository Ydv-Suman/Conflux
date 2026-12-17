package com.conflux.chatservice.message.entity;

import java.io.Serializable;
import java.util.Objects;
import java.util.UUID;

public class ChatUrgentAcknowledgementId implements Serializable {

    private UUID messageId;
    private UUID userId;

    public ChatUrgentAcknowledgementId() {}

    public ChatUrgentAcknowledgementId(UUID messageId, UUID userId) {
        this.messageId = messageId;
        this.userId = userId;
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof ChatUrgentAcknowledgementId that)) return false;
        return Objects.equals(messageId, that.messageId) && Objects.equals(userId, that.userId);
    }

    @Override
    public int hashCode() {
        return Objects.hash(messageId, userId);
    }
}
