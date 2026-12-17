package com.conflux.chatservice.message.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.UUID;

public record SendMessageRequest(
        @NotNull UUID idempotencyId,
        @NotBlank @Size(max = 4000) String text,
        boolean urgent
) {}
