const LOWER = 'abcdefghijkmnopqrstuvwxyz';
const UPPER = 'ABCDEFGHJKLMNPQRSTUVWXYZ';
const DIGITS = '23456789';
const SYMBOLS = '!@#$%^&*()-_=+[]{}:,.?';
const ALL = LOWER + UPPER + DIGITS + SYMBOLS;
const encoder = new TextEncoder();
const decoder = new TextDecoder();

function cryptoApi(api) {
  const selected = api || globalThis.crypto;
  if (!selected?.subtle || !selected?.getRandomValues) {
    throw new Error('web_crypto_unavailable');
  }
  return selected;
}

function randomIndex(max, api) {
  const crypto = cryptoApi(api);
  const range = 0x1_0000_0000;
  const limit = Math.floor(range / max) * max;
  const value = new Uint32Array(1);
  do {
    crypto.getRandomValues(value);
  } while (value[0] >= limit);
  return value[0] % max;
}

function isIpLiteral(hostname) {
  return hostname.includes(':') || /^\d{1,3}(?:\.\d{1,3}){3}$/.test(hostname);
}

export function normaliseOrigin(input) {
  if (typeof input !== 'string' || input.length > 2048) {
    throw new TypeError('invalid_origin');
  }
  let url;
  try {
    url = new URL(input);
  } catch {
    throw new TypeError('invalid_origin');
  }
  const hostname = url.hostname.toLowerCase().replace(/\.$/, '');
  if (url.protocol !== 'https:' || url.username || url.password ||
      url.pathname !== '/' || url.search || url.hash ||
      !hostname || isIpLiteral(hostname) ||
      hostname === 'localhost' || hostname.endsWith('.localhost') ||
      hostname.endsWith('.local') || hostname.endsWith('.internal') ||
      hostname.endsWith('.test') || hostname.endsWith('.invalid')) {
    throw new TypeError('unsafe_origin');
  }
  return `https://${hostname}${url.port ? `:${url.port}` : ''}`;
}

export function validatePageUrl(input, expectedOrigin) {
  const origin = normaliseOrigin(expectedOrigin);
  if (typeof input !== 'string' || input.length > 4096) {
    throw new TypeError('invalid_page_url');
  }
  let url;
  try {
    url = new URL(input);
  } catch {
    throw new TypeError('invalid_page_url');
  }
  if (url.protocol !== 'https:' || url.username || url.password || url.origin !== origin) {
    throw new TypeError('page_origin_mismatch');
  }
  return url.toString();
}

export function generatePassword(length = 32, api) {
  if (!Number.isInteger(length) || length < 20 || length > 64) {
    throw new TypeError('password_length_out_of_range');
  }
  const crypto = cryptoApi(api);
  const chars = [
    LOWER[randomIndex(LOWER.length, crypto)],
    UPPER[randomIndex(UPPER.length, crypto)],
    DIGITS[randomIndex(DIGITS.length, crypto)],
    SYMBOLS[randomIndex(SYMBOLS.length, crypto)],
  ];
  while (chars.length < length) chars.push(ALL[randomIndex(ALL.length, crypto)]);
  for (let i = chars.length - 1; i > 0; i -= 1) {
    const j = randomIndex(i + 1, crypto);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }
  return chars.join('');
}

export function base64ToBytes(value) {
  if (typeof value !== 'string' || !/^[A-Za-z0-9+/]+={0,2}$/.test(value)) {
    throw new TypeError('invalid_vault_key');
  }
  let binary;
  try {
    binary = atob(value);
  } catch {
    throw new TypeError('invalid_vault_key');
  }
  const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
  if (bytes.length !== 32) throw new TypeError('invalid_vault_key');
  return bytes;
}

async function importVaultKey(keyMaterial, api) {
  const crypto = cryptoApi(api);
  const bytes = keyMaterial instanceof Uint8Array ? keyMaterial : base64ToBytes(keyMaterial);
  if (bytes.byteLength !== 32) throw new TypeError('invalid_vault_key');
  return crypto.subtle.importKey('raw', bytes, { name: 'AES-GCM' }, false, ['encrypt', 'decrypt']);
}

function aadFor(id, origin) {
  if (typeof id !== 'string' || !/^[A-Za-z0-9_-]{8,80}$/.test(id)) {
    throw new TypeError('invalid_credential_id');
  }
  const boundOrigin = normaliseOrigin(origin);
  return encoder.encode(`ghostcorp-muse-browser:v1:${id}:${boundOrigin}`);
}

function bytesToBase64(bytes) {
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

export async function encryptCredential(keyMaterial, id, payload, api) {
  const crypto = cryptoApi(api);
  const key = await importVaultKey(keyMaterial, crypto);
  if (!payload || typeof payload !== 'object') throw new TypeError('invalid_credential_payload');
  const origin = normaliseOrigin(payload.origin);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const plaintext = encoder.encode(JSON.stringify({ ...payload, origin }));
  const ciphertext = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv, additionalData: aadFor(id, origin), tagLength: 128 },
    key,
    plaintext,
  );
  return { v: 1, origin, iv: bytesToBase64(iv), ciphertext: bytesToBase64(new Uint8Array(ciphertext)) };
}

export async function decryptCredential(keyMaterial, id, record, api) {
  const crypto = cryptoApi(api);
  if (!record || record.v !== 1 || typeof record.iv !== 'string' || typeof record.ciphertext !== 'string') {
    throw new TypeError('invalid_encrypted_record');
  }
  const key = await importVaultKey(keyMaterial, crypto);
  const origin = normaliseOrigin(record.origin);
  const iv = Uint8Array.from(atob(record.iv), (char) => char.charCodeAt(0));
  const ciphertext = Uint8Array.from(atob(record.ciphertext), (char) => char.charCodeAt(0));
  if (iv.length !== 12 || ciphertext.length < 16 || ciphertext.length > 8192) {
    throw new TypeError('invalid_encrypted_record');
  }
  const plaintext = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv, additionalData: aadFor(id, origin), tagLength: 128 },
    key,
    ciphertext,
  );
  const payload = JSON.parse(decoder.decode(plaintext));
  if (!payload || payload.origin !== origin) throw new TypeError('credential_origin_mismatch');
  return payload;
}
