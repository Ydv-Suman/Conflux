package com.conflux.chatservice.message.dto;

import jakarta.validation.constraints.Min;

public record ReadPositionRequest(@Min(1) long lastReadSequence) {}
