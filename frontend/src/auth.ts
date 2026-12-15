import type { AuthSession } from './types';

type RegisterInput = {
  username: string;
  email: string;
  password: string;
  display_name?: string;
};

async function authRequest<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api/v1/auth/${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-Requested-With': 'XMLHttpRequest',
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const message = typeof error?.detail === 'string'
      ? error.detail
      : '提交的信息格式有误，请检查后重试';
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function login(input: { username: string; password: string }): Promise<AuthSession> {
  return authRequest<AuthSession>('login', input);
}

export function register(input: RegisterInput): Promise<AuthSession> {
  return authRequest<AuthSession>('register', input);
}

export async function getSession(): Promise<AuthSession | null> {
  const response = await fetch('/api/v1/auth/me', { credentials: 'include', cache: 'no-store' });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error('登录状态加载失败，请刷新页面重试');
  return response.json() as Promise<AuthSession>;
}

export function logout(): Promise<void> {
  return authRequest<void>('logout', {});
}
