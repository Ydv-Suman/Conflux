import { CHAT_API_URL } from '../../config';
import { authenticatedServiceRequest } from '../auth/session';

export type ChatMessage = {
  id: string;
  teamId: string;
  sequence: number;
  senderId: string;
  text: string;
  urgent: boolean;
  createdAt: string;
  acknowledgements: { userId: string; acknowledgedAt: string }[];
};

export type UnreadCount = { count: number };

export const getMessages = (teamId: string, before?: number, limit = 50) =>
  authenticatedServiceRequest<ChatMessage[]>(
    CHAT_API_URL,
    `/api/teams/${teamId}/messages?limit=${limit}${before != null ? `&before=${before}` : ''}`,
    'GET',
  );

export const sendMessage = (teamId: string, text: string, urgent = false) =>
  authenticatedServiceRequest<ChatMessage>(
    CHAT_API_URL,
    `/api/teams/${teamId}/messages`,
    'POST',
    { idempotencyId: crypto.randomUUID(), text, urgent },
  );

export const updateReadPosition = (teamId: string, lastReadSequence: number) =>
  authenticatedServiceRequest(
    CHAT_API_URL,
    `/api/teams/${teamId}/read-position`,
    'PUT',
    { lastReadSequence },
  );

export const getUnreadCount = (teamId: string) =>
  authenticatedServiceRequest<UnreadCount>(
    CHAT_API_URL,
    `/api/teams/${teamId}/unread`,
    'GET',
  );

export const acknowledgeUrgent = (teamId: string, messageId: string) =>
  authenticatedServiceRequest(
    CHAT_API_URL,
    `/api/teams/${teamId}/messages/${messageId}/acknowledge`,
    'POST',
  );
