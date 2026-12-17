package com.conflux.chatservice.message.repository;

import com.conflux.chatservice.message.entity.ChatUrgentAcknowledgement;
import com.conflux.chatservice.message.entity.ChatUrgentAcknowledgementId;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Collection;
import java.util.List;
import java.util.UUID;

public interface ChatUrgentAcknowledgementRepository extends JpaRepository<ChatUrgentAcknowledgement, ChatUrgentAcknowledgementId> {

    List<ChatUrgentAcknowledgement> findByMessageId(UUID messageId);

    List<ChatUrgentAcknowledgement> findByMessageIdIn(Collection<UUID> messageIds);
}
