package com.conflux.chatservice.message.service;

import com.conflux.chatservice.encryption.MessageEncryptionService;
import com.conflux.chatservice.encryption.MessageEncryptionService.EncryptionResult;
import com.conflux.chatservice.identity.client.TeamAuthorizationClient;
import com.conflux.chatservice.message.dto.MessageResponse;
import com.conflux.chatservice.message.dto.MessageResponse.AcknowledgementResponse;
import com.conflux.chatservice.message.dto.SendMessageRequest;
import com.conflux.chatservice.message.entity.ChatMessage;
import com.conflux.chatservice.message.entity.ChatReadPosition;
import com.conflux.chatservice.message.entity.ChatUrgentAcknowledgement;
import com.conflux.chatservice.message.repository.ChatMessageRepository;
import com.conflux.chatservice.message.repository.ChatReadPositionRepository;
import com.conflux.chatservice.message.repository.ChatUrgentAcknowledgementRepository;
import com.conflux.chatservice.websocket.ChatEventPublisher;
import jakarta.persistence.EntityManager;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.domain.PageRequest;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.web.server.ResponseStatusException;

import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.stream.Collectors;

@Service
public class ChatService {

    private static final int MAX_PAGE_SIZE = 50;

    private final ChatMessageRepository messageRepo;
    private final ChatReadPositionRepository readPositionRepo;
    private final ChatUrgentAcknowledgementRepository ackRepo;
    private final MessageEncryptionService encryption;
    private final TeamAuthorizationClient teamAuth;
    private final ChatEventPublisher eventPublisher;
    private final EntityManager entityManager;
    private final int urgentLimitPerHour;

    public ChatService(
            ChatMessageRepository messageRepo,
            ChatReadPositionRepository readPositionRepo,
            ChatUrgentAcknowledgementRepository ackRepo,
            MessageEncryptionService encryption,
            TeamAuthorizationClient teamAuth,
            ChatEventPublisher eventPublisher,
            EntityManager entityManager,
            @Value("${app.urgent.limit-per-hour}") int urgentLimitPerHour) {
        this.messageRepo = messageRepo;
        this.readPositionRepo = readPositionRepo;
        this.ackRepo = ackRepo;
        this.encryption = encryption;
        this.teamAuth = teamAuth;
        this.eventPublisher = eventPublisher;
        this.entityManager = entityManager;
        this.urgentLimitPerHour = urgentLimitPerHour;
    }

    public void requireMembership(UUID userId, UUID teamId) {
        if (!teamAuth.isMember(userId, teamId)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Not a member of this team");
        }
    }

    @Transactional(readOnly = true)
    public List<MessageResponse> getHistory(UUID teamId, Long before, int limit) {
        int pageSize = Math.min(Math.max(limit, 1), MAX_PAGE_SIZE);
        PageRequest page = PageRequest.of(0, pageSize);
        List<ChatMessage> messages = before != null
                ? messageRepo.findHistoryBefore(teamId, before, page)
                : messageRepo.findLatest(teamId, page);
        return toResponseBatch(messages);
    }

    @Transactional
    public MessageResponse sendMessage(UUID teamId, UUID senderId, SendMessageRequest request) {
        // Idempotency: reuse existing message if already sent
        Optional<ChatMessage> existing = messageRepo.findById(request.idempotencyId());
        if (existing.isPresent()) {
            ChatMessage msg = existing.get();
            if (msg.getTeamId().equals(teamId) && msg.getSenderId().equals(senderId)) {
                return toResponse(msg);
            }
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Idempotency ID collision");
        }

        if (request.urgent()) {
            long recentUrgent = messageRepo.countByTeamIdAndSenderIdAndUrgentTrueAndCreatedAtAfter(
                    teamId, senderId, Instant.now().minus(1, ChronoUnit.HOURS));
            if (recentUrgent >= urgentLimitPerHour) {
                throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS,
                        "Urgent message limit reached (" + urgentLimitPerHour + "/hour)");
            }
        }

        UUID messageId = request.idempotencyId();
        EncryptionResult encrypted = encryption.encrypt(request.text(), teamId, messageId);
        ChatMessage message = new ChatMessage(
                messageId, teamId, senderId,
                encrypted.ciphertext(), encrypted.nonce(), encrypted.keyId(),
                request.urgent());
        message = messageRepo.saveAndFlush(message);
        // PostgreSQL generates sequence on insert; refresh the managed entity before
        // constructing the response so the sequence is available to clients.
        entityManager.refresh(message);
        MessageResponse response = toResponse(message);

        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCommit() {
                eventPublisher.publishMessage(teamId, response);
            }
        });

        return response;
    }

    @Transactional
    public void updateReadPosition(UUID teamId, UUID userId, long lastReadSequence) {
        long maxSeq = messageRepo.findMaxSequence(teamId);
        long clampedSequence = Math.min(lastReadSequence, maxSeq);
        if (clampedSequence <= 0) return;

        ChatReadPosition position = readPositionRepo.findByTeamIdAndUserId(teamId, userId)
                .orElse(new ChatReadPosition(teamId, userId, 0));
        position.advanceTo(clampedSequence);
        readPositionRepo.save(position);
    }

    @Transactional(readOnly = true)
    public long getUnreadCount(UUID teamId, UUID userId) {
        long lastRead = readPositionRepo.findByTeamIdAndUserId(teamId, userId)
                .map(ChatReadPosition::getLastReadSequence)
                .orElse(0L);
        return messageRepo.countUnread(teamId, lastRead, userId);
    }

    @Transactional
    public void acknowledgeUrgent(UUID teamId, UUID userId, UUID messageId) {
        ChatMessage message = messageRepo.findById(messageId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Message not found"));
        if (!message.getTeamId().equals(teamId)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Message does not belong to this team");
        }
        if (!message.isUrgent()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Message is not urgent");
        }
        if (ackRepo.existsById(new com.conflux.chatservice.message.entity.ChatUrgentAcknowledgementId(messageId, userId))) {
            return; // already acknowledged
        }
        ackRepo.save(new ChatUrgentAcknowledgement(messageId, userId));
    }

    @Transactional(readOnly = true)
    public List<MessageResponse> getMessagesSince(UUID teamId, long afterSequence, int limit) {
        int pageSize = Math.min(Math.max(limit, 1), MAX_PAGE_SIZE);
        return toResponseBatch(
                messageRepo.findAfterSequence(teamId, afterSequence, PageRequest.of(0, pageSize)));
    }

    /** Batch-converts messages, loading all urgent acknowledgements in a single query. */
    private List<MessageResponse> toResponseBatch(List<ChatMessage> messages) {
        List<UUID> urgentIds = messages.stream()
                .filter(ChatMessage::isUrgent)
                .map(ChatMessage::getId)
                .toList();
        Map<UUID, List<AcknowledgementResponse>> acksByMessage = urgentIds.isEmpty()
                ? Map.of()
                : ackRepo.findByMessageIdIn(urgentIds).stream()
                    .collect(Collectors.groupingBy(
                            ChatUrgentAcknowledgement::getMessageId,
                            Collectors.mapping(
                                    a -> new AcknowledgementResponse(a.getUserId(), a.getAcknowledgedAt()),
                                    Collectors.toList())));
        return messages.stream()
                .map(msg -> toResponse(msg, acksByMessage.getOrDefault(msg.getId(), List.of())))
                .toList();
    }

    /** Single-message conversion — used for sendMessage where acks are always empty. */
    private MessageResponse toResponse(ChatMessage msg) {
        return toResponse(msg, msg.isUrgent()
                ? ackRepo.findByMessageId(msg.getId()).stream()
                    .map(a -> new AcknowledgementResponse(a.getUserId(), a.getAcknowledgedAt()))
                    .toList()
                : List.of());
    }

    private MessageResponse toResponse(ChatMessage msg, List<AcknowledgementResponse> acks) {
        String plaintext;
        try {
            plaintext = encryption.decrypt(
                    msg.getCiphertext(), msg.getNonce(), msg.getKeyId(),
                    msg.getTeamId(), msg.getId());
        } catch (IllegalStateException failure) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
                    "Unable to decrypt message — encryption key may be unavailable");
        }

        return new MessageResponse(
                msg.getId(), msg.getTeamId(), msg.getSequence(),
                msg.getSenderId(), plaintext, msg.isUrgent(),
                msg.getCreatedAt(), acks);
    }
}
