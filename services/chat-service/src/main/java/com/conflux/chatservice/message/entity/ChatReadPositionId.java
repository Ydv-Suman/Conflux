package com.conflux.chatservice.message.entity;

import java.io.Serializable;
import java.util.Objects;
import java.util.UUID;

public class ChatReadPositionId implements Serializable {

    private UUID teamId;
    private UUID userId;

    public ChatReadPositionId() {}

    public ChatReadPositionId(UUID teamId, UUID userId) {
        this.teamId = teamId;
        this.userId = userId;
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof ChatReadPositionId that)) return false;
        return Objects.equals(teamId, that.teamId) && Objects.equals(userId, that.userId);
    }

    @Override
    public int hashCode() {
        return Objects.hash(teamId, userId);
    }
}
