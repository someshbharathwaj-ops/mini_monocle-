const express = require("express");
const { MongoClient } = require("mongodb");

const PORT = parseInt(process.env.PRODUCT_PORT || process.env.PORT || "8005", 10);
const MONGO_URI = process.env.MONGO_URI || "mongodb://localhost:27017";
const MONGO_DB = process.env.MONGO_DB || "minimonocle";
const OBS_PROFILE = (process.env.OBSERVABILITY_PROFILE || "uninstrumented").toLowerCase();

const SEED_PRODUCTS = [
  { product_id: "prod-laptop", name: "Laptop", category: "computers", price: 1200, stock: 25 },
  { product_id: "prod-keyboard", name: "Keyboard", category: "peripherals", price: 120, stock: 80 },
  { product_id: "prod-mouse", name: "Mouse", category: "peripherals", price: 60, stock: 120 },
  { product_id: "prod-monitor", name: "Monitor", category: "displays", price: 350, stock: 40 },
  { product_id: "prod-headset", name: "Headset", category: "audio", price: 150, stock: 55 }
];

const app = express();
app.use(express.json());

let mongoClient = null;
let productsCollection = null;
const memoryStore = new Map(SEED_PRODUCTS.map((p) => [p.product_id, { ...p }]));
const metrics = {
  requestsTotal: 0,
  dbReads: 0,
  dbWrites: 0,
  dbErrors: 0
};

function logEvent(level, message, extra = {}) {
  if (OBS_PROFILE === "infra" || OBS_PROFILE === "full") {
    console.log(JSON.stringify({
      timestamp: new Date().toISOString(),
      level,
      service: "product-service",
      message,
      ...extra
    }));
  } else {
    console.log(`[product-service] ${level}: ${message}`);
  }
}

async function initMongo() {
  if (MONGO_URI === "memory://") {
    logEvent("INFO", "Using memory:// store (test mode)");
    return;
  }
  try {
    mongoClient = new MongoClient(MONGO_URI, {
      maxPoolSize: parseInt(process.env.MONGO_POOL_SIZE || "10", 10),
      serverSelectionTimeoutMS: parseInt(process.env.MONGO_TIMEOUT_MS || "3000", 10)
    });
    await mongoClient.connect();
    const db = mongoClient.db(MONGO_DB);
    productsCollection = db.collection("products");
    const count = await productsCollection.countDocuments();
    if (count === 0) {
      await productsCollection.insertMany(SEED_PRODUCTS.map((p) => ({ ...p })));
      logEvent("INFO", "Seeded initial MongoDB product catalog");
    }
    logEvent("INFO", `Connected to MongoDB database ${MONGO_DB}`);
  } catch (err) {
    metrics.dbErrors += 1;
    productsCollection = null;
    logEvent("WARN", `MongoDB unavailable at startup (${err.message})`);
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

app.get("/health", async (_req, res) => {
  let dbStatus = "memory";
  if (MONGO_URI !== "memory://") {
    if (!mongoClient || !productsCollection) {
      await initMongo();
    }
    if (mongoClient && productsCollection) {
      try {
        await mongoClient.db(MONGO_DB).command({ ping: 1 });
        dbStatus = "connected";
      } catch (_e) {
        dbStatus = "disconnected";
      }
    } else {
      dbStatus = "disconnected";
    }
  }
  const healthy = MONGO_URI === "memory://" || dbStatus === "connected";
  res.status(healthy ? 200 : 503).json({
    service: "product-service",
    runtime: "nodejs",
    datastore: "mongodb",
    db_status: dbStatus,
    status: healthy ? "healthy" : "degraded"
  });
});

app.get("/products", async (req, res) => {
  const category = req.query.category;
  if (MONGO_URI === "memory://") {
    metrics.dbReads += 1;
    const items = Array.from(memoryStore.values()).filter((p) => !category || p.category === category);
    return res.json({ products: items, source: "memory" });
  }
  try {
    if (!productsCollection) {
      await initMongo();
    }
    if (!productsCollection) {
      throw new Error("mongodb_not_connected");
    }
    metrics.dbReads += 1;
    const query = category ? { category } : {};
    const items = await productsCollection.find(query, { projection: { _id: 0 } }).toArray();
    return res.json({ products: items, source: "mongodb" });
  } catch (err) {
    metrics.dbErrors += 1;
    return res.status(503).json({ error: "mongodb_unavailable", detail: err.message });
  }
});

app.get("/products/:id", async (req, res) => {
  const productId = req.params.id;
  if (MONGO_URI === "memory://") {
    metrics.dbReads += 1;
    const item = memoryStore.get(productId);
    if (!item) return res.status(404).json({ error: "not_found" });
    return res.json(item);
  }
  try {
    if (!productsCollection) {
      await initMongo();
    }
    if (!productsCollection) {
      throw new Error("mongodb_not_connected");
    }
    metrics.dbReads += 1;
    const item = await productsCollection.findOne({ product_id: productId }, { projection: { _id: 0 } });
    if (!item) return res.status(404).json({ error: "not_found" });
    return res.json(item);
  } catch (err) {
    metrics.dbErrors += 1;
    return res.status(503).json({ error: "mongodb_unavailable", detail: err.message });
  }
});

app.post("/products", async (req, res) => {
  const { product_id, name, category = "general", price = 50, stock = 10 } = req.body || {};
  if (!product_id || !name) {
    return res.status(400).json({ error: "product_id and name required" });
  }
  const doc = { product_id, name, category, price: Number(price), stock: Number(stock) };
  if (MONGO_URI === "memory://") {
    metrics.dbWrites += 1;
    memoryStore.set(product_id, doc);
    return res.status(201).json(doc);
  }
  try {
    if (!productsCollection) {
      await initMongo();
    }
    if (!productsCollection) {
      throw new Error("mongodb_not_connected");
    }
    metrics.dbWrites += 1;
    await productsCollection.updateOne({ product_id }, { $set: doc }, { upsert: true });
    return res.status(201).json(doc);
  } catch (err) {
    metrics.dbErrors += 1;
    return res.status(503).json({ error: "mongodb_unavailable", detail: err.message });
  }
});

if (OBS_PROFILE === "infra" || OBS_PROFILE === "full") {
  app.get("/metrics", (_req, res) => {
    res.set("Content-Type", "text/plain; version=0.0.4; charset=utf-8");
    res.send(
      [
        `product_requests_total{service="product-service"} ${metrics.requestsTotal}`,
        `product_db_reads_total{service="product-service"} ${metrics.dbReads}`,
        `product_db_writes_total{service="product-service"} ${metrics.dbWrites}`,
        `product_db_errors_total{service="product-service"} ${metrics.dbErrors}`
      ].join("\n") + "\n"
    );
  });
}

function createServer() {
  return app;
}

if (require.main === module) {
  initMongo().finally(() => {
    const server = app.listen(PORT, "0.0.0.0", () => {
      logEvent("INFO", `Product service listening on port ${PORT}`);
    });
    const shutdown = async () => {
      logEvent("INFO", "Shutting down product service");
      if (mongoClient) {
        await mongoClient.close().catch(() => {});
      }
      server.close(() => process.exit(0));
    };
    process.on("SIGINT", shutdown);
    process.on("SIGTERM", shutdown);
  });
}

module.exports = { createServer, SEED_PRODUCTS };
