import type { UUID } from './backendTypes';

/** Check the shape of an identifier supplied by the caller. */
export function isUuid(value: string | undefined): value is UUID {
  return !!value && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
}
