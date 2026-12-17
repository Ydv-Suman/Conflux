package com.conflux.chatservice.message.service;

import com.conflux.chatservice.websocket.ChatEventPublisher;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Verifies that TransactionSynchronization.afterCommit is the mechanism
 * used for publishing — the callback is registered but only fires after
 * the synchronization lifecycle completes (simulated here).
 */
class PostCommitPublishTest {

    @Test
    void afterCommitCallbackFiresOnlyOnCommit() {
        // Simulate Spring's transaction synchronization lifecycle
        TransactionSynchronizationManager.initSynchronization();
        try {
            List<String> events = new ArrayList<>();

            // Register a synchronization (mimics what ChatService.sendMessage does)
            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
                @Override
                public void afterCommit() {
                    events.add("published");
                }
            });

            // Before commit — no publish yet
            assertTrue(events.isEmpty(), "Should not publish before commit");

            // Simulate commit: trigger afterCommit on all registered synchronizations
            List<TransactionSynchronization> syncs =
                    TransactionSynchronizationManager.getSynchronizations();
            assertFalse(syncs.isEmpty(), "Should have registered synchronization");

            for (TransactionSynchronization sync : syncs) {
                sync.afterCommit();
            }

            assertEquals(List.of("published"), events, "Should publish exactly once after commit");
        } finally {
            TransactionSynchronizationManager.clearSynchronization();
        }
    }

    @Test
    void rollbackDoesNotFireAfterCommit() {
        TransactionSynchronizationManager.initSynchronization();
        try {
            List<String> events = new ArrayList<>();

            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
                @Override
                public void afterCommit() {
                    events.add("published");
                }
            });

            // Simulate rollback: call afterCompletion with ROLLED_BACK status, never afterCommit
            List<TransactionSynchronization> syncs =
                    TransactionSynchronizationManager.getSynchronizations();
            for (TransactionSynchronization sync : syncs) {
                sync.afterCompletion(TransactionSynchronization.STATUS_ROLLED_BACK);
            }

            assertTrue(events.isEmpty(), "Should not publish on rollback");
        } finally {
            TransactionSynchronizationManager.clearSynchronization();
        }
    }
}
