import { PutObjectCommand } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import { cleanRoomCode, cors, getDb, getS3, safeFilename } from "./_shared.js";

export default async function handler(req, res) {
  cors(res);
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method !== "POST") return res.status(405).json({ error: "Method not allowed" });

  try {
    const roomCode = cleanRoomCode(req.body?.roomCode);
    const filename = safeFilename(req.body?.filename);
    const sizeBytes = Number(req.body?.sizeBytes || 0);

    if (!roomCode) return res.status(400).json({ error: "roomCode is required" });
    if (sizeBytes < 0) return res.status(400).json({ error: "invalid sizeBytes" });

    const objectKey = `${roomCode}/${Date.now()}-${Math.random().toString(36).slice(2, 8)}-${filename}`;
    const sql = getDb();
    const rows = await sql`
      INSERT INTO transfers (room_code, filename, size_bytes, object_key, status)
      VALUES (${roomCode}, ${filename}, ${sizeBytes}, ${objectKey}, 'uploading')
      RETURNING id
    `;
    const transferId = rows[0].id;

    const s3 = getS3();
    const uploadUrl = await getSignedUrl(
      s3,
      new PutObjectCommand({
        Bucket: process.env.S3_BUCKET,
        Key: objectKey,
        ContentType: "application/octet-stream",
      }),
      { expiresIn: 300 }
    );

    return res.status(200).json({ transferId, uploadUrl, objectKey });
  } catch (err) {
    return res.status(500).json({ error: err.message || "internal error" });
  }
}
