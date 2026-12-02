const sessionKey = 'mai-space-session';
let session = JSON.parse(sessionStorage.getItem(sessionKey) || 'null');
let pendingRefresh;

export function getSession() {
  return session;
}

export function setSession(value) {
  session = value;
  if (value) sessionStorage.setItem(sessionKey, JSON.stringify(value));
  else sessionStorage.removeItem(sessionKey);
}

const messages = {
  400: 'Проверьте заполненные поля.',
  401: 'Сессия истекла. Войдите снова.',
  403: 'У вас нет доступа к этому действию.',
  404: 'Запрошенные данные не найдены.',
  409: 'Это время уже занято.',
};

export class ApiError extends Error {
  constructor(status, data) {
    const fields = ['username', 'email', 'password', 'first_name', 'last_name', 'start', 'end', 'room', 'purpose', 'non_field_errors'];
    const validation = fields.flatMap(field => {
      const value = data?.[field];
      return Array.isArray(value) ? value.filter(item => typeof item === 'string') : typeof value === 'string' ? [value] : [];
    });
    const detail = typeof data?.detail === 'string' ? data.detail : '';
    super((status === 400 && validation.join(' ')) || (status === 409 && detail) ||
      messages[status] || 'Сервер временно недоступен. Попробуйте ещё раз.');
    this.status = status;
  }
}

async function send(path, { query, body, access } = {}) {
  const url = new URL('/api/' + path, location.origin);
  if (query) url.search = new URLSearchParams(query);
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (access) headers.Authorization = 'Bearer ' + access;

  let response;
  try {
    response = await fetch(url, {
      method: body === undefined ? 'GET' : 'POST',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error('Не удалось связаться с сервером. Проверьте подключение и повторите попытку.');
  }

  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) throw new ApiError(response.ok ? 502 : response.status, data);
  return data;
}

async function refreshSession(previous) {
  if (session !== previous) return session;
  if (!pendingRefresh || pendingRefresh.previous !== previous) {
    const promise = (async () => {
      try {
        const tokens = await send('auth/refresh/', { body: { refresh: previous.refresh } });
        if (session === previous) setSession({ ...previous, ...tokens });
        return session;
      } catch (error) {
        if (![400, 401, 403].includes(error.status)) throw error;
        if (session === previous) setSession(null);
        return null;
      }
    })();
    pendingRefresh = { previous, promise };
    promise.finally(() => {
      if (pendingRefresh?.promise === promise) pendingRefresh = undefined;
    }).catch(() => {});
  }
  return pendingRefresh.promise;
}

export async function api(path, { publicRequest = false, ...options } = {}) {
  const previous = publicRequest ? null : session;
  try {
    return await send(path, { ...options, access: previous?.access });
  } catch (error) {
    if (error.status !== 401 || !previous?.refresh) throw error;
    const updated = await refreshSession(previous);
    if (!updated) throw new ApiError(401);
    try {
      return await send(path, { ...options, access: updated.access });
    } catch (retryError) {
      if (retryError.status === 401 && session === updated) setSession(null);
      throw retryError;
    }
  }
}

export function list(data) {
  return Array.isArray(data) ? data : data.results;
}
