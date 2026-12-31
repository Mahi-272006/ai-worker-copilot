import type { SupervisorChatRequest, SupervisorChatResponse } from '../backendTypes';
import { apiClient } from './client';

export const supervisorApi = {
  chat: (request: SupervisorChatRequest) =>
    apiClient.postJson<SupervisorChatResponse>('/api/supervisor/chat', request),
};
