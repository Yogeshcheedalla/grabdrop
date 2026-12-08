import { neon } from "@neondatabase/serverless";
import { S3Client } from "@aws-sdk/client-s3";

export function getDb() {
  return neon(process.env.DATABASE_URL);
}

export function getS3() {
  return new S3Client({
    region: "us-east-1",
    endpoint: process.env.S3_ENDPOINT,
    forcePathStyle: true,
    credentials: {
      accessKeyId: process.env.S3_ACCESS_KEY_ID,
      secretAccessKey: process.env.S3_SECRET_ACCESS_KEY,
    },
  });
}

export function cleanRoomCode(raw) {
  return String(raw || "").trim().toUpperCase().replace(/[^A-Z0-9_-]/g, "").slice(0, 32);
}

export function safeFilename(raw) {
  const base = String(raw || "file").split(/[\\/]/).pop().trim() || "file";
  return base.replace(/[^\w.\-() ]+/g, "_").slice(0, 200) || "file";
}

export function cors(res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
}
