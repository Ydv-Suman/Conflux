package com.conflux.chatservice.message.controller;

import com.conflux.chatservice.message.dto.MessageResponse;
import com.conflux.chatservice.message.dto.ReadPositionRequest;
import com.conflux.chatservice.message.dto.SendMessageRequest;
import com.conflux.chatservice.message.dto.UnreadCountResponse;
import com.conflux.chatservice.message.service.ChatService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/teams/{teamId}")
public class ChatController {

    private final ChatService chatService;

    public ChatController(ChatService chatService) {
        this.chatService = chatService;
    }

    @GetMapping("/messages")
    public List<MessageResponse> getHistory(
            @PathVariable UUID teamId,
            @RequestParam(required = false) Long before,
            @RequestParam(defaultValue = "50") int limit,
            @AuthenticationPrincipal Jwt jwt) {
        UUID userId = UUID.fromString(jwt.getSubject());
        chatService.requireMembership(userId, teamId);
        return chatService.getHistory(teamId, before, limit);
    }

    @PostMapping("/messages")
    @ResponseStatus(HttpStatus.CREATED)
    public MessageResponse sendMessage(
            @PathVariable UUID teamId,
            @Valid @RequestBody SendMessageRequest request,
            @AuthenticationPrincipal Jwt jwt) {
        UUID userId = UUID.fromString(jwt.getSubject());
        chatService.requireMembership(userId, teamId);
        return chatService.sendMessage(teamId, userId, request);
    }

    @PutMapping("/read-position")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void updateReadPosition(
            @PathVariable UUID teamId,
            @Valid @RequestBody ReadPositionRequest request,
            @AuthenticationPrincipal Jwt jwt) {
        UUID userId = UUID.fromString(jwt.getSubject());
        chatService.requireMembership(userId, teamId);
        chatService.updateReadPosition(teamId, userId, request.lastReadSequence());
    }

    @GetMapping("/unread")
    public UnreadCountResponse getUnreadCount(
            @PathVariable UUID teamId,
            @AuthenticationPrincipal Jwt jwt) {
        UUID userId = UUID.fromString(jwt.getSubject());
        chatService.requireMembership(userId, teamId);
        return new UnreadCountResponse(chatService.getUnreadCount(teamId, userId));
    }

    @PostMapping("/messages/{messageId}/acknowledge")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void acknowledgeUrgent(
            @PathVariable UUID teamId,
            @PathVariable UUID messageId,
            @AuthenticationPrincipal Jwt jwt) {
        UUID userId = UUID.fromString(jwt.getSubject());
        chatService.requireMembership(userId, teamId);
        chatService.acknowledgeUrgent(teamId, userId, messageId);
    }
}
