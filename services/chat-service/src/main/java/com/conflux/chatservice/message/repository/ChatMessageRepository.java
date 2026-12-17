package com.conflux.chatservice.message.repository;

import com.conflux.chatservice.message.entity.ChatMessage;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public interface ChatMessageRepository extends JpaRepository<ChatMessage, UUID> {

    @Query("SELECT m FROM ChatMessage m WHERE m.teamId = :teamId AND m.sequence < :before ORDER BY m.sequence DESC")
    List<ChatMessage> findHistoryBefore(UUID teamId, long before, Pageable pageable);

    @Query("SELECT m FROM ChatMessage m WHERE m.teamId = :teamId ORDER BY m.sequence DESC")
    List<ChatMessage> findLatest(UUID teamId, Pageable pageable);

    @Query("SELECT m FROM ChatMessage m WHERE m.teamId = :teamId AND m.sequence > :afterSequence ORDER BY m.sequence ASC")
    List<ChatMessage> findAfterSequence(UUID teamId, long afterSequence, Pageable pageable);

    @Query("SELECT COALESCE(MAX(m.sequence), 0) FROM ChatMessage m WHERE m.teamId = :teamId")
    long findMaxSequence(UUID teamId);

    @Query("SELECT COUNT(m) FROM ChatMessage m WHERE m.teamId = :teamId AND m.sequence > :afterSequence AND m.senderId <> :excludeSender")
    long countUnread(UUID teamId, long afterSequence, UUID excludeSender);

    long countByTeamIdAndSenderIdAndUrgentTrueAndCreatedAtAfter(UUID teamId, UUID senderId, Instant after);
}
