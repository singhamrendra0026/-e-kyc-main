import type { ApiAuthConfig, AppConfig } from "./config.types.ts";

export const prodConfig: AppConfig = {
    // apiBaseUrl: 'https://genaidemo.rsystems.com:9022',
    apiBaseUrl: 'http://127.0.0.1:8765',
    environment: 'production',
    enableLogging: false,
    sessionTimeout: 60 * 60 * 1000, // 60 minutes
};

export const prodApiConfig: ApiAuthConfig = {
    // apiBaseUrl: 'https://genaidemo.rsystems.com:7000',
    apiBaseUrl: 'http://127.0.0.1:7000',
    login: 'authorization/login',
    signup: 'authorization/register',
}

export default prodConfig;
export { prodApiConfig as prodApiAuthConfig };