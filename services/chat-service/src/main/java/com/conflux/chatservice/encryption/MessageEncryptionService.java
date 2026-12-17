package com.conflux.chatservice.encryption;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.json.JsonParser;
import org.springframework.boot.json.JsonParserFactory;
import org.springframework.stereotype.Service;

import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

@Service
public class MessageEncryptionService {

    private static final String ALGORITHM = "AES/GCM/NoPadding";
    private static final int GCM_TAG_BITS = 128;
    private static final int NONCE_BYTES = 12;

    private final Map<String, SecretKey> keyRing = new ConcurrentHashMap<>();
    private final String activeKeyId;
    private final SecureRandom random = new SecureRandom();

    /**
     * @param keysJson  JSON object mapping key IDs to base64-encoded 32-byte AES keys.
     *                  Example: {"key-1":"base64...","key-2":"base64..."}
     * @param activeId  which key ID to use for new encryptions
     */
    public MessageEncryptionService(
            @Value("${app.encryption.keys}") String keysJson,
            @Value("${app.encryption.active-key-id}") String activeId) {
        try {
            JsonParser parser = JsonParserFactory.getJsonParser();
            Map<String, Object> raw = parser.parseMap(keysJson);
            for (var entry : raw.entrySet()) {
                byte[] keyBytes = Base64.getDecoder().decode((String) entry.getValue());
                if (keyBytes.length != 32) {
                    throw new IllegalArgumentException(
                            "Key '" + entry.getKey() + "' must be exactly 32 bytes (AES-256), got " + keyBytes.length);
                }
                keyRing.put(entry.getKey(), new SecretKeySpec(keyBytes, "AES"));
            }
        } catch (IllegalArgumentException rethrow) {
            throw rethrow;
        } catch (Exception failure) {
            throw new IllegalArgumentException("Invalid encryption keys JSON", failure);
        }
        if (!keyRing.containsKey(activeId)) {
            throw new IllegalArgumentException("Active key ID '" + activeId + "' not found in key ring");
        }
        this.activeKeyId = activeId;
    }

    public String getActiveKeyId() {
        return activeKeyId;
    }

    public EncryptionResult encrypt(String plaintext, UUID teamId, UUID messageId) {
        byte[] nonce = new byte[NONCE_BYTES];
        random.nextBytes(nonce);
        byte[] aad = buildAad(teamId, messageId);
        try {
            Cipher cipher = Cipher.getInstance(ALGORITHM);
            cipher.init(Cipher.ENCRYPT_MODE, keyRing.get(activeKeyId), new GCMParameterSpec(GCM_TAG_BITS, nonce));
            cipher.updateAAD(aad);
            byte[] ciphertext = cipher.doFinal(plaintext.getBytes(StandardCharsets.UTF_8));
            return new EncryptionResult(ciphertext, nonce, activeKeyId);
        } catch (Exception failure) {
            throw new IllegalStateException("Encryption failed", failure);
        }
    }

    public String decrypt(byte[] ciphertext, byte[] nonce, String keyId, UUID teamId, UUID messageId) {
        SecretKey key = resolveKey(keyId);
        byte[] aad = buildAad(teamId, messageId);
        try {
            Cipher cipher = Cipher.getInstance(ALGORITHM);
            cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(GCM_TAG_BITS, nonce));
            cipher.updateAAD(aad);
            return new String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8);
        } catch (Exception failure) {
            throw new IllegalStateException("Decryption failed — possible tampering or wrong key", failure);
        }
    }

    private SecretKey resolveKey(String keyId) {
        SecretKey key = keyRing.get(keyId);
        if (key == null) {
            throw new IllegalStateException("Unknown encryption key ID: " + keyId);
        }
        return key;
    }

    private byte[] buildAad(UUID teamId, UUID messageId) {
        ByteBuffer buf = ByteBuffer.allocate(32);
        buf.putLong(teamId.getMostSignificantBits());
        buf.putLong(teamId.getLeastSignificantBits());
        buf.putLong(messageId.getMostSignificantBits());
        buf.putLong(messageId.getLeastSignificantBits());
        return buf.array();
    }

    public record EncryptionResult(byte[] ciphertext, byte[] nonce, String keyId) {}
}
