package com.conflux.chatservice.message.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "chat_messages")
public class ChatMessage {

    @Id
    private UUID id;

    @Column(name = "team_id", nullable = false)
    private UUID teamId;

    @Column(name = "sequence", insertable = false, updatable = false)
    private Long sequence;

    @Column(name = "sender_id", nullable = false)
    private UUID senderId;

    @Column(nullable = false, columnDefinition = "bytea")
    private byte[] ciphertext;

    @Column(nullable = false, columnDefinition = "bytea")
    private byte[] nonce;

    @Column(name = "key_id", nullable = false, length = 128)
    private String keyId;

    @Column(nullable = false)
    private boolean urgent;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    protected ChatMessage() {}

    public ChatMessage(UUID id, UUID teamId, UUID senderId, byte[] ciphertext,
                       byte[] nonce, String keyId, boolean urgent) {
        this.id = id;
        this.teamId = teamId;
        this.senderId = senderId;
        this.ciphertext = ciphertext;
        this.nonce = nonce;
        this.keyId = keyId;
        this.urgent = urgent;
        this.createdAt = Instant.now();
    }

    public UUID getId() { return id; }
    public UUID getTeamId() { return teamId; }
    public Long getSequence() { return sequence; }
    public UUID getSenderId() { return senderId; }
    public byte[] getCiphertext() { return ciphertext; }
    public byte[] getNonce() { return nonce; }
    public String getKeyId() { return keyId; }
    public boolean isUrgent() { return urgent; }
    public Instant getCreatedAt() { return createdAt; }
}
