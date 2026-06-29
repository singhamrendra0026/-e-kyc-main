import { ENABLE_LOGGING } from '../config';

/**
 * Logger utility that respects the enableLogging configuration
 */
class Logger {
  private isEnabled: boolean;

  constructor() {
    this.isEnabled = ENABLE_LOGGING;
  }

  log(...args: unknown[]): void {
    if (this.isEnabled) {
      console.log(...args);
    }
  }

  error(...args: unknown[]): void {
    // Always log errors, regardless of enableLogging setting
    console.error(...args);
  }

  warn(...args: unknown[]): void {
    if (this.isEnabled) {
      console.warn(...args);
    }
  }

  info(...args: unknown[]): void {
    if (this.isEnabled) {
      console.info(...args);
    }
  }

  debug(...args: unknown[]): void {
    if (this.isEnabled) {
      console.debug(...args);
    }
  }
}

export const logger = new Logger();
export default logger;

