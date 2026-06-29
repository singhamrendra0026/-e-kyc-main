export interface AppConfig {
    apiBaseUrl: string;
    environment: 'development' | 'production';
    enableLogging: boolean;
    sessionTimeout: number; // in milliseconds
}

export interface ApiAuthConfig {
    apiBaseUrl: string;
    login: string;
    signup: string;
}
