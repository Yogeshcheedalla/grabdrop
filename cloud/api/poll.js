import { GetObjectCommand } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import { cleanRoomCode, cors, getDb, getS3 } from "./_shared.js";

export default async function handler(req, res) {
  cors(res);
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method !== "GET") return res.status(405).json({ error: "Method not allowed" });

  try {
    const roomCode = cleanRoomCode(req.query?.room);
    if (!roomCode) return res.status(400).json({ error: "room is required" });

    const sql = getDb();
    const rows = await sql`
      SELECT id, filename, size_bytes, object_key, created_at
      FROM transfers
      WHERE room_code = ${roomCode}
        AND status = 'ready'
        AND created_at > NOW() - INTERVAL '1 hour'
      ORDER BY id ASC
      LIMIT 1
    `;
    if (!rows.length) return res.status(200).json({ transfer: null });

    const t = rows[0];
    const s3 = getS3();
    const downloadUrl = await getSignedUrl(
      s3,
      new GetObjectCommand({
        Bucket: process.env.S3_BUCKET,
        Key: t.object_key,
        ResponseContentDisposition: `attachment; filename="${t.filename.replace(/"/g, "")}"`,
      }),
      { expiresIn: 300 }
    );

    return res.status(200).json({
      transfer: {
        id: t.id,
        filename: t.filename,
        sizeBytes: Number(t.size_bytes),
        downloadUrl,
      },
    });
  } catch (err) {
    return res.status(500).json({ error: err.message || "internal error" });
  }
}
