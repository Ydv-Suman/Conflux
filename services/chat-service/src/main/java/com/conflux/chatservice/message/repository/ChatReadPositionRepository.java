package com.conflux.chatservice.message.repository;

import com.conflux.chatservice.message.entity.ChatReadPosition;
import com.conflux.chatservice.message.entity.ChatReadPositionId;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;
import java.util.UUID;

public interface ChatReadPositionRepository extends JpaRepository<ChatReadPosition, ChatReadPositionId> {

    Optional<ChatReadPosition> findByTeamIdAndUserId(UUID teamId, UUID userId);
}
