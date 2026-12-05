import { apiRequest } from "@/lib/api-client";
import type { ApiEnvelope, HealthResponse, TokenResponse, UserProfile } from "@/types/cms";

export const authService = {
  async healthCheck(): Promise<HealthResponse> {
    return apiRequest<HealthResponse>("/health", { token: null });
  },

  async register(payload: {
    email: string;
    password: string;
    full_name: string;
    organization_name: string;
  }): Promise<TokenResponse> {
    const res = await apiRequest<ApiEnvelope<TokenResponse>>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
      token: null,
    });
    return res.data;
  },

  async login(payload: { email: string; password: string }): Promise<TokenResponse> {
    const res = await apiRequest<ApiEnvelope<TokenResponse>>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
      token: null,
    });
    return res.data;
  },

  async getMe(token?: string | null): Promise<UserProfile> {
    const res = await apiRequest<ApiEnvelope<UserProfile>>("/auth/me", { token });
    return res.data;
  },
};
