package com.conflux.chatservice.message.dto;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record MessageResponse(
        UUID id,
        UUID teamId,
        long sequence,
        UUID senderId,
        String text,
        boolean urgent,
        Instant createdAt,
        List<AcknowledgementResponse> acknowledgements
) {
    public record AcknowledgementResponse(UUID userId, Instant acknowledgedAt) {}
}
