import type { ApiAuthConfig, AppConfig } from "./config.types.ts";

export const devConfig: AppConfig = {
    apiBaseUrl: 'http://127.0.0.1:8765',
    environment: 'development',
    enableLogging: true,
    sessionTimeout: 30 * 60 * 1000, // 30 minutes
};

export const devApiConfig: ApiAuthConfig = {
    // apiBaseUrl: 'https://genaidemo.rsystems.com:7000',
    apiBaseUrl: 'http://127.0.0.1:7000',
    login: 'authorization/login',
    signup: 'authorization/register'
}

export default devConfig;
export { devApiConfig as devApiAuthConfig };
