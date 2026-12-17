package com.conflux.chatservice.encryption;

import org.junit.jupiter.api.Test;

import java.util.Base64;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class MessageEncryptionServiceTest {

    private static final String KEY_1 = Base64.getEncoder().encodeToString(new byte[32]); // all-zero for test
    private static final String KEY_2;

    static {
        byte[] k2 = new byte[32];
        k2[0] = 1;
        KEY_2 = Base64.getEncoder().encodeToString(k2);
    }

    private MessageEncryptionService singleKey() {
        String json = "{\"key-1\":\"" + KEY_1 + "\"}";
        return new MessageEncryptionService(json, "key-1");
    }

    private MessageEncryptionService twoKeys(String activeId) {
        String json = "{\"key-1\":\"" + KEY_1 + "\",\"key-2\":\"" + KEY_2 + "\"}";
        return new MessageEncryptionService(json, activeId);
    }

    @Test
    void encryptDecryptRoundTrip() {
        var svc = singleKey();
        UUID teamId = UUID.randomUUID();
        UUID messageId = UUID.randomUUID();
        var result = svc.encrypt("hello team", teamId, messageId);
        String decrypted = svc.decrypt(result.ciphertext(), result.nonce(), result.keyId(), teamId, messageId);
        assertEquals("hello team", decrypted);
    }

    @Test
    void ciphertextDiffersFromPlaintext() {
        var svc = singleKey();
        UUID teamId = UUID.randomUUID();
        UUID messageId = UUID.randomUUID();
        var result = svc.encrypt("secret", teamId, messageId);
        assertNotEquals("secret", new String(result.ciphertext()));
    }

    @Test
    void wrongTeamIdFailsDecryption() {
        var svc = singleKey();
        UUID teamId = UUID.randomUUID();
        UUID messageId = UUID.randomUUID();
        var result = svc.encrypt("hello", teamId, messageId);
        UUID wrongTeam = UUID.randomUUID();
        assertThrows(IllegalStateException.class, () ->
                svc.decrypt(result.ciphertext(), result.nonce(), result.keyId(), wrongTeam, messageId));
    }

    @Test
    void wrongMessageIdFailsDecryption() {
        var svc = singleKey();
        UUID teamId = UUID.randomUUID();
        UUID messageId = UUID.randomUUID();
        var result = svc.encrypt("hello", teamId, messageId);
        UUID wrongMsg = UUID.randomUUID();
        assertThrows(IllegalStateException.class, () ->
                svc.decrypt(result.ciphertext(), result.nonce(), result.keyId(), teamId, wrongMsg));
    }

    @Test
    void tamperedCiphertextFailsDecryption() {
        var svc = singleKey();
        UUID teamId = UUID.randomUUID();
        UUID messageId = UUID.randomUUID();
        var result = svc.encrypt("hello", teamId, messageId);
        byte[] tampered = result.ciphertext().clone();
        tampered[0] ^= 0xFF;
        assertThrows(IllegalStateException.class, () ->
                svc.decrypt(tampered, result.nonce(), result.keyId(), teamId, messageId));
    }

    @Test
    void keyRotationDecryptsOldMessages() {
        // Encrypt with key-1
        var svcV1 = twoKeys("key-1");
        UUID teamId = UUID.randomUUID();
        UUID messageId = UUID.randomUUID();
        var result = svcV1.encrypt("old message", teamId, messageId);
        assertEquals("key-1", result.keyId());

        // Rotate: active is now key-2, but key-1 still in ring
        var svcV2 = twoKeys("key-2");
        assertEquals("key-2", svcV2.getActiveKeyId());

        // Can still decrypt old message
        String decrypted = svcV2.decrypt(result.ciphertext(), result.nonce(), "key-1", teamId, messageId);
        assertEquals("old message", decrypted);

        // New messages use key-2
        var newResult = svcV2.encrypt("new message", teamId, UUID.randomUUID());
        assertEquals("key-2", newResult.keyId());
    }

    @Test
    void unknownKeyIdFails() {
        var svc = singleKey();
        UUID teamId = UUID.randomUUID();
        UUID messageId = UUID.randomUUID();
        var result = svc.encrypt("hello", teamId, messageId);
        assertThrows(IllegalStateException.class, () ->
                svc.decrypt(result.ciphertext(), result.nonce(), "nonexistent", teamId, messageId));
    }

    @Test
    void invalidActiveKeyIdRejectsConstruction() {
        assertThrows(IllegalArgumentException.class, () ->
                new MessageEncryptionService("{\"key-1\":\"" + KEY_1 + "\"}", "key-99"));
    }

    @Test
    void wrongKeySizeRejectsConstruction() {
        String shortKey = Base64.getEncoder().encodeToString(new byte[16]);
        assertThrows(IllegalArgumentException.class, () ->
                new MessageEncryptionService("{\"key-1\":\"" + shortKey + "\"}", "key-1"));
    }

    @Test
    void uniqueNoncePerEncryption() {
        var svc = singleKey();
        UUID teamId = UUID.randomUUID();
        var r1 = svc.encrypt("same text", teamId, UUID.randomUUID());
        var r2 = svc.encrypt("same text", teamId, UUID.randomUUID());
        assertFalse(java.util.Arrays.equals(r1.nonce(), r2.nonce()));
    }
}
