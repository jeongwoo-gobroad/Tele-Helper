declare namespace Cloudflare {
  interface Env {
    DB?: D1Database;
    BUCKET?: R2Bucket;
    DEVICE_TOKEN?: string;
    LOGIN_SALT?: string;
    LOGIN_VERIFIER?: string;
  }
}
