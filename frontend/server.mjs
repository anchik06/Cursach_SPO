import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname } from 'node:path';
import { Readable } from 'node:stream';

const upstream = new URL(process.env.API_TARGET || 'https://store-difficulty-sys-convenient.trycloudflare.com');
const port = Number(process.env.PORT || 5173);
const pages = new Set(['/', '/auth', '/booking', '/my-bookings', '/schedule', '/about']);
const types = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.webp': 'image/webp' };

createServer(async (request, response) => {
  const url = new URL(request.url, 'http://localhost');
  if (url.pathname.startsWith('/api/')) {
    try {
      const headers = { Accept: 'application/json' };
      for (const name of ['authorization', 'content-type']) {
        if (request.headers[name]) headers[name] = request.headers[name];
      }
      const options = { method: request.method, headers, redirect: 'manual', signal: AbortSignal.timeout(20000) };
      if (!['GET', 'HEAD'].includes(request.method)) {
          const chunks = [];
          for await (const chunk of request) {
              chunks.push(chunk);
          }
          options.body = Buffer.concat(chunks);
      }
      const result = await fetch(new URL(url.pathname + url.search, upstream), options);
      response.writeHead(result.status, {
        'Content-Type': result.headers.get('content-type') || 'application/json',
        'Cache-Control': 'no-store',
      });
      if (result.body) {
        const body = Readable.fromWeb(result.body);
        body.on('error', () => response.destroy());
        response.on('close', () => body.destroy());
        body.pipe(response);
      } else {
        response.end();
      }
    } catch {
      response.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' });
      response.end(JSON.stringify({ detail: 'Сервер временно недоступен. Попробуйте ещё раз.' }));
    }
    return;
  }

  const file = pages.has(url.pathname) ? '/index.html' : url.pathname;
  if (!/^\/(?:[a-z-]+\.(?:html|css|js)|assets\/0[1-6]\.webp)$/.test(file)) {
    response.writeHead(404).end('Страница не найдена');
    return;
  }
  try {
    const data = await readFile(new URL('./public' + file, import.meta.url));
    response.writeHead(200, { 'Content-Type': types[extname(file)] }).end(data);
  } catch {
    response.writeHead(404).end('Файл не найден');
  }
}).listen(port, '127.0.0.1', () => console.log(`MAI Space — http://127.0.0.1:${port}`));
