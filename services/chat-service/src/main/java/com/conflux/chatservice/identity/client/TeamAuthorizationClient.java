package com.conflux.chatservice.identity.client;

import java.util.UUID;

public interface TeamAuthorizationClient {

    boolean isMember(UUID userId, UUID teamId);
}
