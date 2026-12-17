// All desktop HTTP and WebSocket traffic uses the same public gateway.
export const GATEWAY_API_URL = (
  import.meta.env.VITE_GATEWAY_API_URL ?? 'http://localhost:9090'
).replace(/\/$/, '');
export const API_URL = GATEWAY_API_URL;
export const WORKSPACE_API_URL = `${GATEWAY_API_URL}/workspace`;
export const COLLABORATION_WS_URL = `${GATEWAY_API_URL.replace(/^http/, 'ws')}/collaboration`;
export const AGENT_API_URL = `${GATEWAY_API_URL}/agent`;
export const CHAT_API_URL = `${GATEWAY_API_URL}/chat`;
export const CHAT_WS_URL = `${GATEWAY_API_URL.replace(/^http/, 'ws')}/chat`;
export const OAUTH_PATH = '/oauth2/authorization';
