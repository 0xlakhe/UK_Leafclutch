import "server-only";

export type ThrottleCheck =
  | { allowed: true }
  | { allowed: false; retryAfterSeconds: number };

type AttemptRecord = {
  failures: number[];
  lockedUntil: number | null;
};

export type FailedLoginThrottleOptions = {
  maxFailures?: number;
  windowMs?: number;
  lockMs?: number;
};

/**
 * In-memory failed-sign-in throttle keyed by SHA-256 email hash plus IP.
 *
 * Phase 1 runs one Next.js process per environment and this state is
 * per-instance: a restart clears it and a second instance would keep its own
 * counters. Supabase Auth's built-in limits remain the backstop.
 */
export class FailedLoginThrottle {
  private readonly maxFailures: number;
  private readonly windowMs: number;
  private readonly lockMs: number;
  private readonly records = new Map<string, AttemptRecord>();

  constructor(options: FailedLoginThrottleOptions = {}) {
    this.maxFailures = options.maxFailures ?? 5;
    this.windowMs = options.windowMs ?? 15 * 60_000;
    this.lockMs = options.lockMs ?? 15 * 60_000;
  }

  check(key: string, now: number): ThrottleCheck {
    const record = this.records.get(key);

    if (!record) {
      return { allowed: true };
    }

    if (record.lockedUntil !== null) {
      if (record.lockedUntil > now) {
        return {
          allowed: false,
          retryAfterSeconds: Math.max(
            1,
            Math.ceil((record.lockedUntil - now) / 1_000),
          ),
        };
      }

      this.records.delete(key);
      return { allowed: true };
    }

    this.prune(record, now);

    if (record.failures.length === 0) {
      this.records.delete(key);
    }

    return { allowed: true };
  }

  recordFailure(key: string, now: number): void {
    const record = this.records.get(key) ?? {
      failures: [],
      lockedUntil: null,
    };

    if (record.lockedUntil !== null) {
      if (record.lockedUntil > now) {
        this.records.set(key, record);
        return;
      }

      record.lockedUntil = null;
      record.failures = [];
    }

    this.prune(record, now);
    record.failures.push(now);

    if (record.failures.length >= this.maxFailures) {
      record.lockedUntil = now + this.lockMs;
      record.failures = [];
    }

    this.records.set(key, record);
  }

  recordSuccess(key: string): void {
    this.records.delete(key);
  }

  private prune(record: AttemptRecord, now: number): void {
    const cutoff = now - this.windowMs;
    record.failures = record.failures.filter((at) => at > cutoff);
  }
}

const globalThrottle = globalThis as typeof globalThis & {
  __leafclutchFailedLoginThrottle?: FailedLoginThrottle;
};

/** Process-wide instance so Next.js dev reloads do not reset the counters. */
export function getFailedLoginThrottle(): FailedLoginThrottle {
  globalThrottle.__leafclutchFailedLoginThrottle ??=
    new FailedLoginThrottle();

  return globalThrottle.__leafclutchFailedLoginThrottle;
}
