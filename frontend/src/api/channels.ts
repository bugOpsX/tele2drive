import { apiRequest } from "./client";

export interface StorageChannelPublic {
  id: string;
  tg_channel_id: number;
  title: string;
  is_private: boolean;
  is_active_default: boolean;
  permission_status: string;
  verified_at: string | null;
  created_at: string;
}

export async function fetchChannels(): Promise<StorageChannelPublic[]> {
  return apiRequest<StorageChannelPublic[]>("/api/v1/channels");
}

export async function createStorageChannel(title: string, about?: string): Promise<StorageChannelPublic> {
  return apiRequest<StorageChannelPublic>("/api/v1/channels/create", {
    method: "POST",
    body: JSON.stringify({ title, about: about || "Private Telegram Drive storage channel" }),
  });
}

export async function connectStorageChannel(identifier: string): Promise<StorageChannelPublic> {
  return apiRequest<StorageChannelPublic>("/api/v1/channels/connect", {
    method: "POST",
    body: JSON.stringify({ identifier }),
  });
}

export async function setDefaultChannel(channelId: string): Promise<StorageChannelPublic> {
  return apiRequest<StorageChannelPublic>(`/api/v1/channels/${channelId}/set-default`, {
    method: "POST",
  });
}

export async function verifyChannel(channelId: string): Promise<StorageChannelPublic> {
  return apiRequest<StorageChannelPublic>(`/api/v1/channels/${channelId}/verify`, {
    method: "POST",
  });
}

export async function detachChannel(channelId: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>(`/api/v1/channels/${channelId}`, {
    method: "DELETE",
  });
}
