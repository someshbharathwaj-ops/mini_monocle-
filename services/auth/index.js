const crypto = require("crypto");
const express = require("express");
const jwt = require("jsonwebtoken");

const PORT = parseInt(process.env.AUTH_PORT || process.env.PORT || "8004", 10);
const JWT_SECRET = process.env.JWT_SECRET || "test-only-minimonocle-jwt-secret";
const JWT_ISSUER = process.env.JWT_ISSUER || "mini-monocle-auth";
const JWT_EXPIRES_IN = process.env.JWT_EXPIRES_IN || "1h";
const OBS_PROFILE = (process.env.OBSERVABILITY_PROFILE || "uninstrumented").toLowerCase();
const RATE_LIMIT_MAX = parseInt(process.env.AUTH_RATE_LIMIT_MAX || "60", 10);
const RATE_LIMIT_WINDOW_MS = parseInt(process.env.AUTH_RATE_LIMIT_WINDOW_MS || "60000", 10);

// Test-only user directory for local development and discovery testing
const TEST_USERS = {
  alice: { password: process.env.DEMO_USER_PASSWORD || "demo-pass-123", role: "customer", userId: "user-101" },
  bob: { password: process.env.DEMO_USER_PASSWORD || "demo-pass-123", role: "customer", userId: "user-102" },
  admin: { password: process.env.DEMO_ADMIN_PASSWORD || "admin-pass-123", role: "admin", userId: "user-001" }
};

const app = express();
app.use(express.json());

const rateBuckets = new Map();
const metrics = {
  requestsTotal: 0,
  loginsSuccess: 0,
  loginsFailed: 0,
  verifiesTotal: 0,
  rateLimited: 0
};

function logEvent(level, message, extra = {}) {
  if (OBS_PROFILE === "infra" || OBS_PROFILE === "full") {
    console.log(JSON.stringify({
      timestamp: new Date().toISOString(),
      level,
      service: "auth-service",
      message,
      ...extra
    }));
  } else {
    console.log(`[auth-service] ${level}: ${message}`);
  }
}

app.use((req, res, next) => {
  metrics.requestsTotal += 1;
  if (OBS_PROFILE === "infra" || OBS_PROFILE === "full") {
    const start = Date.now();
    res.on("finish", () => {
      logEvent("INFO", "http_request", {
        method: req.method,
        path: req.path,
        status: res.statusCode,
        duration_ms: Date.now() - start
      });
    });
  }
  next();
});

function checkRateLimit(req, res, next) {
  const key = req.ip || "local";
  const now = Date.now();
  const bucket = rateBuckets.get(key) || { count: 0, resetAt: now + RATE_LIMIT_WINDOW_MS };
  if (now > bucket.resetAt) {
    bucket.count = 0;
    bucket.resetAt = now + RATE_LIMIT_WINDOW_MS;
  }
  bucket.count += 1;
  rateBuckets.set(key, bucket);
  if (bucket.count > RATE_LIMIT_MAX) {
    metrics.rateLimited += 1;
    return res.status(429).json({ error: "rate_limit_exceeded", retry_after_ms: bucket.resetAt - now });
  }
  next();
}

app.get("/health", (_req, res) => {
  res.json({
    service: "auth-service",
    runtime: "nodejs",
    status: "healthy",
    rate_limit_max: RATE_LIMIT_MAX
  });
});

app.post("/auth/login", checkRateLimit, (req, res) => {
  const { username, password } = req.body || {};
  const user = TEST_USERS[username];
  if (!user || user.password !== password) {
    metrics.loginsFailed += 1;
    return res.status(401).json({ error: "invalid_credentials" });
  }
  const jti = crypto.randomUUID();
  const token = jwt.sign(
    { sub: user.userId, username, role: user.role, jti },
    JWT_SECRET,
    { issuer: JWT_ISSUER, expiresIn: JWT_EXPIRES_IN }
  );
  metrics.loginsSuccess += 1;
  res.json({
    access_token: token,
    token_type: "Bearer",
    user_id: user.userId,
    role: user.role
  });
});

app.post("/auth/verify", (req, res) => {
  metrics.verifiesTotal += 1;
  const authHeader = req.headers.authorization || "";
  const token = (req.body && req.body.token) || (authHeader.startsWith("Bearer ") ? authHeader.slice(7) : "");
  if (!token) {
    return res.status(401).json({ valid: false, error: "missing_token" });
  }
  try {
    const decoded = jwt.verify(token, JWT_SECRET, { issuer: JWT_ISSUER });
    return res.json({ valid: true, sub: decoded.sub, username: decoded.username, role: decoded.role });
  } catch (err) {
    return res.status(401).json({ valid: false, error: err.name });
  }
});

app.get("/auth/jwks", (_req, res) => {
  res.json({
    issuer: JWT_ISSUER,
    algorithm: "HS256",
    key_id: "test-hs256-v1"
  });
});

if (OBS_PROFILE === "infra" || OBS_PROFILE === "full") {
  app.get("/metrics", (_req, res) => {
    res.set("Content-Type", "text/plain; version=0.0.4; charset=utf-8");
    res.send(
      [
        `auth_requests_total{service="auth-service"} ${metrics.requestsTotal}`,
        `auth_logins_success_total{service="auth-service"} ${metrics.loginsSuccess}`,
        `auth_logins_failed_total{service="auth-service"} ${metrics.loginsFailed}`,
        `auth_verifies_total{service="auth-service"} ${metrics.verifiesTotal}`,
        `auth_rate_limited_total{service="auth-service"} ${metrics.rateLimited}`
      ].join("\n") + "\n"
    );
  });
}

function createServer() {
  return app;
}

if (require.main === module) {
  const server = app.listen(PORT, "0.0.0.0", () => {
    logEvent("INFO", `Auth service listening on port ${PORT}`);
  });
  const shutdown = () => {
    logEvent("INFO", "Shutting down auth service");
    server.close(() => process.exit(0));
  };
  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
}

module.exports = { createServer, TEST_USERS };
