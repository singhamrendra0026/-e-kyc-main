import devConfig, { devApiAuthConfig } from './config.dev';
import prodConfig, { prodApiAuthConfig } from './config.prod';
import type { AppConfig, ApiAuthConfig } from './config.types.ts';

const getEnvironment = (): 'development' | 'production' => {
    return import.meta.env.PROD ? 'production' : 'development';
};

const getConfig = (): AppConfig => {
    const env = getEnvironment();
    return env === 'production' ? prodConfig : devConfig;
};

export const getApiAuthConfig = (): ApiAuthConfig => {
    const env = getEnvironment();
    return env === 'production' ? prodApiAuthConfig : devApiAuthConfig;
};

export const config = getConfig();

export const { apiBaseUrl: API_AUTH_BASE_URL, login: API_AUTH_LOGIN, signup: API_AUTH_SIGNUP } = getApiAuthConfig();

export const API_BASE_URL = config.apiBaseUrl;
export const ENVIRONMENT = config.environment;
export const ENABLE_LOGGING = config.enableLogging;
export const SESSION_TIMEOUT = config.sessionTimeout;

export default config;


